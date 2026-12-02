"""
Seed script: inserts stores, recipes, recipe_ingredients and sample products.
Run once: python seed.py
Safe to re-run (uses INSERT OR IGNORE / checks existence first).
"""
import asyncio
import json
import os
import sys
import aiosqlite

sys.path.insert(0, os.path.dirname(__file__))

from database import init_db, DB_PATH

STORES_FILE = os.path.join(os.path.dirname(__file__), "data", "seed_stores.json")
RECIPES_FILE = os.path.join(os.path.dirname(__file__), "data", "seed_recipes.json")

# 20 sample products per store (mix of specials + regular)
SAMPLE_PRODUCTS = [
    # Produce
    {"name": "Baby Spinach", "category": "Produce", "aisle": "Produce", "pack_size": "120g", "pack_price": 3.49, "unit_price": 2.91, "shelf_life_days": 3, "is_freezable": 0, "is_special": 1, "discount_pct": 20, "lifestyle_tags": ["plant-based", "fitness"]},
    {"name": "Broccoli", "category": "Produce", "aisle": "Produce", "pack_size": "each", "pack_price": 2.99, "unit_price": 2.99, "shelf_life_days": 5, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": ["plant-based", "fitness"]},
    {"name": "Cherry Tomatoes", "category": "Produce", "aisle": "Produce", "pack_size": "250g", "pack_price": 4.49, "unit_price": 1.80, "shelf_life_days": 5, "is_freezable": 0, "is_special": 1, "discount_pct": 15, "lifestyle_tags": []},
    {"name": "Kumara", "category": "Produce", "aisle": "Produce", "pack_size": "1kg", "pack_price": 3.99, "unit_price": 0.40, "shelf_life_days": 14, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": []},
    # Meat
    {"name": "Chicken Thighs", "category": "Meat", "aisle": "Meat", "pack_size": "1kg", "pack_price": 8.99, "unit_price": 0.90, "shelf_life_days": 3, "is_freezable": 1, "is_special": 1, "discount_pct": 25, "lifestyle_tags": ["kids", "fitness"]},
    {"name": "Rump Steak", "category": "Meat", "aisle": "Meat", "pack_size": "400g", "pack_price": 12.99, "unit_price": 3.25, "shelf_life_days": 3, "is_freezable": 1, "is_special": 0, "discount_pct": 0, "lifestyle_tags": ["fitness"]},
    {"name": "Lamb Chops", "category": "Meat", "aisle": "Meat", "pack_size": "800g", "pack_price": 15.99, "unit_price": 2.00, "shelf_life_days": 3, "is_freezable": 1, "is_special": 1, "discount_pct": 30, "lifestyle_tags": ["fitness"]},
    {"name": "Salmon Fillet", "category": "Seafood", "aisle": "Meat", "pack_size": "300g", "pack_price": 11.99, "unit_price": 4.00, "shelf_life_days": 2, "is_freezable": 1, "is_special": 0, "discount_pct": 0, "lifestyle_tags": ["fitness"]},
    # Chilled / Dairy
    {"name": "Cream", "category": "Chilled", "aisle": "Chilled", "pack_size": "300ml", "pack_price": 2.99, "unit_price": 1.00, "shelf_life_days": 10, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": []},
    {"name": "Firm Tofu", "category": "Chilled", "aisle": "Chilled", "pack_size": "400g", "pack_price": 3.49, "unit_price": 0.87, "shelf_life_days": 7, "is_freezable": 0, "is_special": 1, "discount_pct": 20, "lifestyle_tags": ["plant-based"]},
    {"name": "Yogurt Pouch 4pk", "category": "Chilled", "aisle": "Chilled", "pack_size": "4x70g", "pack_price": 4.99, "unit_price": 1.78, "shelf_life_days": 21, "is_freezable": 0, "is_special": 1, "discount_pct": 15, "lifestyle_tags": ["kids"]},
    {"name": "Cheese Sticks 6pk", "category": "Chilled", "aisle": "Chilled", "pack_size": "6x20g", "pack_price": 3.99, "unit_price": 3.33, "shelf_life_days": 30, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": ["kids"]},
    # Pantry
    {"name": "Basmati Rice 2kg", "category": "Pantry", "aisle": "Pantry", "pack_size": "2kg", "pack_price": 5.99, "unit_price": 0.30, "shelf_life_days": 730, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": []},
    {"name": "Pasta 500g", "category": "Pantry", "aisle": "Pantry", "pack_size": "500g", "pack_price": 1.99, "unit_price": 0.40, "shelf_life_days": 730, "is_freezable": 0, "is_special": 1, "discount_pct": 10, "lifestyle_tags": []},
    {"name": "Pasta Sauce 500g", "category": "Pantry", "aisle": "Pantry", "pack_size": "500g", "pack_price": 3.49, "unit_price": 0.70, "shelf_life_days": 365, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": []},
    {"name": "Butter Chicken Sauce", "category": "Pantry", "aisle": "Pantry", "pack_size": "400ml", "pack_price": 4.49, "unit_price": 1.12, "shelf_life_days": 365, "is_freezable": 0, "is_special": 1, "discount_pct": 20, "lifestyle_tags": ["kids"]},
    # Deli / Ready-to-Eat
    {"name": "Rotisserie Chicken", "category": "Deli", "aisle": "Chilled", "pack_size": "each ~1kg", "pack_price": 12.99, "unit_price": 1.30, "shelf_life_days": 2, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": ["zero-cook", "kids"]},
    {"name": "Coleslaw Mix 400g", "category": "Produce", "aisle": "Produce", "pack_size": "400g", "pack_price": 2.99, "unit_price": 0.75, "shelf_life_days": 4, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": ["zero-cook"]},
    # Pet
    {"name": "Cat Food 12pk Pouches", "category": "Pet", "aisle": "Pet", "pack_size": "12x85g", "pack_price": 8.99, "unit_price": 0.88, "shelf_life_days": 730, "is_freezable": 0, "is_special": 1, "discount_pct": 25, "lifestyle_tags": ["pets"]},
    {"name": "Dog Food 1.5kg", "category": "Pet", "aisle": "Pet", "pack_size": "1.5kg", "pack_price": 11.99, "unit_price": 0.80, "shelf_life_days": 365, "is_freezable": 0, "is_special": 0, "discount_pct": 0, "lifestyle_tags": ["pets"]},
]

# Price variance per store (multipliers so prices differ realistically)
STORE_VARIANCE = [
    # PAK'nSAVE — cheapest overall
    {"pack": 0.92, "unit": 0.92},
    # Woolworths — mid
    {"pack": 1.00, "unit": 1.00},
    # New World — slightly dearer
    {"pack": 1.07, "unit": 1.07},
]


async def seed(create_schema: bool = True):
    # init_db() auto-seeds an empty DB and passes create_schema=False to avoid recursion
    if create_schema:
        await init_db()

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA foreign_keys=ON")
        if True:
            # ── Stores ──────────────────────────────────────────────────
            existing = await db.execute_fetchall("SELECT id FROM stores")
            if not existing:
                stores_data = json.loads(open(STORES_FILE).read())
                for s in stores_data:
                    await db.execute(
                        "INSERT INTO stores (name, suburb, city, lat, lng, loyalty_card) VALUES (?,?,?,?,?,?)",
                        (s["name"], s["suburb"], s["city"], s.get("lat"), s.get("lng"), s.get("loyalty_card")),
                    )
                print(f"[seed] Inserted {len(stores_data)} stores")
            else:
                print(f"[seed] Stores already seeded ({len(existing)} rows)")

            await db.commit()

            # ── Recipes ─────────────────────────────────────────────────
            existing_r = await db.execute_fetchall("SELECT id FROM recipes")
            if not existing_r:
                recipes_data = json.loads(open(RECIPES_FILE).read())
                for r in recipes_data:
                    cur = await db.execute(
                        "INSERT INTO recipes (name, description, prep_mins, servings, tags) VALUES (?,?,?,?,?)",
                        (r["name"], r["description"], r["prep_mins"], r["servings"], json.dumps(r["tags"])),
                    )
                    recipe_id = cur.lastrowid
                    for ing in r.get("ingredients", []):
                        await db.execute(
                            "INSERT INTO recipe_ingredients (recipe_id, ingredient_name, quantity, is_staple, shelf_life_days) VALUES (?,?,?,?,?)",
                            (recipe_id, ing["name"], ing["quantity"], int(ing.get("is_staple", False)), ing.get("shelf_life_days")),
                        )
                print(f"[seed] Inserted {len(recipes_data)} recipes")
            else:
                print(f"[seed] Recipes already seeded ({len(existing_r)} rows)")

            await db.commit()

            # ── Products ─────────────────────────────────────────────────
            existing_p = await db.execute_fetchall("SELECT id FROM products")
            if not existing_p:
                store_rows = await db.execute_fetchall("SELECT id FROM stores ORDER BY id")
                store_ids = [r[0] for r in store_rows]

                for i, store_id in enumerate(store_ids):
                    var = STORE_VARIANCE[i]
                    for p in SAMPLE_PRODUCTS:
                        pack_price = round(p["pack_price"] * var["pack"], 2)
                        unit_price = round(p["unit_price"] * var["unit"], 4)
                        await db.execute(
                            """INSERT INTO products
                               (store_id, name, category, aisle, pack_size, pack_price, unit_price,
                                is_special, discount_pct, shelf_life_days, is_freezable, lifestyle_tags)
                               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                            (
                                store_id,
                                p["name"],
                                p["category"],
                                p["aisle"],
                                p["pack_size"],
                                pack_price,
                                unit_price,
                                int(p["is_special"]),
                                p["discount_pct"],
                                p["shelf_life_days"],
                                int(p["is_freezable"]),
                                json.dumps(p["lifestyle_tags"]),
                            ),
                        )
                total = len(store_ids) * len(SAMPLE_PRODUCTS)
                print(f"[seed] Inserted {total} products ({len(SAMPLE_PRODUCTS)} × {len(store_ids)} stores)")
            else:
                print(f"[seed] Products already seeded ({len(existing_p)} rows)")

            await db.commit()

    print("[seed] Done")


if __name__ == "__main__":
    asyncio.run(seed())
