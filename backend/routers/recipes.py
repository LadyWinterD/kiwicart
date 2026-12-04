import json
import time
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from database import get_db
from services.tenant import hid
from services.live_prices import cost_for, match_key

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

    # Estimate basket cost: real price to buy each ingredient's amount at the
    # cheapest store (rows priced by services.scraper.price_ingredients).
    cost = 0.0
    priced = 0
    for ing in r["ingredients"]:
        if ing["is_staple"]:
            continue
        rows = await _fetchall(
            db,
            "SELECT pack_price, unit_price, pack_size, unit_label FROM products WHERE match_key = ?",
            (match_key(ing["ingredient_name"]),),
        )
        if not rows:  # sample data has no match_key: fall back to an exact name match
            rows = await _fetchall(
                db,
                "SELECT pack_price, unit_price, pack_size, unit_label FROM products WHERE lower(name) = lower(?)",
                (ing["ingredient_name"],),
            )
        if rows:
            cost += min(cost_for(dict(x), ing["quantity"]) for x in rows)
            priced += 1
    r["estimated_cost"] = round(cost, 2) if priced else None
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
                        """SELECT COUNT(*) FROM products
                           WHERE is_special=1 AND (match_key = ? OR lower(name) = lower(?))""",
                        (match_key(ing["ingredient_name"]), ing["ingredient_name"]),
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


# ── AI recipe ideas (replaces the 8 preset recipes on the Recipes page) ──────

CUISINES = ["Asian", "Italian", "Indian", "Mexican", "Kiwi classics", "Salads & light"]
_IDEAS_CACHE: dict[str, tuple[float, dict]] = {}
_NOT_BOUGHT = {"water", "hot water", "cold water", "boiling water", "ice", "ice cubes"}


async def _catalog_id(db, ext_id: str | None) -> int | None:
    """products.ext_id ('ww:123', 'newworld:5046503-EA-000') -> catalog_products.id."""
    if not ext_id or ":" not in ext_id:
        return None
    prefix, ext = ext_id.split(":", 1)
    source = "woolworths" if prefix == "ww" else "foodstuffs" if prefix in ("paknsave", "newworld") else None
    if not source:
        return None
    row = await _fetchone(db, "SELECT id FROM catalog_products WHERE source=? AND ext_id=?", (source, ext))
    return row[0] if row else None


def _words(s: str) -> list[str]:
    import re
    return [w.rstrip("s") for w in re.findall(r"[a-z]+", s.lower()) if len(w) > 2]
EFFORTS = ["quick", "easy", "one-pot"]


class IdeasRequest(BaseModel):
    query: str = ""
    cuisines: list[str] = []
    efforts: list[str] = []
    budget: Optional[float] = None        # total for the meal, NZD
    use_fridge: bool = False
    fridge_items: Optional[list[dict]] = None  # edited list from the page; None = saved list
    avoid: list[str] = []                 # dishes already shown (for "more ideas")
    count: int = 6
    diet: list[str] = []                  # "vegetarian" | "high-protein"


_DIET_PROMPT = {
    "vegetarian": "vegetarian (no meat, poultry or fish, including stock)",
    "high-protein": "high-protein",
}


@router.get("/options")
async def idea_options():
    return {"cuisines": CUISINES, "efforts": EFFORTS}


