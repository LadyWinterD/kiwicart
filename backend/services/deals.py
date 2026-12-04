"""Turn store_prices rows (services/price_db.py) into the deal cards the app shows."""
from __future__ import annotations

import json

from services.categories import BY_KEY
from services.live_prices import guess_shelf_life
from services.shelf_life import stockup_advice

_SQL = """
SELECT p.store_id, p.product_id, p.price_cents, p.was_cents, p.unit_price_cents, p.unit_basis,
       p.promo_type, p.promo_qty, p.promo_total_cents, p.club_only, p.promo_ends, p.scraped_at,
       cp.name, cp.brand, cp.size_text, cp.category, cp.subcategory, cp.image_path, cp.source,
       s.name AS store_name, s.suburb AS store_suburb
FROM store_prices p
JOIN catalog_products cp ON cp.id = p.product_id
JOIN stores s ON s.id = p.store_id AND mine(s.id)
WHERE p.store_id IN (SELECT id FROM stores WHERE mine(id))  -- lets SQLite use the (store_id, promo_type) index
  AND p.promo_type IS NOT NULL {extra}
"""

CLUB_NAME = {"foodstuffs": "Clubcard", "woolworths": "Everyday Rewards"}


def _deal(r: dict, meals_per_week: int) -> dict:
    price = r["price_cents"] / 100
    was = r["was_cents"] / 100 if r["was_cents"] else None
    note = None
    disc = None
    if r["promo_type"] == "club" and r["promo_total_cents"]:
        club = r["promo_total_cents"] / 100
        note = f"{CLUB_NAME.get(r['source'], 'Member')} price"
        was, price = price, club  # show the member price, normal price struck through
    elif r["promo_type"] == "multibuy" and r["promo_qty"] and r["promo_total_cents"]:
        each = r["promo_total_cents"] / 100 / r["promo_qty"]
        note = f"{r['promo_qty']} for ${r['promo_total_cents'] / 100:.2f}"
        if each < price:
            disc = round((price - each) / price * 100, 1)
    if was and was > price:
        disc = round((was - price) / was * 100, 1)
    shelf, freezable = guess_shelf_life(r["category"] or "", r["name"])
    d = {
        "id": r["product_id"],  # catalog product id
        "store_id": r["store_id"],
        "name": r["name"], "brand": r["brand"], "category": r["category"], "aisle": r["category"],
        "pack_size": r["size_text"], "pack_price": round(price, 2), "was_price": was,
        "unit_price": round(r["unit_price_cents"] / 100, 2) if r["unit_price_cents"] else None,
        "unit_label": r["unit_basis"], "discount_pct": disc, "promo_note": note,
        "special_ends": r["promo_ends"], "is_special": True,
        "shelf_life_days": shelf, "is_freezable": freezable, "lifestyle_tags": [],
        "store_name": r["store_name"], "store_suburb": r["store_suburb"],
        "image_url": r["image_path"], "source": "live", "scraped_at": r["scraped_at"],
    }
    d["stockup"] = stockup_advice(d, meals_per_week)
    return d


def _category_sql(key: str | None) -> tuple[str, list[str]]:
    """Each product is in exactly one home-page category (catalog_products.home_cat)."""
    if not BY_KEY.get(key or ""):
        return "", []
    return "AND cp.home_cat = ?", [key]


# "What suits you?" chips. Matched mainly on the shop's own category / sub-category
# (product names are too loose: 'Snoop Dogg' wine, 'chicken flavour' chips).
LIFESTYLE: dict[str, dict[str, list[str]]] = {
    "kids":        {"cat": ["baby", "toddler", "lunchbox"], "name": ["kids", "lunchbox"]},
    "pets":        {"cat": ["pet"], "name": []},
    "fitness":     {"cat": ["meat", "poultry", "seafood", "sports nutrition"],
                    "name": ["protein", "free range eggs", "greek yoghurt"]},
    "plant-based": {"cat": ["fruit", "veg", "meat free"],
                    "name": ["tofu", "plant based", "plant-based", "vegan", "oat milk", "lentils", "chickpeas"]},
    # sub-categories only: the top category "Snacks, Treats & Easy Meals" is mostly chips and chocolate
    "zero-cook":   {"cat": ["ready meal", "ready to eat", "meal kits", "deli meats", "dips, hummus",
                            "fresh salad", "chilled pasta", "dinner"],
                    "name": ["rotisserie", "salad kit", "sushi platter"]},
}
# a name match never counts for pet food or non-food (e.g. 'Oat Milk' body wash)
_NOT_FOR_PEOPLE = ["pet", "dog", "cat ", "health", "body", "beauty", "household", "cleaning", "baby"]


def _cat_sql(words: list[str]) -> tuple[str, list[str]]:
    cond = " OR ".join(
        "lower(COALESCE(cp.category,'') || ' ' || COALESCE(cp.subcategory,'')) LIKE ?" for _ in words
    )
    return f"({cond})", [f"%{w}%" for w in words]


def _tag_sql(tag: str) -> tuple[str, list[str]]:
    spec = LIFESTYLE[tag]
    parts, params = [], []
    if spec["cat"]:
        sql, p = _cat_sql(spec["cat"])
        parts.append(sql)
        params += p
    if spec["name"]:
        name = " OR ".join("lower(' ' || cp.name || ' ') LIKE ?" for _ in spec["name"])
        not_pet = " AND ".join(
            "lower(COALESCE(cp.category,'') || ' ' || COALESCE(cp.subcategory,'') || ' ' || cp.name) NOT LIKE ?"
            for _ in _NOT_FOR_PEOPLE)
        parts.append(f"(({name}) AND {not_pet})")
        params += [f"% {w}%" for w in spec["name"]] + [f"%{w}%" for w in _NOT_FOR_PEOPLE]
    return "(" + " OR ".join(parts) + ")", params


