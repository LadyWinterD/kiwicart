import aiosqlite
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "data", "kiwicart.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS stores (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    suburb       TEXT NOT NULL,
    city         TEXT NOT NULL,
    lat          REAL,
    lng          REAL,
    loyalty_card TEXT
);

CREATE TABLE IF NOT EXISTS products (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id        INTEGER REFERENCES stores(id),
    name            TEXT NOT NULL,
    brand           TEXT,
    category        TEXT,
    aisle           TEXT,
    unit_price      REAL,
    pack_price      REAL,
    pack_size       TEXT,
    is_special      INTEGER DEFAULT 0,
    discount_pct    REAL,
    special_ends    TEXT,
    shelf_life_days INTEGER,
    is_freezable    INTEGER DEFAULT 0,
    lifestyle_tags  TEXT DEFAULT '[]',
    pseudo_discount INTEGER DEFAULT 0,
    scraped_at      TEXT DEFAULT (datetime('now')),
    verified_price  REAL,
    verified_at     TEXT,
    verified_by     TEXT DEFAULT 'neighbor'
);

CREATE TABLE IF NOT EXISTS recipes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT,
    prep_mins   INTEGER,
    servings    INTEGER DEFAULT 2,
    tags        TEXT DEFAULT '[]',
    image_url   TEXT
);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id       INTEGER REFERENCES recipes(id),
    ingredient_name TEXT NOT NULL,
    quantity        TEXT,
    is_staple       INTEGER DEFAULT 0,
    shelf_life_days INTEGER
);

CREATE TABLE IF NOT EXISTS household (
    id              INTEGER PRIMARY KEY DEFAULT 1,
    suburb          TEXT DEFAULT '',
    city            TEXT DEFAULT '',
    loyalty_enabled INTEGER DEFAULT 1,
    lifestyle_tags  TEXT DEFAULT '[]',
    meals_per_week  INTEGER DEFAULT 4,
    servings        INTEGER DEFAULT 2
);

