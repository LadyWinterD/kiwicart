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
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA journal_mode=WAL")
    await db.execute("PRAGMA foreign_keys=ON")
    return db


async def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.executescript(SCHEMA)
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