@router.post("/ideas")
async def recipe_ideas_endpoint(body: IdeasRequest):
    """
    New dish ideas from Gemini, priced with real prices at the household's 3 stores.
    Each ingredient: from your fridge, a pantry staple, or bought at the cheapest store.
    """
    from services.gemini import recipe_ideas
    from routers.fridge import _NOT_FOOD

    # Same choices asked again within 30 minutes: answer from memory (instant)
    key = json.dumps(body.model_dump(), sort_keys=True)
    hit = _IDEAS_CACHE.get(key)
    if hit and time.time() - hit[0] < 1800:
        return hit[1]
    t0 = time.time()

    db = await get_db()
    try:
        hh = await _fetchone(db, "SELECT servings, lifestyle_tags FROM household WHERE id = ?", (hid(),))
        servings = hh["servings"] if hh else 2
        # diet choices from the Recipes page (the old profile tags are no longer shown)
        tags = [_DIET_PROMPT[d] for d in body.diet if d in _DIET_PROMPT]

        fridge: list[dict] = []
        if body.use_fridge:
            fridge = body.fridge_items if body.fridge_items is not None else [
                dict(r) for r in await _fetchall(db, "SELECT name, quantity FROM fridge_items")
            ]

        not_food = " AND ".join(
            "lower(COALESCE(aisle,'') || ' ' || COALESCE(category,'')) NOT LIKE ?" for _ in _NOT_FOOD
        )
        specials = [r[0] for r in await _fetchall(
            db,
            f"""SELECT DISTINCT name FROM products WHERE is_special = 1 AND {not_food}
                ORDER BY COALESCE(discount_pct,0) DESC LIMIT 40""",
            [f"%{w}%" for w in _NOT_FOOD],
        )]

        # Two smaller requests at the same time come back about twice as fast as one big one.
        # Each gets a different focus so they do not suggest the same dishes.
        import asyncio
        count = max(2, min(body.count, 8))
        focus = ["Focus on lighter, vegetable-forward dishes.",
                 "Focus on heartier, filling dishes." if "vegetarian" in body.diet
                 else "Focus on heartier, meat or fish dishes.",
                 "Focus on pasta, rice, noodle or egg dishes."]
        parts = min(3, count)
        halves = [count // parts + (1 if i < count % parts else 0) for i in range(parts)]
        try:
            results = await asyncio.gather(*(
                recipe_ideas(
                    (body.query.strip() + " " + focus[i]).strip(), body.cuisines, body.efforts, body.budget,
                    servings, tags, specials, fridge, body.avoid, n)
                for i, n in enumerate(halves) if n
            ))
        except RuntimeError as e:
            raise HTTPException(status_code=503, detail=str(e))
        ideas, seen_names = [], set()
        for res in results:
            for r in res.get("recipes", []):
                k = r.get("name", "").strip().lower()
                if k and k not in seen_names:
                    seen_names.add(k)
                    ideas.append(r)

        # "From your fridge" only if it really is on the user's list
        fridge_words = [set(_words(f.get("name", ""))) for f in fridge]
        for r in ideas:
            for ing in r.get("ingredients", []):
                w = set(_words(ing.get("name", "")))
                ing["from_fridge"] = bool(w) and any(w & fw for fw in fridge_words)

        t_ai = time.time()

        # Prices from the local price database only (instant). Every ingredient gets the
        # cheapest good match, even pantry / fridge ones, so the page can show what it is.
        from routers.catalog import local_matches
        needs: dict[str, str] = {}
        for r in ideas:
            for ing in r.get("ingredients", []):
                if ing.get("name") and ing["name"].strip().lower() not in _NOT_BOUGHT:
                    needs.setdefault(ing["name"], ing.get("quantity") or "")
        found: dict[str, list[dict]] = {}
        for name, qty in needs.items():
            found[name] = await local_matches(db, name, qty, 8)

        for i, r in enumerate(ideas):
            r["id"] = i + 1
            total, unpriced = 0.0, []
            for ing in r.get("ingredients", []):
                ms = found.get(ing["name"]) or []
                ing["options"] = len(ms)  # how many products match (brands, sizes)
                ing["price"] = ing["store"] = ing["store_id"] = ing["catalog_id"] = None
                if ms:
                    best = ms[0]  # best match; among equally good ones, the cheapest
                    ing["approx"] = bool(best.get("approx"))  # e.g. beef strips -> a beef product
                    ing["price"] = best["cost_for_need"]
                    ing["store"] = best["store_name"]
                    ing["store_id"] = best["store_id"]
                    ing["product_name"] = best["name"]
                    ing["pack_size"] = best["pack_size"]
                    ing["catalog_id"] = best["catalog_id"]
                if ing.get("from_fridge") or ing.get("is_staple"):
                    continue  # not part of what you have to buy
                if ms:
                    total += ing["price"]
                else:
                    unpriced.append(ing["name"])
            r["cost"] = round(total, 2)
            r["unpriced"] = unpriced
            r["per_person"] = round(total / max(servings, 1), 2)
            r["within_budget"] = body.budget is None or total <= body.budget
            r["fridge_used"] = [g["name"] for g in r.get("ingredients", []) if g.get("from_fridge")]
            r["image_url"] = r["image_kind"] = r["image_credit"] = r["image_link"] = None  # loaded after
    finally:
        await db.close()

    print(f"[ideas] gemini {t_ai - t0:.1f}s, prices {time.time() - t_ai:.1f}s")
    # Within budget first, then cheapest
    ideas.sort(key=lambda r: (not r["within_budget"], r["cost"]))
    out = {"recipes": ideas, "servings": servings, "budget": body.budget}
    _IDEAS_CACHE[key] = (time.time(), out)
    return out


class LibraryRequest(BaseModel):
    query: str = ""
    cuisines: list[str] = []
    efforts: list[str] = []
    budget: Optional[float] = None
    use_fridge: bool = False
    fridge_items: Optional[list[dict]] = None
    exclude: list[str] = []   # dishes already shown ("show me different dishes")
    limit: int = 6
    diet: list[str] = []      # "vegetarian" | "high-protein"
    specials_only: bool = False  # only dishes using this week's specials, most specials first


@router.post("/library")
async def recipe_library_search(body: LibraryRequest):
    """Recipes from the 100-recipe library, priced from today's local prices (instant)."""
    from services import recipe_library as lib
    db = await get_db()
    try:
        fridge: list[dict] = []
        if body.use_fridge:
            fridge = body.fridge_items if body.fridge_items is not None else [
                dict(r) for r in await _fetchall(db, "SELECT name, quantity FROM fridge_items")]
        res = await lib.search(db, body.query.strip(), body.cuisines, body.efforts, body.budget, fridge,
                               body.exclude, max(1, min(body.limit, 20)), body.diet,
                               body.specials_only)
        return {**res, "budget": body.budget}
    finally:
        await db.close()


class ImagesRequest(BaseModel):
    recipes: list[dict]  # [{id, name, image_query, main_ingredient, uses}]


@router.post("/images")
async def recipe_images(body: ImagesRequest):
    """Pictures for recipe cards, fetched after the cards are on screen."""
    from services.dish_images import add_images
    from routers.fridge import _ingredient_photo
    items = [dict(r) for r in body.recipes[:10]]
    db = await get_db()
    try:
        store_rows = [dict(x) for x in await _fetchall(db, "SELECT id, name, suburb, ext_id FROM stores WHERE mine(id) ORDER BY id")]
        await add_images(items, lambda name: _ingredient_photo(db, store_rows, name))
        await db.commit()
    finally:
        await db.close()
    return {str(r.get("id")): {k: r.get(k) for k in ("image_url", "image_kind", "image_credit", "image_link")}
            for r in items}
