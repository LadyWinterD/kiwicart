# KiwiCart AI — Technical Design

## 1. Full-Stack Folder Structure

```
kiwicart/
├── frontend/                        # Next.js 14 App Router + Tailwind PWA
│   ├── public/
│   │   ├── manifest.json
│   │   └── icons/
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx
│   │   │   ├── discover/page.tsx    # FR-1 Meal assistant
│   │   │   ├── fridge/page.tsx      # FR-2 Fridge scanner + cart
│   │   │   └── radar/page.tsx       # FR-3 Deal radar
│   │   ├── components/
│   │   │   ├── layout/BottomNav.tsx
│   │   │   ├── layout/ProfileDrawer.tsx
│   │   │   ├── discover/ChatWidget.tsx
│   │   │   ├── discover/MenuCard.tsx
│   │   │   ├── discover/SpecialsGenerator.tsx
│   │   │   ├── fridge/CameraCapture.tsx
│   │   │   ├── fridge/FridgeResults.tsx
│   │   │   ├── fridge/CartChecklist.tsx
│   │   │   ├── radar/DealCard.tsx
│   │   │   ├── radar/FavoritesWatchlist.tsx
│   │   │   └── radar/PriceOptimizer.tsx
│   │   ├── lib/
│   │   │   ├── api.ts
│   │   │   ├── imageCompress.ts     # <200KB client compression
│   │   │   └── types.ts
│   │   └── hooks/
│   │       ├── useHousehold.ts
│   │       └── useCart.ts
│   └── package.json
│
├── backend/                         # Python FastAPI
│   ├── main.py
│   ├── database.py
│   ├── models/
│   │   ├── household.py
│   │   ├── product.py
│   │   ├── recipe.py
│   │   └── price.py
│   ├── routers/
│   │   ├── household.py
│   │   ├── specials.py
│   │   ├── recipes.py
│   │   ├── fridge.py
│   │   ├── cart.py
│   │   ├── favorites.py
│   │   └── prices.py
│   ├── services/
│   │   ├── gemini.py
│   │   ├── scraper.py
│   │   ├── optimizer.py
│   │   ├── shelf_life.py
│   │   └── email_alert.py
│   ├── data/
│   │   ├── seed_stores.json
│   │   ├── seed_recipes.json
│   │   └── kiwicart.db
│   ├── .github/workflows/
│   │   └── daily_scrape.yml         # GitHub Actions cron 06:00 NZST
│   └── requirements.txt
│
└── README.md
```

---

## 2. SQLite Database Schema

```sql
CREATE TABLE stores (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    suburb       TEXT NOT NULL,
    city         TEXT NOT NULL,
    lat          REAL,
    lng          REAL,
    loyalty_card TEXT
);

CREATE TABLE products (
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
    lifestyle_tags  TEXT,
    pseudo_discount INTEGER DEFAULT 0,
    scraped_at      TEXT DEFAULT (datetime('now')),
    verified_price  REAL,
    verified_at     TEXT,
    verified_by     TEXT DEFAULT 'neighbor'
);

CREATE TABLE recipes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT,
    prep_mins   INTEGER,
    servings    INTEGER DEFAULT 2,
    tags        TEXT,
    image_url   TEXT
);

CREATE TABLE recipe_ingredients (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id       INTEGER REFERENCES recipes(id),
    ingredient_name TEXT NOT NULL,
    quantity        TEXT,
    is_staple       INTEGER DEFAULT 0,
    shelf_life_days INTEGER
);

CREATE TABLE household (
    id              INTEGER PRIMARY KEY DEFAULT 1,
    suburb          TEXT,
    city            TEXT,
    loyalty_enabled INTEGER DEFAULT 1,
    lifestyle_tags  TEXT,
    meals_per_week  INTEGER DEFAULT 4,
    servings        INTEGER DEFAULT 2
);

CREATE TABLE fridge_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL,
    quantity        TEXT,
    shelf_life_days INTEGER,
    detected_at     TEXT DEFAULT (datetime('now'))
);

CREATE TABLE cart_items (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER REFERENCES products(id),
    recipe_id  INTEGER REFERENCES recipes(id),
    quantity   INTEGER DEFAULT 1,
    store_id   INTEGER REFERENCES stores(id),
    checked    INTEGER DEFAULT 0,
    added_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE favorites (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    type        TEXT NOT NULL,
    ref_id      INTEGER,
    name        TEXT NOT NULL,
    email_alert INTEGER DEFAULT 1,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE price_corrections (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id     INTEGER REFERENCES products(id),
    reported_price REAL NOT NULL,
    method         TEXT,
    verified       INTEGER DEFAULT 0,
    submitted_at   TEXT DEFAULT (datetime('now'))
);
```

