"""
Suburb search, nearest stores, home-page categories and live product search.
"""
from __future__ import annotations

import asyncio
import json

from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from database import get_db
from services.categories import CATEGORIES, sql_filter
from services.live_prices import chain_of, search_products
from services.places import suggest
from services.scraper import price_ingredients, recipe_needs, run_live_scrape, upsert_live_product
from services.store_locator import nearest
from services import price_db, tenant
from services.areas import (CHAINS, RADIUS_CHOICES, area_ids, area_store_list, area_stores, household_home,
                            household_stores, my_stores)
from services.deals import category_tiles, has_deals
from services.places import km
from services.tenant import hid

router = APIRouter(tags=["location"])


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return [dict(r) for r in await cur.fetchall()]


@router.get("/places")
async def places(q: str = Query(..., min_length=1, max_length=60), limit: int = Query(8, le=20)):
    """Fuzzy NZ suburb / town suggestions: 'kilbern' -> Kilbirnie, Wellington."""
    return suggest(q, limit)


@router.get("/stores")
async def stores():
    """This household's stores (every store within its distance), by chain then distance."""
    db = await get_db()
    try:
        return await my_stores(db)
    finally:
        await db.close()


@router.get("/household/area")
async def area():
    """Suburb, distance, the distance choices, and how many stores of each chain are in the area."""
    db = await get_db()
    try:
        home = await household_home(db, hid())
        stores = await my_stores(db)
    finally:
        await db.close()
    counts = {c: sum(1 for s in stores if s["chain"] == c) for c in CHAINS}
    return {"suburb": home.get("suburb"), "radius_km": home["radius_km"], "choices": list(RADIUS_CHOICES),
            "counts": counts, "stores": len(stores)}


class LocationIn(BaseModel):
    name: str
    area: str = ""
    lat: float
    lng: float
    radius_km: Optional[float] = Field(None, ge=1, le=50)


async def _price_ingredients_later() -> None:
    db = await get_db()
    try:
        await price_ingredients(db, await recipe_needs(db), force=True)
    except Exception as e:
        print(f"[location] ingredient pricing failed: {e}")
    finally:
        await db.close()


async def _clear_store_products(db, store_id: int) -> None:
    """The store changed: its old products and cart lines belong to another shop."""
    ids = [r["id"] for r in await _fetchall(db, "SELECT id FROM products WHERE store_id=?", (store_id,))]
    if ids:
        marks = ",".join("?" * len(ids))
        await db.execute(f"DELETE FROM cart_items WHERE product_id IN ({marks})", ids)
        await db.execute(f"DELETE FROM price_corrections WHERE product_id IN ({marks})", ids)
        await db.execute(f"DELETE FROM products WHERE id IN ({marks})", ids)


async def _switch_area(lat: float, lng: float, radius_km: float, updates: dict) -> dict:
    """Save the household's suburb / distance; its stores become every store in that area
    (already crawled, so it is instant). Stores switched off in My household stay off.
    The list moves to them; recipe prices follow."""
    db = await get_db()
    try:
        found = await area_stores(db, lat, lng, radius_km)
        if not found:
            raise HTTPException(status_code=503, detail="No stores found near there yet")
        ids = [s["id"] for s in found]
        sets = ", ".join(f"{k}=?" for k in updates)
        await db.execute(f"UPDATE household SET {sets}, store_ids=? WHERE id=?",
                         (*updates.values(), json.dumps(ids), hid()))
        await db.commit()
    finally:
        await db.close()

    moved = await _use_stores()
    not_crawled = [s["id"] for s in found if not s["has_prices"]]
    if not_crawled:  # a store not crawled yet (rare): crawl it now
        asyncio.create_task(price_db.run("full", store_ids=not_crawled))
    return {"stores": found, "lines_moved": moved, "radius_km": radius_km}


