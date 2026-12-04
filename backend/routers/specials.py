import json
from fastapi import APIRouter, Query
from typing import Optional
from database import get_db
from services.tenant import hid
from services.scraper import run_full_scrape
from services.shelf_life import stockup_advice
from services.categories import sql_filter
from services.deals import browse_deals, has_deals, list_deals

router = APIRouter(prefix="/specials", tags=["specials"])


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchall()


async def _fetchone(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchone()


def _enrich(row, meals_per_week: int = 4) -> dict:
    d = dict(row)
    d["lifestyle_tags"] = json.loads(d.get("lifestyle_tags") or "[]")
    d["is_special"] = bool(d.get("is_special"))
    d["is_freezable"] = bool(d.get("is_freezable"))
    d["stockup"] = stockup_advice(d, meals_per_week)
    return d


@router.get("")
async def get_specials(
    tags: Optional[str] = Query(None),
    limit: int = Query(50, le=200),
    category: Optional[str] = Query(None, description="home-page category key, e.g. 'meat'"),
):
    """
    Return today's specials filtered by household lifestyle tags,
    sorted by discount_pct DESC. Enriched with stock-up advice.
    """
    db = await get_db()
    try:
        # Get household meals_per_week for stock-up advice
        hh = await _fetchone(db, "SELECT meals_per_week FROM household WHERE id=?", (hid(),))
        meals_per_week = hh[0] if hh else 4

        # Local price database (all of each store's specials, with local pictures)
        if await has_deals(db):
            return await list_deals(db, limit, category, meals_per_week)

        cond, params = sql_filter(category) if category else ("1=1", [])
        rows = await _fetchall(
            db,
            f"""SELECT p.*, s.name AS store_name, s.suburb AS store_suburb
               FROM products p
               JOIN stores s ON p.store_id = s.id
               WHERE p.is_special = 1 AND p.pseudo_discount = 0 AND {cond}
               ORDER BY COALESCE(p.discount_pct, 0) DESC, p.unit_price ASC""",
            params,
        )
        wanted = set(tags.split(",")) if tags else None
        per_store: dict[int, list[dict]] = {}
        for row in rows:
            d = _enrich(row, meals_per_week)
            if wanted and d["lifestyle_tags"] and not wanted.intersection(set(d["lifestyle_tags"])):
                continue
            per_store.setdefault(d["store_id"], []).append(d)
        # Take stores in turn so one chain's big % discounts don't hide the others
        result: list[dict] = []
        queues = list(per_store.values())
        while len(result) < limit and any(queues):
            for q in queues:
                if q and len(result) < limit:
                    result.append(q.pop(0))
        return result
    finally:
        await db.close()


@router.get("/browse")
async def browse_specials(
    categories: Optional[str] = Query(None, description="comma list of category keys, e.g. 'meat,dairy'"),
    tags: Optional[str] = Query(None, description="comma list: kids,pets,fitness,plant-based,zero-cook"),
    store_id: Optional[int] = Query(None),
    sort: str = Query("saving", pattern="^(saving|price|unit)$"),
    limit: int = Query(24, le=100),
    offset: int = Query(0, ge=0),
):
    """Deal Radar: this week's specials at the household's stores, with one-off filters."""
    db = await get_db()
    try:
        hh = await _fetchone(db, "SELECT meals_per_week FROM household WHERE id=?", (hid(),))
        from services.areas import my_stores
        stores = [{k: s[k] for k in ("id", "name", "store_name", "suburb", "address", "distance_km")}
                  for s in await my_stores(db)]
        async with db.execute(
            "SELECT MAX(finished_at) FROM scrape_runs WHERE status='ok'") as cur:
            updated = (await cur.fetchone())[0]
        res = await browse_deals(
            db,
            [c for c in (categories or "").split(",") if c],
            [t for t in (tags or "").split(",") if t],
            store_id, sort, limit, offset, hh[0] if hh else 4,
        )
        return {**res, "stores": stores, "updated_at": updated}
    finally:
        await db.close()


@router.post("/scan")
async def scan_specials():
    """
    Trigger a live specials scrape + Gemini AI filter.
    Falls back gracefully to enriching seeded DB specials if live feeds are unavailable.
    """
    from services import price_db
    db = await get_db()
    try:
        if await has_deals(db):
            # Local price database: refresh every store's specials in the background (~1-2 min)
            import asyncio
            asyncio.create_task(price_db.run("specials"))
            last = await price_db.last_ok("specials")
            return {
                "status": "started", "chains_live": 3, "items_upserted": 0, "filtered_out": 0,
                "message": "Refreshing specials at your 3 stores (about 2 minutes). "
                           + (f"Last update {last[:16].replace('T', ' ')} UTC." if last else ""),
            }
        summary = await run_full_scrape(db)
        return {
            "status": "ok",
            "chains_live": summary["chains_live"],
            "items_upserted": summary["items_upserted"],
            "filtered_out": summary["filtered_out"],
            "chains_failed": summary.get("chains_failed", []),
            "message": (
                f"Live prices from {summary['chains_live']} store(s): "
                f"{summary['items_upserted']} real specials"
                + (f" · failed: {', '.join(summary['chains_failed'])}" if summary.get("chains_failed") else "")
                if summary.get("chains_failed") is not None
                else "Stores unreachable - showing saved sample specials"
            ),
        }
    finally:
        await db.close()


@router.get("/digest")
async def get_digest(limit: int = Query(5, le=20)):
    """Top N deals for in-app banner — highest discount, genuine only."""
    db = await get_db()
    try:
        hh = await _fetchone(db, "SELECT meals_per_week FROM household WHERE id=?", (hid(),))
        meals_per_week = hh[0] if hh else 4

        if await has_deals(db):
            return await list_deals(db, limit, None, meals_per_week)

        rows = await _fetchall(
            db,
            """SELECT p.*, s.name AS store_name, s.suburb AS store_suburb
               FROM products p
               JOIN stores s ON p.store_id = s.id
               WHERE p.is_special = 1 AND p.pseudo_discount = 0
               ORDER BY COALESCE(p.discount_pct, 0) DESC
               LIMIT ?""",
            (limit,),
        )
        return [_enrich(r, meals_per_week) for r in rows]
    finally:
        await db.close()