---

## 3. FastAPI Endpoints

| Method | Path | Priority |
|--------|------|----------|
| `GET` | `/household` | P0 |
| `PUT` | `/household` | P0 |
| `GET` | `/recipes` | P0 |
| `POST` | `/recipes/menu` | P0 |
| `POST` | `/recipes/match` | P1 |
| `POST` | `/fridge/scan` | P1 |
| `GET` | `/cart` | P0 |
| `POST` | `/cart/add` | P0 |
| `DELETE` | `/cart/{item_id}` | P0 |
| `POST` | `/cart/optimize` | P0 |
| `PATCH` | `/cart/{item_id}/check` | P0 |
| `GET` | `/specials` | P2 |
| `POST` | `/specials/scan` | P2 |
| `GET` | `/specials/digest` | P2 |
| `GET` | `/favorites` | P2 |
| `POST` | `/favorites` | P2 |
| `DELETE` | `/favorites/{id}` | P2 |
| `POST` | `/favorites/alert/simulate` | P2 |
| `POST` | `/prices/fix` | P1 |
| `POST` | `/prices/verify` | P1 |

---

## 4. Gemini Vision JSON Schemas

### Fridge Scanner (`POST /fridge/scan`)
```json
{
  "type": "object",
  "required": ["items"],
  "properties": {
    "items": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["name", "estimated_quantity", "shelf_life_days"],
        "properties": {
          "name":               { "type": "string" },
          "estimated_quantity": { "type": "string" },
          "shelf_life_days":    { "type": "integer" },
          "is_staple":          { "type": "boolean" },
          "confidence":         { "type": "number", "minimum": 0, "maximum": 1 }
        }
      }
    }
  }
}
```

### Shelf-Tag Verifier (`POST /prices/verify`)
```json
{
  "type": "object",
  "required": ["product_name", "pack_price", "pack_size", "unit_price", "unit"],
  "properties": {
    "product_name":  { "type": "string" },
    "pack_price":    { "type": "number" },
    "pack_size":     { "type": "string" },
    "unit_price":    { "type": "number" },
    "unit":          { "type": "string", "enum": ["per_100g", "per_100ml", "per_unit"] },
    "is_special":    { "type": "boolean" },
    "special_label": { "type": "string" },
    "confidence":    { "type": "number", "minimum": 0, "maximum": 1 }
  }
}
```

### Specials AI Filter (`POST /specials/scan`)
```json
{
  "type": "object",
  "required": ["items"],
  "properties": {
    "items": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["product_name", "is_genuine_deal", "lifestyle_tags"],
        "properties": {
          "product_name":    { "type": "string" },
          "is_genuine_deal": { "type": "boolean" },
          "pseudo_reason":   { "type": "string" },
          "lifestyle_tags":  {
            "type": "array",
            "items": { "type": "string", "enum": ["kids","pets","fitness","plant-based","zero-cook","general"] }
          },
          "shelf_life_days": { "type": "integer" },
          "is_freezable":    { "type": "boolean" }
        }
      }
    }
  }
}
```

### Recipe Matcher (`POST /recipes/match`)
```json
{
  "type": "object",
  "required": ["matches"],
  "properties": {
    "matches": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["recipe_id", "match_pct", "missing_ingredients", "mode"],
        "properties": {
          "recipe_id":   { "type": "integer" },
          "recipe_name": { "type": "string" },
          "match_pct":   { "type": "number", "minimum": 0, "maximum": 100 },
          "mode":        { "type": "string", "enum": ["zero_spend","one_item_topup","needs_shopping"] },
          "missing_ingredients": {
            "type": "array",
            "items": {
              "type": "object",
              "properties": {
                "name":       { "type": "string" },
                "on_special": { "type": "boolean" },
                "store":      { "type": "string" }
              }
            }
          },
          "eat_order": { "type": "integer" }
        }
      }
    }
  }
}
```
