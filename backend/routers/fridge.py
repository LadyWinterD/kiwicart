import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from database import get_db
from services.gemini import scan_fridge, match_recipes_to_fridge

router = APIRouter(prefix="/fridge", tags=["fridge"])


class FridgeScanRequest(BaseModel):
    image_base64: str  # raw base64, no data-URL prefix


class RecipeMatchRequest(BaseModel):
    fridge_items: list[dict] = []
    recipe_ids: list[int] = []  # empty = use all recipes


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchall()


@router.post("/scan")
async def fridge_scan(body: FridgeScanRequest):
    """
    Upload a compressed fridge photo (base64) → Gemini Vision → list of detected items.
    Persists results to fridge_items table (overwrites previous scan).
    """
    if not body.image_base64:
        raise HTTPException(status_code=400, detail="image_base64 is required")

    try:
        result = await scan_fridge(body.image_base64)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    items = result.get("items", [])

    # Persist to DB (replace previous scan)
    db = await get_db()
    try:
        await db.execute("DELETE FROM fridge_items")
        for item in items:
            await db.execute(
                """INSERT INTO fridge_items (name, quantity, shelf_life_days)
                   VALUES (?, ?, ?)""",
                (
                    item.get("name", "Unknown"),
                    item.get("estimated_quantity", ""),
                    item.get("shelf_life_days", 7),
                ),
            )
        await db.commit()
    finally:
        await db.close()

    return {"items": items, "count": len(items)}


@router.get("/items")
async def get_fridge_items():
    """Return the last scanned fridge items."""
    db = await get_db()
    try:
        rows = await _fetchall(db, "SELECT * FROM fridge_items ORDER BY shelf_life_days ASC")
        return [dict(r) for r in rows]
    finally:
        await db.close()


@router.post("/match")
async def recipe_match(body: RecipeMatchRequest):
    """
    Given fridge items + optional recipe_ids, call Gemini to produce match groups.
    Returns zero_spend / one_item_topup / needs_shopping sorted by eat_order.
    """
    db = await get_db()
    try:
        # Use provided fridge items or fall back to last scan from DB
        fridge_items = body.fridge_items
        if not fridge_items:
            rows = await _fetchall(
                db, "SELECT * FROM fridge_items ORDER BY shelf_life_days ASC"
            )
            fridge_items = [dict(r) for r in rows]

        if not fridge_items:
            return {"zero_spend": [], "one_item_topup": [], "needs_shopping": []}

        # Fetch recipes
        if body.recipe_ids:
            placeholders = ",".join("?" * len(body.recipe_ids))
            recipe_rows = await _fetchall(
                db, f"SELECT * FROM recipes WHERE id IN ({placeholders})", body.recipe_ids
            )
        else:
            recipe_rows = await _fetchall(db, "SELECT * FROM recipes ORDER BY id")

        recipes = []
        for r in recipe_rows:
            rd = dict(r)
            rd["tags"] = json.loads(rd.get("tags") or "[]")
            ing_rows = await _fetchall(
                db,
                "SELECT ingredient_name, is_staple, shelf_life_days FROM recipe_ingredients WHERE recipe_id=?",
                (rd["id"],),
            )
            rd["ingredients"] = [dict(i) for i in ing_rows]
            recipes.append(rd)

        # Fetch today's specials for missing-ingredient cross-reference
        specials_rows = await _fetchall(
            db,
            """SELECT p.name, s.name || ' ' || s.suburb AS store_name
               FROM products p JOIN stores s ON p.store_id = s.id
               WHERE p.is_special = 1 ORDER BY p.discount_pct DESC LIMIT 50""",
        )
        specials = [{"name": r[0], "store_name": r[1]} for r in specials_rows]

    finally:
        await db.close()

    try:
        result = await match_recipes_to_fridge(fridge_items, recipes, specials)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    matches = result.get("matches", [])
    matches.sort(key=lambda m: m.get("eat_order", 99))

    zero_spend     = [m for m in matches if m["mode"] == "zero_spend"]
    one_item_topup = [m for m in matches if m["mode"] == "one_item_topup"]
    needs_shopping = [m for m in matches if m["mode"] == "needs_shopping"]

    return {
        "zero_spend": zero_spend,
        "one_item_topup": one_item_topup,
        "needs_shopping": needs_shopping,
        "fridge_item_count": len(fridge_items),
    }
