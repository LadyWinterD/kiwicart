"""
Product page data, from the local price database only (fast, no web calls).

GET /catalog/{id}          one product: details, price at each of your stores,
                           30-day price history, stock-up tip (only when worth it)
GET /catalog/find?q=&need= best products for an ingredient name ('cream', '300ml'),
                           so recipe ingredients can open a product page
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query

from database import get_db
from services.live_prices import cost_for, guess_shelf_life, search_term
from services.local_match import prices_at_stores, price_view, words

router = APIRouter(prefix="/catalog", tags=["catalog"])

# Words that describe how an ingredient is sold, not what it is ('canned tomatoes' -> tomatoes)
_DESCRIBERS = {"canned", "tinned", "tin", "can", "fresh", "large", "small", "medium", "whole", "ripe", "raw"}
# Extra words that make it a different food ('coconut cream', 'cream cheese', 'tomato soup')
_CHANGES_THE_FOOD = {"coconut", "sour", "ice", "soup", "sauce", "flavour", "flavoured", "spread", "dip",
                     "powder", "essence", "mix", "cheese", "biscuit", "chip", "cracker", "bar", "drink",
                     "juice", "cake", "lollie", "candy", "pancake", "pie", "baby", "pet", "dog", "cat",
                     "spaghetti", "pasta", "noodle", "bread", "muffin", "cookie", "pudding", "custard",
                     "tomatoe", "roast", "seasoning", "stock", "gravy", "paste", "pickle", "chutney",
                     "spring", "naan", "pizza", "wrap", "slice", "tomato", "tuna", "ring", "salmon", "bean"}
# Words that only describe the same food (kind, cut, grade, how it is packed)
_NEUTRAL = {"free", "range", "size", "grade", "barn", "caged", "cage", "colony", "standard", "lite", "light",
            "trim", "whole", "organic", "natural", "brown", "white", "red", "green", "yellow", "loose", "bunch",
            "pack", "value", "original", "classic", "plain", "salted", "unsalted", "block", "large", "small",
            "medium", "extra", "premium", "boneless", "skinless", "bone", "fillet", "diced", "chopped",
            "crushed", "sliced", "grated", "shredded", "tasty", "mild", "mature", "long", "grain", "short",
            "uht", "homogenised", "full", "brushed", "washed", "baby", "mini", "lean", "prime", "select",
            "everyday", "essential", "tray", "bag", "punnet", "each", "per", "juice", "can", "tin"}
_NOT_FOOD = ("household", "cleaning", "laundry", "health", "body", "beauty", "pet", "baby", "toddler",
             "beer", "wine", "liquor", "cider")


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def _stores(db) -> list[dict]:
    from services.areas import my_stores
    return await my_stores(db)  # every store in the area, by chain then distance


def _stockup_tip(category: str, name: str, best: dict) -> str | None:
    """Only a real reason to buy more: a big saving on something that keeps."""
    if not best or not best.get("price"):
        return None
    was = best.get("was_price")
    saving = (was - best["price"]) / was if was else 0
    if best.get("promo_note") and "for $" in (best["promo_note"] or ""):
        saving = max(saving, 0.3)  # multibuys are built to be bought several at once
    if saving < 0.3:
        return None
    days, freezable = guess_shelf_life(category or "", name)
    if freezable:
        return f"🧊 {int(saving * 100)}% off and it freezes well. Worth buying 2 or 3."
    if days >= 60:
        return f"📦 {int(saving * 100)}% off and it keeps for months. Worth stocking up."
    return None


@router.get("/find")
async def find(q: str = Query(..., min_length=2, max_length=80), need: str = Query("", max_length=40),
               limit: int = Query(15, le=30)):
    """Products in your stores that match an ingredient, best first (cheapest for the amount needed)."""
    db = await get_db()
    try:
        matches = await local_matches(db, q, need, limit, per_store=True)
        # which store: branch name, address and distance from your suburb
        where = {s["id"]: s for s in await _stores(db)}
        for m in matches:
            s = where.get(m["store_id"], {})
            m["address"], m["distance_km"] = s.get("address"), s.get("distance_km")
        return {"query": q, "need": need, "approx": bool(matches and matches[0].get("approx")), "matches": matches}
    finally:
        await db.close()


def category_keys(category: str | None, subcategory: str | None) -> list[str]:
    """The home-page categories a product belongs to (from the shop's own category names)."""
    from services.categories import CATEGORIES
    text = f"{category or ''} {subcategory or ''}".lower()
    return [c["key"] for c in CATEGORIES if any(w in text for w in c["words"])]


@router.get("/search")
async def search(q: str = Query(..., min_length=2, max_length=80), limit: int = Query(24, le=60),
                 category: str = Query("", max_length=30)):
    """Shop search: products at your 3 stores, each with its price at every one of them
    (the same shape as a special's card). counts: how many matching products each home-page
    category has; category: show only that category's."""
    from services.deals import add_store_prices
    db = await get_db()
    try:
        everything = await local_matches(db, q, "", 1000, food_only=False)
        counts: dict[str, int] = {}
        names = set()
        for m in everything:
            m["cats"] = [m["home_cat"]] if m.get("home_cat") else []  # one category per product
            key = (m["name"].lower(), (m["pack_size"] or "").lower())  # count a product once, not per chain
            if key in names:
                continue
            names.add(key)
            for k in m["cats"]:
                counts[k] = counts.get(k, 0) + 1
        found = [m for m in everything if not category or category in m["cats"]][: limit * 3]
        cards = []
        for m in found:
            cards.append({
                "id": m["catalog_id"], "name": m["name"], "brand": m["brand"], "pack_size": m["pack_size"],
                "image_url": m["image_url"], "store_id": m["store_id"], "store_name": m["store_name"],
                "pack_price": m["price"], "was_price": m["was_price"], "promo_note": m["promo_note"],
                "is_special": m["on_special"], "is_freezable": False, "lifestyle_tags": [],
                "category": m["category"],
            })
        out, seen = [], set()
        for i in range(0, len(cards), 8):  # price a few at a time: stop once the page is full
            batch = [c for c in cards[i:i + 8] if c["id"] not in seen]
            await add_store_prices(db, batch)
            for c in batch:
                # Foodstuffs and Woolworths list the same product separately: show it once
                key = frozenset(p["catalog_id"] for p in c["prices"] if p["catalog_id"]) or {c["id"]}
                if key & seen:
                    continue
                seen |= key
                priced = [p for p in c["prices"] if p["price"] is not None]
                if priced:  # the card's main price is the cheapest store's
                    best = min(priced, key=lambda p: p["price"])
                    c.update(pack_price=best["price"], store_id=best["store_id"], store_name=best["store_name"],
                             was_price=best["was_price"], promo_note=best["promo_note"],
                             is_special=bool(best["on_special"]))  # only when the cheapest one is a deal
                out.append(c)
            if len(out) >= limit:
                break
        out = out[:limit]
        return {"query": q, "items": out, "counts": counts, "total": len(names)}
    finally:
        await db.close()


async def local_matches(db, q: str, need: str = "", limit: int = 8, per_store: bool = False,
                        food_only: bool = True) -> list[dict]:
    """
    Best local products for an ingredient: every word must match, plain products first.
    No exact match ('beef strips')? Fall back to the main food word ('beef'); those rows
    carry approx=True so the page can say "closest match".
    per_store: one row per product per store (for the product list), else one per product.
    """
    term = search_term(q)
    qw = words(term) - _DESCRIBERS or words(term)
    found = await _matches(db, term, qw, need, limit, per_store, food_only)
    if found:
        return found
    # fallback: drop words that only say how it is cut or served, then try each food word alone
    core = qw - _FORMS
    tries = [core] if core and core != qw else []
    tries += [{w} for w in sorted(core or qw, key=lambda w: (w in _FORMS, -len(w))) if {w} != core]
    for t in tries:
        found = await _matches(db, term, t, need, limit, per_store, food_only)
        if found:
            for m in found:
                m["approx"] = True
            return found
    return []


# Words for how a food is cut or served, not what it is ('beef strips' -> beef)
_FORMS = {"strip", "piece", "chunk", "cube", "slice", "steak", "fillet", "mince", "minced", "breast", "thigh",
          "wing", "leg", "drumstick", "shredded", "cooked", "leftover", "stir", "fry", "dice", "florette",
          "floret", "leaf", "leave", "sprig", "clove", "head", "bunch", "wedge", "ring", "stick"}


async def _matches(db, term: str, qw: set[str], need: str, limit: int, per_store: bool,
                   food_only: bool = True) -> list[dict]:
    if True:
        canned = bool(words(term) & {"canned", "tinned", "tin", "can"})
        ws = sorted(qw, key=len, reverse=True)[:2]
        if not ws:
            return []
        full = "lower(COALESCE(cp.brand,'') || ' ' || cp.name)"
        cond = " AND ".join(f"{full} LIKE ?" for _ in ws)
        skip = _NOT_FOOD if food_only else ()  # the Shop search also finds toilet paper and dog food
        not_food = " AND ".join(
            "lower(COALESCE(cp.category,'') || ' ' || COALESCE(cp.subcategory,'')) NOT LIKE ?" for _ in skip) or "1"
        rows = await _fetchall(
            db,
            f"""SELECT cp.id, cp.name, cp.brand, cp.size_text, cp.category, cp.subcategory, cp.image_path,
                       cp.home_cat, p.store_id, p.price_cents, p.was_cents, p.unit_price_cents, p.unit_basis,
                       p.promo_type, p.promo_qty, p.promo_total_cents,
                       COALESCE(s.store_name, s.name) AS store_name
                FROM store_prices p JOIN catalog_products cp ON cp.id = p.product_id
                JOIN stores s ON s.id = p.store_id AND mine(s.id)
                WHERE p.store_id IN (SELECT id FROM stores WHERE mine(id)) AND {cond} AND {not_food}
                LIMIT 6000""",
            [f"%{w}%" for w in ws] + [f"%{w}%" for w in skip],
        )
        best: dict[int, dict] = {}
        for r in rows:
            nw = {w for w in words(r["name"]) if not any(ch.isdigit() for ch in w)}  # drop '12pk', '7pk'
            if not qw <= nw:  # every word of the ingredient must be in the product name
                continue
            # How plain is it? Describing words ('free range', 'brown', 'grated') cost little;
            # any other extra word probably makes it another food ('garlic butter', 'pickled onions').
            extra = nw - qw
            neutral = extra & _NEUTRAL
            other = extra - _NEUTRAL
            sc = 1 / (1 + 2 * len(other) + 0.2 * len(neutral))
            if other & _CHANGES_THE_FOOD:
                sc *= 0.3
            # the shop files it under the ingredient itself (sub-category 'Eggs' for eggs)
            if qw & words(r["subcategory"] or ""):
                sc *= 1.5
            # 'canned tomatoes' wants the tin, not fresh tomatoes
            if canned:
                place = f"{r['category'] or ''} {r['subcategory'] or ''} {r['name']} {r['size_text'] or ''}".lower()
                sc *= 2 if any(w in place for w in ("canned", "tinned", " can", "chopped", "diced", "crushed")) else 0.5
            if sc <= 0:
                continue
            pv = price_view(r)
            unit = (r["unit_price_cents"] or 0) / 100
            label = "ea"
            if r["unit_basis"] in ("kg", "L"):
                unit, label = unit / 10, ("100g" if r["unit_basis"] == "kg" else "100ml")
            elif (r["size_text"] or "").strip().lower() in ("kg", "per kg"):
                unit, label = pv["price"] / 10, "100g"  # sold by weight: the price is per kg
            cost = cost_for({"pack_price": pv["price"], "pack_size": r["size_text"], "unit_price": unit,
                             "unit_label": label}, need) if need else pv["price"]
            cand = {"catalog_id": r["id"], "name": r["name"], "brand": r["brand"], "pack_size": r["size_text"],
                    "category": r["category"], "subcategory": r["subcategory"], "home_cat": r["home_cat"],
                    "image_url": r["image_path"], "store_id": r["store_id"], "store_name": r["store_name"],
                    "price": pv["price"], "was_price": pv["was_price"], "promo_note": pv["promo_note"],
                    "cost_for_need": round(cost, 2), "score": sc, "on_special": pv["on_special"],
                    "approx": False}
            k = (r["id"], r["store_id"]) if per_store else r["id"]
            old = best.get(k)
            if not old or cand["cost_for_need"] < old["cost_for_need"]:
                best[k] = cand
        # good matches first (3 broad tiers), then cheapest for the amount needed
        def tier(s: float) -> int:
            return 2 if s >= 0.7 else 1 if s >= 0.3 else 0
        return sorted(best.values(), key=lambda m: (-tier(m["score"]), m["cost_for_need"]))[:limit]


@router.get("/{catalog_id}")
async def product(catalog_id: int):
    db = await get_db()
    try:
        rows = await _fetchall(db, "SELECT * FROM catalog_products WHERE id = ?", (catalog_id,))
        if not rows:
            raise HTTPException(status_code=404, detail="Product not found")
        p = rows[0]
        stores = await _stores(db)
        full_name = f"{p['brand'] or ''} {p['name']}".strip()
        prices = await prices_at_stores(db, catalog_id, full_name, p["size_text"], stores)
        priced = [x for x in prices if x["price"] is not None]
        cheapest = min(priced, key=lambda x: x["price"]) if priced else None

        # 30-day history for each store's version of this product
        since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")
        history = {}
        for x in priced:
            pts = await _fetchall(
                db,
                """SELECT changed_at, price_cents, promo_type, promo_total_cents FROM price_changes
                   WHERE store_id = ? AND product_id = ? AND changed_at >= ? ORDER BY changed_at""",
                (x["store_id"], x["catalog_id"], since),
            )
            history[x["store_id"]] = [
                {"at": h["changed_at"],
                 "price": round((h["promo_total_cents"] if h["promo_type"] == "club" and h["promo_total_cents"]
                                 else h["price_cents"]) / 100, 2)}
                for h in pts
            ]
        return {
            "id": p["id"], "name": p["name"], "brand": p["brand"], "pack_size": p["size_text"],
            "category": p["category"], "subcategory": p["subcategory"], "image_url": p["image_path"],
            "barcode": p["barcode"], "prices": prices, "cheapest_store_id": cheapest["store_id"] if cheapest else None,
            "history": history, "tip": _stockup_tip(p["category"], p["name"], cheapest),
        }
    finally:
        await db.close()
