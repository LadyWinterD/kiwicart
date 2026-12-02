import json
from fastapi import APIRouter, HTTPException
from database import get_db
from models.product import CartAddRequest
from services.optimizer import one_stop_cheapest, split_basket_optimal, compute_savings

router = APIRouter(prefix="/cart", tags=["cart"])


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchall()


async def _fetchone(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchone()


async def _get_enriched_cart(db):
    rows = await _fetchall(
        db,
        """
        SELECT
            ci.id, ci.product_id, ci.recipe_id, ci.quantity, ci.store_id, ci.checked,
            p.name AS product_name, p.category, p.aisle, p.pack_size,
            p.pack_price, p.unit_price, p.is_special, p.discount_pct,
            p.shelf_life_days, p.is_freezable, p.lifestyle_tags,
            s.name AS store_name, s.suburb
        FROM cart_items ci
        LEFT JOIN products p ON ci.product_id = p.id
        LEFT JOIN stores s   ON ci.store_id   = s.id
        ORDER BY p.aisle, ci.id
        """,
    )
    items = []
    for r in rows:
        d = dict(r)
        d["lifestyle_tags"] = json.loads(d.get("lifestyle_tags") or "[]")
        d["checked"] = bool(d["checked"])
        d["is_special"] = bool(d.get("is_special"))
        d["is_freezable"] = bool(d.get("is_freezable"))
        items.append(d)
    return items


@router.get("")
async def get_cart():
    db = await get_db()
    try:
        return await _get_enriched_cart(db)
    finally:
        await db.close()


@router.post("/add")
async def add_to_cart(body: CartAddRequest):
    if not body.product_id and not body.recipe_id:
        raise HTTPException(status_code=400, detail="Provide product_id or recipe_id")

    db = await get_db()
    try:
        if body.recipe_id and not body.product_id:
            ings = await _fetchall(
                db,
                "SELECT ingredient_name FROM recipe_ingredients WHERE recipe_id=? AND is_staple=0",
                (body.recipe_id,),
            )
            added = 0
            for ing in ings:
                prod = await _fetchone(
                    db,
                    """SELECT p.id, p.store_id FROM products p
                       WHERE lower(p.name) LIKE lower(?) ORDER BY p.unit_price ASC LIMIT 1""",
                    (f"%{ing[0]}%",),
                )
                if prod:
                    await db.execute(
                        "INSERT INTO cart_items (product_id, recipe_id, store_id, quantity) VALUES (?,?,?,?)",
                        (prod[0], body.recipe_id, prod[1], body.quantity),
                    )
                    added += 1
            await db.commit()
            return {"added": added, "recipe_id": body.recipe_id}

        store_id = body.store_id
        if not store_id and body.product_id:
            row = await _fetchone(
                db, "SELECT store_id FROM products WHERE id=?", (body.product_id,)
            )
            store_id = row[0] if row else None

        await db.execute(
            "INSERT INTO cart_items (product_id, recipe_id, store_id, quantity) VALUES (?,?,?,?)",
            (body.product_id, body.recipe_id, store_id, body.quantity),
        )
        await db.commit()
        return {"status": "added"}
    finally:
        await db.close()


@router.delete("/{item_id}")
async def remove_cart_item(item_id: int):
    db = await get_db()
    try:
        await db.execute("DELETE FROM cart_items WHERE id=?", (item_id,))
        await db.commit()
        return {"status": "removed"}
    finally:
        await db.close()


@router.patch("/{item_id}/check")
async def check_cart_item(item_id: int):
    db = await get_db()
    try:
        await db.execute(
            "UPDATE cart_items SET checked = NOT checked WHERE id=?", (item_id,)
        )
        await db.commit()
        return {"status": "toggled"}
    finally:
        await db.close()


@router.post("/clear")
async def clear_cart():
    db = await get_db()
    try:
        await db.execute("DELETE FROM cart_items")
        await db.commit()
        return {"status": "cleared"}
    finally:
        await db.close()


@router.post("/optimize")
async def optimize_cart():
    db = await get_db()
    try:
        pid_rows = await _fetchall(
            db, "SELECT DISTINCT product_id FROM cart_items WHERE product_id IS NOT NULL"
        )
        if not pid_rows:
            return {"one_stop": None, "split_basket": None, "savings": None, "item_count": 0}

        cart_products = []
        for (pid,) in pid_rows:
            name_row = await _fetchone(db, "SELECT name FROM products WHERE id=?", (pid,))
            if not name_row:
                continue
            product_name = name_row[0]

            variants = await _fetchall(
                db,
                """SELECT p.id, p.store_id, s.name || ' ' || s.suburb AS store_name,
                          COALESCE(p.verified_price, p.pack_price) AS pack_price,
                          p.unit_price
                   FROM products p
                   JOIN stores s ON p.store_id = s.id
                   WHERE lower(p.name) = lower(?)
                   ORDER BY p.unit_price ASC""",
                (product_name,),
            )
            cart_products.append(
                {
                    "product_name": product_name,
                    "variants": [
                        {
                            "store_id": v[1],
                            "store_name": v[2],
                            "pack_price": float(v[3]),
                            "unit_price": float(v[4]),
                        }
                        for v in variants
                    ],
                }
            )

        one_stop = one_stop_cheapest(cart_products)
        split = split_basket_optimal(cart_products)
        savings = compute_savings(one_stop["total"], split["total"])

        return {
            "one_stop": one_stop,
            "split_basket": split,
            "savings": savings,
            "item_count": len(cart_products),
        }
    finally:
        await db.close()
