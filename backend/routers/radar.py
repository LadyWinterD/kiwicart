"""
Radar: tells you when something you care about is on special.

No login: the watchlist is the household's favorites (this device / this server).
A favorite matches a special when it is the same product (any store that sells it)
or the same product name at another chain.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter

from database import get_db
from services.deals import _SQL, _deal, add_store_prices
from services.tenant import hid

router = APIRouter(prefix="/radar", tags=["radar"])


@router.get("/alerts")
async def alerts():
    db = await get_db()
    try:
        async with db.execute(
            "SELECT id, type, ref_id, name, created_at FROM favorites WHERE household_id=? ORDER BY created_at DESC",
            (hid(),)) as cur:
            favs = [dict(r) for r in await cur.fetchall()]
        hh = None
        async with db.execute("SELECT meals_per_week FROM household WHERE id=?", (hid(),)) as cur:
            hh = await cur.fetchone()
        mpw = hh[0] if hh else 4

        since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
        out, watch = [], []
        for f in favs:
            async with db.execute(
                _SQL.format(extra="AND (p.product_id = ? OR lower(cp.name) = lower(?))"),
                (f["ref_id"] or -1, f["name"]),
            ) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
            deals = []
            for r in rows:
                d = _deal(r, mpw)
                # cheapest this product has been at this store in the last 30 days
                async with db.execute(
                    """SELECT MIN(CASE WHEN promo_type = 'club' THEN promo_total_cents ELSE price_cents END),
                              COUNT(*)
                       FROM price_changes WHERE store_id=? AND product_id=? AND changed_at >= ?""",
                    (r["store_id"], r["product_id"], since)) as cur:
                    low, n = await cur.fetchone()
                d["lowest_30d"] = bool(low is not None and n >= 2 and d["pack_price"] * 100 <= low + 0.5)
                d["saving"] = round(d["was_price"] - d["pack_price"], 2) if d.get("was_price") else None
                d["favorite_id"] = f["id"]
                deals.append(d)
            deals.sort(key=lambda d: d["pack_price"])
            watch.append({"favorite_id": f["id"], "name": f["name"], "on_special": bool(deals),
                          "best": deals[0] if deals else None})
            out += deals
        out.sort(key=lambda d: (-(d["discount_pct"] or 0), d["pack_price"]))
        await add_store_prices(db, out)
        return {
            "alerts": out,
            "count": len({d["favorite_id"] for d in out}),
            "watchlist": watch,
        }
    finally:
        await db.close()


@router.get("/favorites")
async def favorites():
    """Every ♥ item with today's price at each of the household's 3 stores; specials first."""
    from routers.catalog import _stores
    from services.local_match import prices_at_stores

    db = await get_db()
    try:
        async with db.execute("SELECT id, ref_id, name FROM favorites WHERE household_id=? ORDER BY created_at DESC",
                              (hid(),)) as cur:
            favs = [dict(r) for r in await cur.fetchall()]
        stores = await _stores(db)
        out = []
        for f in favs:
            async with db.execute(
                """SELECT id, name, brand, size_text, image_path FROM catalog_products
                   WHERE id = ? OR lower(name) = lower(?) ORDER BY (id = ?) DESC LIMIT 1""",
                (f["ref_id"] or -1, f["name"], f["ref_id"] or -1),
            ) as cur:
                p = await cur.fetchone()
            prices = []
            if p:
                full = f"{p['brand'] or ''} {p['name']}".strip()
                prices = await prices_at_stores(db, p["id"], full, p["size_text"], stores)
            priced = [x for x in prices if x["price"] is not None]
            best = min(priced, key=lambda x: x["price"]) if priced else None
            on_special = any(x.get("on_special") for x in priced)
            out.append({
                "favorite_id": f["id"],
                "catalog_id": p["id"] if p else None,
                "name": f["name"],
                "pack_size": p["size_text"] if p else None,
                "image_url": p["image_path"] if p else None,
                "prices": prices,
                "cheapest_store_id": best["store_id"] if best else None,
                "cheapest_price": best["price"] if best else None,
                "cheapest_catalog_id": best["catalog_id"] if best else None,
                "on_special": on_special,
            })
        out.sort(key=lambda x: (not x["on_special"], x["name"].lower()))
        return {"items": out, "on_special": sum(1 for x in out if x["on_special"])}
    finally:
        await db.close()
