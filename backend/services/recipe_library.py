"""
Recipe library: 100 ready-made recipes (60 TheMealDB + 40 USDA MyPlate Kitchen),
tidied once by Gemini (NZ ingredient names, metric amounts, short steps) and priced
from the local price database. Picking recipes is then a database query (instant).

Tables
    recipe_library         one row per recipe
    recipe_library_prices  cheapest good match for each ingredient (refreshed after each price crawl)

Sources (credit is shown on every card)
    TheMealDB  https://www.themealdb.com  (free key '1' is for development / learning)
    USDA MyPlate Kitchen recipes (US government, public domain), via https://myplate.food
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipe_library (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    source        TEXT NOT NULL,       -- 'themealdb' | 'myplate'
    source_id     TEXT NOT NULL,
    source_url    TEXT,
    credit        TEXT,
    name          TEXT NOT NULL,
    description   TEXT,
    cuisine       TEXT,
    difficulty    TEXT,
    prep_mins     INTEGER,
    servings      INTEGER,
    one_pot       INTEGER DEFAULT 0,
    main_ingredient TEXT,
    ingredients   TEXT NOT NULL,       -- json [{name, quantity, is_staple}]
    steps         TEXT NOT NULL,       -- json [str]
    image_path    TEXT,                -- /product-images/recipes/<slug>.webp
    created_at    TEXT,
    UNIQUE (source, source_id)
);
CREATE TABLE IF NOT EXISTS recipe_library_prices (
    stores        TEXT NOT NULL,       -- which 3 stores priced it ('1,2,3', see services/tenant.py)
    recipe_id     INTEGER NOT NULL,
    ingredient    TEXT NOT NULL,
    catalog_id    INTEGER,
    store_id      INTEGER,
    store_name    TEXT,
    product_name  TEXT,
    pack_size     TEXT,
    cost          REAL,
    on_special    INTEGER DEFAULT 0,
    approx        INTEGER DEFAULT 0,
    options       INTEGER DEFAULT 0,
    priced_at     TEXT,
    PRIMARY KEY (stores, recipe_id, ingredient)
);
"""


async def init(db) -> None:
    # prices from before each area had its own: rebuilt by the next reprice
    async with db.execute("PRAGMA table_info(recipe_library_prices)") as cur:
        cols = [r[1] for r in await cur.fetchall()]
    if cols and "stores" not in cols:
        await db.execute("DROP TABLE recipe_library_prices")
    await db.executescript(SCHEMA)
    await db.commit()


_REPRICING: set[str] = set()


async def has_prices(db, key: str) -> bool:
    await init(db)
    async with db.execute("SELECT 1 FROM recipe_library_prices WHERE stores=? LIMIT 1", (key,)) as cur:
        return await cur.fetchone() is not None


async def reprice_for(store_ids) -> None:
    """Price the library for one set of stores (about 40 s), in its own connection."""
    from database import get_db
    from services import tenant
    key = tenant.stores_key(store_ids)
    if key in _REPRICING or not store_ids:
        return
    _REPRICING.add(key)
    try:
        tenant.set_stores(store_ids)  # this task's own copy of the context
        db = await get_db()
        try:
            await reprice(db)
        finally:
            await db.close()
    except Exception as e:
        print(f"[library] repricing {key} failed: {e}")
    finally:
        _REPRICING.discard(key)


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