CREATE TABLE IF NOT EXISTS fridge_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    quantity        TEXT,
    shelf_life_days INTEGER,
    detected_at     TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS cart_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER REFERENCES products(id),
    recipe_id  INTEGER REFERENCES recipes(id),
    quantity   INTEGER DEFAULT 1,
    store_id   INTEGER REFERENCES stores(id),
    checked    INTEGER DEFAULT 0,
    added_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS favorites (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type        TEXT NOT NULL,
    ref_id      INTEGER,
    name        TEXT NOT NULL,
    email_alert INTEGER DEFAULT 1,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS favorite_matches (
    favorite_id INTEGER PRIMARY KEY REFERENCES favorites(id) ON DELETE CASCADE,
    deal_json   TEXT NOT NULL,
    matched_on  TEXT NOT NULL,
    alerted     INTEGER DEFAULT 0
);
-- People in the household (one per phone that joined with the family code)
CREATE TABLE IF NOT EXISTS household_members (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    name      TEXT NOT NULL,
    joined_at TEXT DEFAULT (datetime('now'))
);

-- A finished shopping list (every line ticked), kept so it can be bought again
CREATE TABLE IF NOT EXISTS shopping_trips (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    done_at  TEXT DEFAULT (datetime('now')),
    total    REAL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS trip_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    trip_id    INTEGER REFERENCES shopping_trips(id) ON DELETE CASCADE,
    product_id INTEGER REFERENCES products(id),
    store_id   INTEGER REFERENCES stores(id),
    quantity   INTEGER DEFAULT 1,
    item_key   TEXT,
    need       TEXT,
    name       TEXT,
    pack_size  TEXT,
    price      REAL,
    image_url  TEXT,
    store_name TEXT
);
CREATE TABLE IF NOT EXISTS price_corrections (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id     INTEGER REFERENCES products(id),
    reported_price REAL NOT NULL,
    method         TEXT,
    verified       INTEGER DEFAULT 0,
    submitted_at   TEXT DEFAULT (datetime('now'))
);
"""


async def get_db() -> aiosqlite.Connection:
    # several crawls save at once: wait up to a minute for another writer instead of failing
    db = await aiosqlite.connect(DB_PATH, timeout=60)
    db.row_factory = aiosqlite.Row
    # mine(store_id): 1 for the current household's 3 stores (services/tenant.py)
    from services.tenant import stores
    mine = frozenset(stores())
    await db.create_function("mine", 1, lambda sid: 1 if sid in mine else 0, deterministic=True)
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    return db


# Columns added for live supermarket prices (services/live_prices.py).
_PRODUCT_COLUMNS = {
    "source":     "TEXT DEFAULT 'seed'",   # 'seed' (sample data) | 'live' (from the chain's API)
    "ext_id":     "TEXT",                  # chain product id, e.g. 'ww:782515'
    "match_key":  "TEXT",                  # normalised ingredient name, links one item across stores
    "was_price":  "REAL",
    "promo_note": "TEXT",                  # e.g. '2 for $5.00 · Clubcard price'
    "image_url":  "TEXT",
    "unit_label": "TEXT",                  # what unit_price is per: '100g' | '100ml' | 'ea'
}


# Columns added so the household's suburb can pick the nearest real stores
_STORE_COLUMNS = {
    "ext_id":      "TEXT",   # the chain's own store id (Foodstuffs uuid / Woolworths addressId)
    "store_name":  "TEXT",   # e.g. "PAK'nSAVE Kilbirnie"
    "address":     "TEXT",
    "distance_km": "REAL",   # from the household's suburb
    # 1 = one of the household's 3 stores (shown on every page); 0 = only crawled (a region's store)
    "active":      "INTEGER DEFAULT 1",
    "region":      "TEXT",   # e.g. 'wellington': crawled as part of a whole region
}
# store_ids: json [pak, woolworths, new world] picked for the household's suburb; NULL = default area
_HOUSEHOLD_COLUMNS = {"lat": "REAL", "lng": "REAL", "code": "TEXT", "store_ids": "TEXT",
                      "radius_km": "REAL DEFAULT 5",   # stores within this distance of the suburb
                      "skip_store_ids": "TEXT"}         # json: area stores switched off in My household
# What a cart line is ('milk', 'chicken thighs') and how much, so the
# one-stop / split choice can swap it to the same item at another store
_CART_COLUMNS = {"item_key": "TEXT", "need": "TEXT", "added_by": "TEXT"}


async def _add_columns(db, table: str, cols: dict[str, str]) -> None:
    async with db.execute(f"PRAGMA table_info({table})") as cur:
        have = {r[1] for r in await cur.fetchall()}
    for col, ddl in cols.items():
        if col not in have:
            await db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


async def _migrate(db) -> None:
    # Each household has its own list, favourites, trips, members (1 = the owner, the data so far)
    for table in ("cart_items", "favorites", "shopping_trips", "household_members", "fridge_items"):
        await _add_columns(db, table, {"household_id": "INTEGER DEFAULT 1"})
        await db.execute(f"CREATE INDEX IF NOT EXISTS idx_{table}_household ON {table}(household_id)")
    await _add_columns(db, "products", _PRODUCT_COLUMNS)
    await _add_columns(db, "stores", _STORE_COLUMNS)
    await _add_columns(db, "household", _HOUSEHOLD_COLUMNS)
    await db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_household_code ON household(code)")
    # the owner keeps the stores it used before households had their own
    async with db.execute("PRAGMA table_info(stores)") as cur:
        has_active = any(r[1] == "active" for r in await cur.fetchall())
    if has_active:
        await db.execute(
            """UPDATE household SET store_ids =
                   (SELECT json_group_array(id) FROM (SELECT id FROM stores WHERE active = 1 ORDER BY id))
               WHERE id = 1 AND store_ids IS NULL
                 AND (SELECT COUNT(*) FROM stores WHERE active = 1) BETWEEN 1 AND 3""")
    await _add_columns(db, "cart_items", _CART_COLUMNS)
    await db.execute(
        "CREATE INDEX IF NOT EXISTS idx_products_ext ON products(store_id, ext_id)"
    )
    # There is no Woolworths in Thorndon in the chain's store list; use Kilbirnie,
    # next to the PAK'nSAVE, so live prices come from a real store.
    await db.execute(
        """UPDATE stores SET suburb='Kilbirnie', lat=-41.3176, lng=174.7942
           WHERE name='Woolworths' AND suburb='Thorndon'"""
    )


async def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.executescript(SCHEMA)
        await _migrate(db)
        # Seed default household row
        await db.execute(
            "INSERT OR IGNORE INTO household (id) VALUES (1)"
        )
        await db.commit()
    print(f"[db] Initialized at {DB_PATH}")
    # Auto-seed stores/recipes/products on first run
    async with aiosqlite.connect(DB_PATH) as db:
        rows = await db.execute_fetchall("SELECT id FROM stores LIMIT 1")
        if not rows:
            try:
                from seed import seed as _seed
                await _seed(create_schema=False)
            except Exception as e:
                print(f"[db] Auto-seed skipped: {e}")
