import json
from fastapi import APIRouter, Query
from typing import Optional
from database import get_db

router = APIRouter(prefix="/recipes", tags=["recipes"])


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchall()


async def _fetchone(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchone()


async def _enrich_recipe(db, row) -> dict:
    r = dict(row)
    r["tags"] = json.loads(r.get("tags") or "[]")

    ings = await _fetchall(
        db,
        "SELECT ingredient_name, quantity, is_staple, shelf_life_days FROM recipe_ingredients WHERE recipe_id=?",
        (r["id"],),
    )
    r["ingredients"] = [dict(i) for i in ings]

    # Estimate basket cost from cheapest matching products
    cost = 0.0
    for ing in r["ingredients"]:
        if not ing["is_staple"]:
            row2 = await _fetchone(
                db,
                "SELECT MIN(pack_price) FROM products WHERE lower(name) LIKE lower(?)",
                (f"%{ing['ingredient_name']}%",),
            )
            if row2 and row2[0]:
                cost += row2[0]
    r["estimated_cost"] = round(cost, 2) if cost else None
    return r


@router.get("")
async def get_recipes(tags: Optional[str] = Query(None)):
    db = await get_db()
    try:
        rows = await _fetchall(db, "SELECT * FROM recipes ORDER BY id")
        result = []
        for row in rows:
            r = await _enrich_recipe(db, row)
            if tags:
                wanted = set(tags.split(","))
                if not wanted.intersection(set(r["tags"])):
                    continue
            result.append(r)
        return result
    finally:
        await db.close()


@router.post("/menu")
async def recipes_menu(body: dict = {}):
    db = await get_db()
    try:
        query_text = body.get("query", "").lower()
        wanted_tags = body.get("tags", [])

        rows = await _fetchall(db, "SELECT * FROM recipes ORDER BY id")
        ranked = []
        for row in rows:
            r = await _enrich_recipe(db, row)

            if wanted_tags and not set(wanted_tags).intersection(set(r["tags"])):
                continue

            if query_text:
                haystack = f"{r['name']} {r.get('description', '')}".lower()
                if not any(word in haystack for word in query_text.split()):
                    continue

            # Score by specials overlap
            specials_count = 0
            for ing in r["ingredients"]:
                if not ing["is_staple"]:
                    hit = await _fetchone(
                        db,
                        "SELECT COUNT(*) FROM products WHERE lower(name) LIKE lower(?) AND is_special=1",
                        (f"%{ing['ingredient_name']}%",),
                    )
                    if hit and hit[0] > 0:
                        specials_count += 1
            r["specials_match_count"] = specials_count
            ranked.append(r)

        ranked.sort(
            key=lambda x: (-x.get("specials_match_count", 0), x.get("estimated_cost") or 999)
        )
        return ranked[:8]
    finally:
        await db.close()


@router.post("/match")
async def recipes_match(body: dict = {}):
    return {"matches": []}
