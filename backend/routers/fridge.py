import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from database import get_db
from services.gemini import scan_fridge, match_recipes_to_fridge, recipes_from_fridge
from services.dish_images import add_images
from services.live_prices import search_products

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


_NOT_FOOD = ("household", "cleaning", "laundry", "toilet", "health", "beauty", "baby", "pet",
             "drink", "beverage", "liquor", "beer", "wine", "snack", "confectionery")


class FridgeRecipesRequest(BaseModel):
    fridge_items: list[dict] = []
    count: int = 6


async def _ingredient_photo(db, stores: list[dict], name: str) -> str | None:
    """A real product photo for an ingredient: saved products first, else one live search."""
    words = [w for w in name.lower().split() if len(w) > 2] or [name.lower()]
    cond = " AND ".join("lower(name) LIKE ?" for _ in words)
    rows = await _fetchall(
        db, f"SELECT image_url FROM products WHERE image_url IS NOT NULL AND {cond} LIMIT 1",
        [f"%{w}%" for w in words],
    )
    if rows:
        return rows[0][0]
    hits = await search_products(stores[:1], name, per_store=3) if stores else []
    return next((h["image_url"] for h in hits if h.get("image_url")), None)


async def _special_for(db, name: str) -> dict | None:
    """Cheapest special today whose product name contains every word of `name`."""
    words = [w.rstrip("s") for w in name.lower().split() if len(w) > 2] or [name.lower()]
    # every word first; then just the main word ('canned tuna' -> 'tuna')
    for group in (words, [max(words, key=len)]):
        cond = " AND ".join("lower(p.name) LIKE ?" for _ in group)
        rows = await _fetchall(
            db,
            f"""SELECT p.name, p.pack_price, s.name AS store FROM products p JOIN stores s ON s.id = p.store_id
                WHERE p.is_special = 1 AND {cond} ORDER BY p.pack_price LIMIT 1""",
            [f"%{w}%" for w in group],
        )
        if rows:
            return dict(rows[0])
    return None


@router.post("/recipes")
async def fridge_recipes(body: FridgeRecipesRequest):
    """
    Dishes the AI invents from what is really in the fridge (no preset recipes),
    each with a picture, steps, and what is missing (flagged when on special).
    """
    db = await get_db()
    try:
        items = body.fridge_items
        if not items:
            items = [dict(r) for r in await _fetchall(db, "SELECT * FROM fridge_items ORDER BY shelf_life_days")]
        if not items:
            return {"zero_spend": [], "one_item_topup": [], "needs_shopping": [], "fridge_item_count": 0}

        hh = await _fetchall(db, "SELECT servings, lifestyle_tags FROM household WHERE id = 1")
        servings = hh[0]["servings"] if hh else 2
        tags = json.loads(hh[0]["lifestyle_tags"] or "[]") if hh else []
        # Food specials only (no toilet rolls, drinks or snacks as recipe ideas)
        not_food = " AND ".join(
            "lower(COALESCE(aisle,'') || ' ' || COALESCE(category,'')) NOT LIKE ?" for _ in _NOT_FOOD
        )
        specials = [r[0] for r in await _fetchall(
            db,
            f"""SELECT DISTINCT name FROM products WHERE is_special = 1 AND {not_food}
                ORDER BY COALESCE(discount_pct,0) DESC LIMIT 40""",
            [f"%{w}%" for w in _NOT_FOOD],
        )]
        stores = [dict(r) for r in await _fetchall(db, "SELECT id, name, suburb, ext_id FROM stores WHERE mine(id) ORDER BY id")]

        try:
            result = await recipes_from_fridge(items, specials, servings, tags, max(1, min(body.count, 8)))
        except RuntimeError as e:
            raise HTTPException(status_code=503, detail=str(e))

        recipes = result.get("recipes", [])
        for i, r in enumerate(recipes):
            r["recipe_id"] = i + 1  # local id for the page (not a saved recipe)
            r["recipe_name"] = r.get("name", "")
            missing = []
            for m in r.get("missing", []):
                sp = await _special_for(db, m.get("name", ""))
                missing.append({**m, "on_special": bool(sp), "store": sp["store"] if sp else "",
                                "special_price": sp["pack_price"] if sp else None})
            r["missing_ingredients"] = missing
            # keep the mode honest with the list we got back
            r["mode"] = "zero_spend" if not missing else ("one_item_topup" if len(missing) == 1 else "needs_shopping")

        await add_images(recipes, lambda name: _ingredient_photo(db, stores, name))
        await db.commit()  # live searches may have saved products
    finally:
        await db.close()

    recipes.sort(key=lambda r: (r.get("eat_order", 99), -r.get("match_pct", 0)))
    return {
        "zero_spend": [r for r in recipes if r["mode"] == "zero_spend"],
        "one_item_topup": [r for r in recipes if r["mode"] == "one_item_topup"],
        "needs_shopping": [r for r in recipes if r["mode"] == "needs_shopping"],
        "fridge_item_count": len(items),
    }


class FridgeItemsIn(BaseModel):
    items: list[dict]  # [{"name": "eggs", "quantity": "6", "shelf_life_days": 14}]


@router.put("/items")
async def save_fridge_items(body: FridgeItemsIn):
    """Replace the saved fridge list (the scan is a first guess; the user fixes it)."""
    db = await get_db()
    try:
        await db.execute("DELETE FROM fridge_items")
        for it in body.items:
            name = str(it.get("name") or "").strip()
            if not name:
                continue
            await db.execute(
                "INSERT INTO fridge_items (name, quantity, shelf_life_days) VALUES (?, ?, ?)",
                (name[:80], str(it.get("quantity") or it.get("estimated_quantity") or "")[:40],
                 int(it.get("shelf_life_days") or 7)),
            )
        await db.commit()
        rows = await _fetchall(db, "SELECT * FROM fridge_items ORDER BY shelf_life_days ASC")
        return [dict(r) for r in rows]
    finally:
        await db.close()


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
