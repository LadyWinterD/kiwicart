import json
from fastapi import APIRouter, Query
from typing import Optional
from database import get_db
from services.scraper import run_full_scrape
from services.shelf_life import stockup_advice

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
):
    """
    Return today's specials filtered by household lifestyle tags,
    sorted by discount_pct DESC. Enriched with stock-up advice.
    """
    db = await get_db()
    try:
        # Get household meals_per_week for stock-up advice
        hh = await _fetchone(db, "SELECT meals_per_week FROM household WHERE id=1")
        meals_per_week = hh[0] if hh else 4

        rows = await _fetchall(
            db,
            """SELECT p.*, s.name AS store_name, s.suburb AS store_suburb
               FROM products p
               JOIN stores s ON p.store_id = s.id
               WHERE p.is_special = 1 AND p.pseudo_discount = 0
               ORDER BY p.discount_pct DESC
               LIMIT ?""",
            (limit,),
        )
        result = []
        for row in rows:
            d = _enrich(row, meals_per_week)
            if tags:
                wanted = set(tags.split(","))
                if d["lifestyle_tags"] and not wanted.intersection(set(d["lifestyle_tags"])):
                    continue
            result.append(d)
        return result
    finally:
        await db.close()


@router.post("/scan")
async def scan_specials():
    """
    Trigger a live specials scrape + Gemini AI filter.
    Falls back gracefully to enriching seeded DB specials if live feeds are unavailable.
    """
    db = await get_db()
    try:
        summary = await run_full_scrape(db)
        return {
            "status": "ok",
            "chains_live": summary["chains_live"],
            "items_upserted": summary["items_upserted"],
            "filtered_out": summary["filtered_out"],
            "message": (
                f"Scanned {summary['chains_live']} live chain(s), "
                f"enriched {summary['items_upserted']} deals "
                f"(filtered {summary['filtered_out']} pseudo-discounts)"
            ),
        }
    finally:
        await db.close()


@router.get("/digest")
async def get_digest(limit: int = Query(5, le=20)):
    """Top N deals for in-app banner — highest discount, genuine only."""
    db = await get_db()
    try:
        hh = await _fetchone(db, "SELECT meals_per_week FROM household WHERE id=1")
        meals_per_week = hh[0] if hh else 4

        rows = await _fetchall(
            db,
            """SELECT p.*, s.name AS store_name, s.suburb AS store_suburb
               FROM products p
               JOIN stores s ON p.store_id = s.id
               WHERE p.is_special = 1 AND p.pseudo_discount = 0
               ORDER BY p.discount_pct DESC
               LIMIT ?""",
            (limit,),
        )
        return [_enrich(r, meals_per_week) for r in rows]
    finally:
        await db.close()