async def browse_deals(db, categories: list[str], tags: list[str], store_id: int | None,
                       sort: str, limit: int, offset: int, meals_per_week: int = 4) -> dict:
    """This week's specials with one-off filters (nothing is saved). Returns {items, total}."""
    where, params = [], []
    keys = [k for k in categories if k in BY_KEY]
    if keys:  # each product has exactly one home-page category
        where.append(f"cp.home_cat IN ({','.join('?' * len(keys))})")
        params += keys
    tag_parts = []
    for t in tags:
        if t in LIFESTYLE:
            sql, p = _tag_sql(t)
            tag_parts.append(sql)
            params += p
    if tag_parts:
        where.append("(" + " OR ".join(tag_parts) + ")")
    if store_id:
        where.append("p.store_id = ?")
        params.append(store_id)
    extra = ("AND " + " AND ".join(where)) if where else ""
    async with db.execute(_SQL.format(extra=extra), params) as cur:
        rows = [dict(r) for r in await cur.fetchall()]
    deals = [_deal(r, meals_per_week) for r in rows]
    if sort == "price":
        deals.sort(key=lambda d: d["pack_price"])
    elif sort == "unit":
        deals.sort(key=lambda d: (d["unit_price"] is None, d["unit_price"] or 0))
    else:
        deals.sort(key=lambda d: (-(d["discount_pct"] or 0), d["pack_price"]))
    # One card per product: the same special at 5 New Worlds is one card (its best deal);
    # the card itself lists the price at every store.
    seen_ids: set[int] = set()
    unique = []
    for d in deals:
        if d["id"] not in seen_ids:
            seen_ids.add(d["id"])
            unique.append(d)
    deals = unique
    if sort not in ("price", "unit") and not store_id:
        # biggest saving first, the three chains taken in turn so one chain does not fill the page
        per: dict[str, list[dict]] = {}
        for d in deals:
            per.setdefault(d["store_name"], []).append(d)
        mixed, queues = [], list(per.values())
        while any(queues):
            for q in queues:
                if q:
                    mixed.append(q.pop(0))
        deals = mixed
    # Fill the page; a card for a product already shown under the other chain's name is skipped.
    page, shown, i = [], set(), offset
    while len(page) < limit and i < len(deals):
        batch = deals[i:i + 8]
        i += len(batch)
        await add_store_prices(db, batch)
        for d in batch:
            key = frozenset(p["catalog_id"] for p in d["prices"] if p["catalog_id"]) or {d["id"]}
            if key & shown or len(page) >= limit:
                if len(page) >= limit:
                    i -= len(batch) - batch.index(d)  # the rest goes on the next page
                    break
                continue
            shown |= key
            page.append(d)
    return {"items": page, "total": len(deals), "next_offset": i if i < len(deals) else None}


async def add_store_prices(db, deals: list[dict]) -> None:
    """Give each card the same product's price at every one of your stores."""
    from services.areas import my_stores
    from services.local_match import prices_at_stores
    stores = await my_stores(db)  # every store in the area, by chain then distance
    for d in deals:
        name = f"{d.get('brand') or ''} {d['name']}".strip()
        d["prices"] = await prices_at_stores(db, d["id"], name, d.get("pack_size"), stores)


async def has_deals(db) -> bool:
    try:
        async with db.execute("SELECT 1 FROM store_prices WHERE promo_type IS NOT NULL LIMIT 1") as cur:
            return (await cur.fetchone()) is not None
    except Exception:  # table not created yet
        return False


async def list_deals(db, limit: int = 50, category: str | None = None, meals_per_week: int = 4,
                     interleave: bool = True) -> list[dict]:
    """Specials, biggest saving first, stores taken in turn so one chain does not fill the page."""
    extra, params = _category_sql(category)
    async with db.execute(_SQL.format(extra=extra), params) as cur:
        rows = [dict(r) for r in await cur.fetchall()]
    deals = [_deal(r, meals_per_week) for r in rows]
    deals.sort(key=lambda d: (-(d["discount_pct"] or 0), d["pack_price"]))
    if not interleave:
        return deals[:limit]
    per_store: dict[int, list[dict]] = {}
    for d in deals:
        per_store.setdefault(d["store_id"], []).append(d)
    out: list[dict] = []
    queues = list(per_store.values())
    while len(out) < limit and any(queues):
        for q in queues:
            if q and len(out) < limit:
                out.append(q.pop(0))
    return out


async def category_tiles(db) -> list[dict]:
    """Home-page tiles: how many different products are on special in each category, in your area
    (a product on special at 5 stores counts once, as it shows as one card)."""
    from services.categories import CATEGORIES
    async with db.execute(
        """SELECT cp.home_cat, COUNT(DISTINCT p.product_id)
           FROM store_prices p JOIN catalog_products cp ON cp.id = p.product_id
           WHERE p.store_id IN (SELECT id FROM stores WHERE mine(id)) AND p.promo_type IS NOT NULL
           GROUP BY cp.home_cat""") as cur:
        counts = {r[0]: r[1] for r in await cur.fetchall()}
    return [{"key": c["key"], "label": c["label"], "count": counts.get(c["key"], 0), "image_url": None}
            for c in CATEGORIES]