async def _use_stores() -> int:
    """The household's stores changed (area, distance or picks): this request uses the new ones,
    the shopping list moves to them, recipe prices follow. Returns lines moved."""
    from routers.cart import relocate_lines
    from services import recipe_library
    db = await get_db()
    try:
        picked = await household_stores(db, hid())
    finally:
        await db.close()
    tenant.set_stores(picked)
    db = await get_db()
    try:
        moved = await relocate_lines(db)
        await db.commit()
        if not await recipe_library.has_prices(db, tenant.stores_key()):
            asyncio.create_task(recipe_library.reprice_for(tenant.stores()))
    finally:
        await db.close()
    return moved


@router.get("/household/area-stores")
async def get_area_stores():
    """Every store in the household's area, with picked = shown on every page."""
    db = await get_db()
    try:
        return await area_store_list(db, hid())
    finally:
        await db.close()


class PickedIn(BaseModel):
    store_ids: list[int] = Field(..., min_length=1)


@router.put("/household/stores")
async def pick_stores(body: PickedIn):
    """Which of the area's stores to use (My household). At least one."""
    db = await get_db()
    try:
        area = await area_ids(db, hid())
        picked = [i for i in body.store_ids if i in area]
        if not picked:
            raise HTTPException(status_code=400, detail="Pick at least one store in your area")
        skip = [i for i in area if i not in picked]
        await db.execute("UPDATE household SET store_ids=?, skip_store_ids=? WHERE id=?",
                         (json.dumps(area), json.dumps(skip), hid()))
        await db.commit()
    finally:
        await db.close()
    moved = await _use_stores()
    db = await get_db()
    try:
        return {"stores": await area_store_list(db, hid()), "lines_moved": moved}
    finally:
        await db.close()


@router.put("/household/location")
async def set_location(body: LocationIn):
    """This household's suburb (and, if given, its distance)."""
    db = await get_db()
    try:
        home = await household_home(db, hid())
    finally:
        await db.close()
    radius = body.radius_km or home["radius_km"]
    res = await _switch_area(body.lat, body.lng, radius,
                             {"suburb": body.name, "city": body.area, "lat": body.lat, "lng": body.lng,
                              "radius_km": radius})
    return {"suburb": body.name, "area": body.area, **res}


class RadiusIn(BaseModel):
    radius_km: float = Field(..., ge=1, le=50)


@router.put("/household/radius")
async def set_radius(body: RadiusIn):
    """How far from the suburb to look for stores (2, 5, 10 or 20 km on the page)."""
    db = await get_db()
    try:
        home = await household_home(db, hid())
    finally:
        await db.close()
    return await _switch_area(home["lat"], home["lng"], body.radius_km, {"radius_km": body.radius_km})


@router.get("/categories")
async def categories():
    """Home-page tiles, each with a real product photo from today's specials."""
    db = await get_db()
    try:
        if await has_deals(db):
            return await category_tiles(db)
        out = []
        for c in CATEGORIES:
            cond, params = sql_filter(c["key"])
            rows = await _fetchall(
                db,
                f"""SELECT p.image_url FROM products p
                    WHERE p.is_special=1 AND {cond}
                    ORDER BY (p.image_url IS NULL), COALESCE(p.discount_pct,0) DESC""",
                params,
            )
            out.append({
                "key": c["key"], "label": c["label"], "count": len(rows),
                "image_url": next((r["image_url"] for r in rows if r["image_url"]), None),
            })
        return out
    finally:
        await db.close()


@router.get("/products/search")
async def product_search(q: str = Query(..., min_length=2, max_length=80), per_store: int = Query(8, le=20)):
    """Live search at the household's 3 stores, cheapest first. Results get product ids (cart, hearts)."""
    db = await get_db()
    try:
        store_rows = await _fetchall(db, "SELECT * FROM stores WHERE mine(id) ORDER BY id")
        hits = await search_products(store_rows, q, per_store)
        names = {s["id"]: s for s in store_rows}
        out = []
        for h in hits:
            pid = await upsert_live_product(db, h["_store"], h)
            s = names[h["_store"]]
            out.append({
                **{k: v for k, v in h.items() if not k.startswith("_")},
                "id": pid, "store_id": h["_store"], "store_name": s["name"],
                "store_suburb": s["suburb"], "lifestyle_tags": [], "is_freezable": False,
            })
        await db.commit()
        out.sort(key=lambda x: x["pack_price"])
        return out
    finally:
        await db.close()