async def reprice(db) -> int:
    """Price every library ingredient from today's local prices at the current 3 stores
    (the connection's mine()). Returns rows written."""
    from routers.catalog import local_matches
    from services.tenant import stores_key
    key = stores_key()
    await init(db)
    async with db.execute("SELECT id, ingredients FROM recipe_library") as cur:
        recipes = [(r[0], json.loads(r[1])) for r in await cur.fetchall()]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    memo: dict[tuple[str, str], list[dict]] = {}
    rows = []
    t = time.time()
    for rid, ings in recipes:
        for g in ings:
            name, qty = g.get("name", ""), g.get("quantity", "") or ""
            if not name or name.lower() in ("water", "ice", "hot water", "boiling water"):
                continue
            mk = (name.lower(), qty)
            if mk not in memo:
                memo[mk] = await local_matches(db, name, qty, 8)
            ms = memo[mk]
            if ms:
                b = ms[0]
                rows.append((key, rid, name, b["catalog_id"], b["store_id"], b["store_name"], b["name"],
                             b["pack_size"], b["cost_for_need"], int(bool(b.get("on_special"))),
                             int(bool(b.get("approx"))), len(ms), now))
            else:
                rows.append((key, rid, name, None, None, None, None, None, None, 0, 0, 0, now))
    await db.execute("DELETE FROM recipe_library_prices WHERE stores=?", (key,))
    await db.executemany("INSERT OR REPLACE INTO recipe_library_prices VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    await db.commit()
    print(f"[library] priced {len(rows)} ingredients of {len(recipes)} recipes for stores {key} "
          f"in {time.time() - t:.1f}s", flush=True)
    return len(rows)


# Ingredient words (already singular, as _words makes them) for the diet filter
_MEAT = {"chicken", "beef", "pork", "lamb", "mince", "bacon", "ham", "sausage", "fish", "salmon", "tuna",
         "prawn", "shrimp", "steak", "chorizo", "turkey", "anchovy", "anchovie", "seafood", "mussel", "duck",
         "veal", "venison", "prosciutto", "salami", "pancetta", "cod", "hoki", "tarakihi", "snapper",
         "squid", "crab", "lobster", "scallop", "clam", "meat", "meatball", "pepperoni", "gelatine", "lard",
         "oyster", "haddock", "mackerel", "sardine"}
_VEG_PROTEIN = {"egg", "tofu", "bean", "lentil", "chickpea", "tempeh", "paneer", "halloumi", "quinoa"}


def _words(s: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]+", (s or "").lower()) if len(w) > 2}


async def search(db, query: str = "", cuisines: list[str] | None = None, efforts: list[str] | None = None,
                 budget: float | None = None, fridge: list[dict] | None = None,
                 exclude: list[str] | None = None, limit: int = 6, diet: list[str] | None = None,
                 specials_only: bool = False) -> dict:
    """Recipes for the Recipes page, in the same shape as the AI ideas.
    Priced at the household's 3 stores; until those prices are ready (a new area, about
    40 s), the default area's prices are shown and 'repricing' is True."""
    import asyncio
    from services import tenant
    await init(db)
    async with db.execute("SELECT * FROM recipe_library") as cur:
        recipes = [dict(r) for r in await cur.fetchall()]
    key = tenant.stores_key()
    repricing = False
    if not await has_prices(db, key):
        asyncio.create_task(reprice_for(tenant.stores()))
        key, repricing = tenant.stores_key(tenant.DEFAULT_STORES), True
    async with db.execute("SELECT * FROM recipe_library_prices WHERE stores=?", (key,)) as cur:
        prices: dict[tuple[int, str], dict] = {(r["recipe_id"], r["ingredient"]): dict(r) for r in await cur.fetchall()}

    qw = _words(query)
    fridge_words = [_words(f.get("name", "")) for f in (fridge or [])]
    exclude_set = {e.lower() for e in (exclude or [])}
    out = []
    for r in recipes:
        if r["name"].lower() in exclude_set:
            continue
        if cuisines and r["cuisine"] not in cuisines:
            continue
        efforts = efforts or []
        if "quick" in efforts and (r["prep_mins"] or 99) > 25:
            continue
        if "easy" in efforts and r["difficulty"] != "easy":
            continue
        if "one-pot" in efforts and not r["one_pot"]:
            continue
        ings = json.loads(r["ingredients"])
        if diet:
            iw = set().union(*(_words(g["name"]) for g in ings)) if ings else set()
            if "vegetarian" in diet and iw & _MEAT:
                continue
            if "high-protein" in diet and not iw & (_MEAT | _VEG_PROTEIN):
                continue
        if qw:
            hay = _words(f"{r['name']} {r['description']} {r['cuisine']} " + " ".join(g["name"] for g in ings))
            if not qw <= hay:
                continue
        total, unpriced, specials, used = 0.0, [], 0, []
        out_ings = []
        for g in ings:
            p = prices.get((r["id"], g["name"]))
            gw = _words(g["name"])
            in_fridge = bool(gw) and any(gw & fw for fw in fridge_words)
            item = {
                "name": g["name"], "quantity": g.get("quantity", ""), "is_staple": bool(g.get("is_staple")),
                "from_fridge": in_fridge, "price": None, "store": None, "store_id": None, "catalog_id": None,
                "product_name": None, "pack_size": None, "options": 0, "approx": False,
            }
            if p and p["catalog_id"]:
                item.update(price=round(p["cost"], 2), store=p["store_name"], store_id=p["store_id"],
                            catalog_id=p["catalog_id"], product_name=p["product_name"], pack_size=p["pack_size"],
                            options=p["options"], approx=bool(p["approx"]))
            if in_fridge:
                used.append(g["name"])
            elif not item["is_staple"]:
                if item["price"] is not None:
                    total += item["price"]
                    specials += 1 if p and p["on_special"] else 0
                else:
                    unpriced.append(g["name"])
            out_ings.append(item)
        within = budget is None or total <= budget
        servings = r["servings"] or 4
        out.append({
            "id": r["id"], "name": r["name"], "description": r["description"], "cuisine": r["cuisine"],
            "prep_mins": r["prep_mins"], "difficulty": r["difficulty"], "servings": servings,
            "ingredients": out_ings, "steps": json.loads(r["steps"]), "cost": round(total, 2),
            "per_person": round(total / servings, 2), "within_budget": within, "unpriced": unpriced,
            "fridge_used": used, "specials_count": specials, "image_url": r["image_path"],
            "image_kind": "dish" if r["image_path"] else None, "image_credit": r["credit"],
            "image_link": r["source_url"], "source": "library",
        })
    if budget is not None:
        out = [x for x in out if x["within_budget"]]
    if specials_only:
        # "Cook with this week's specials": the most ingredients on special first
        out = [x for x in out if x["specials_count"] > 0]
        out.sort(key=lambda x: (-x["specials_count"], x["cost"]))
    elif fridge:
        out.sort(key=lambda x: (-len(x["fridge_used"]), x["cost"]))
    else:
        # dishes with ingredients on special this week first, then cheapest
        out.sort(key=lambda x: (-min(x["specials_count"], 3), x["cost"]))
    return {"recipes": out[:limit], "total": len(out), "repricing": repricing}
