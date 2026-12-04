import json
from typing import Optional
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel
from database import get_db
from models.product import CartAddRequest
from services.optimizer import one_stop_cheapest, split_basket_optimal, compute_savings
from services.scraper import price_ingredients, recipe_needs
from services.tenant import hid

router = APIRouter(prefix="/cart", tags=["cart"])


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchall()


async def _fetchone(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchone()


async def _last_line(db) -> int:
    row = await _fetchone(db, "SELECT COALESCE(MAX(id), 0) FROM cart_items")
    return row[0]


async def _stamp(db, after_id: int, x_member: Optional[str]) -> None:
    """Note who added the new lines (X-Member header from a phone that joined the family)."""
    from routers.family import member_name
    name = member_name(x_member)
    if name:
        await db.execute("UPDATE cart_items SET added_by=? WHERE id > ? AND household_id=?", (name, after_id, hid()))


async def _get_enriched_cart(db):
    rows = await _fetchall(
        db,
        """
        SELECT
            ci.id, ci.product_id, ci.recipe_id, ci.quantity, ci.store_id, ci.checked, ci.added_by,
            p.name AS product_name, p.category, p.aisle, p.pack_size,
            p.pack_price, p.unit_price, p.is_special, p.discount_pct,
            p.shelf_life_days, p.is_freezable, p.lifestyle_tags,
            p.was_price, p.promo_note, p.source, p.match_key, p.image_url, p.unit_label,
            s.name AS store_name, s.suburb
        FROM cart_items ci
        LEFT JOIN products p ON ci.product_id = p.id
        LEFT JOIN stores s   ON ci.store_id   = s.id
        WHERE ci.household_id = ?
        ORDER BY p.aisle, ci.id
        """,
        (hid(),),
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
async def add_to_cart(body: CartAddRequest, x_member: Optional[str] = Header(default=None)):
    if not body.product_id and not body.recipe_id:
        raise HTTPException(status_code=400, detail="Provide product_id or recipe_id")

    db = await get_db()
    mark = await _last_line(db)
    try:
        if body.recipe_id and not body.product_id:
            ings = await _fetchall(
                db,
                "SELECT ingredient_name FROM recipe_ingredients WHERE recipe_id=? AND is_staple=0",
                (body.recipe_id,),
            )
            # Real prices: today's saved lookups, or a live search at every store
            needs = await recipe_needs(db, body.recipe_id)
            priced = await price_ingredients(db, needs) if needs else {}
            added = 0
            missing: list[str] = []
            for name, rows in priced.items():
                if not rows:
                    missing.append(name)
                    continue
                best = rows[0]  # cheapest to buy the amount the recipe needs
                await db.execute(
                    """INSERT INTO cart_items (product_id, recipe_id, store_id, quantity, item_key, need, household_id)
                       VALUES (?,?,?,?,?,?,?)""",
                    (best["product_id"], body.recipe_id, best["store_id"], body.quantity,
                     name, needs.get(name, ""), hid()),
                )
                added += 1
            if added or not needs:
                await _stamp(db, mark, x_member)
                await db.commit()
                return {"added": added, "recipe_id": body.recipe_id, "not_found": missing}

            # Every live lookup failed (offline?) - fall back to whatever is in the DB
            for ing in ings:
                prod = await _fetchone(
                    db,
                    """SELECT p.id, p.store_id FROM products p
                       WHERE lower(p.name) LIKE lower(?) ORDER BY p.unit_price ASC LIMIT 1""",
                    (f"%{ing[0]}%",),
                )
                if prod:
                    await db.execute(
                        "INSERT INTO cart_items (product_id, recipe_id, store_id, quantity, household_id) VALUES (?,?,?,?,?)",
                        (prod[0], body.recipe_id, prod[1], body.quantity, hid()),
                    )
                    added += 1
            await _stamp(db, mark, x_member)
            await db.commit()
            return {"added": added, "recipe_id": body.recipe_id}

        store_id = body.store_id
        if not store_id and body.product_id:
            row = await _fetchone(
                db, "SELECT store_id FROM products WHERE id=?", (body.product_id,)
            )
            store_id = row[0] if row else None

        await db.execute(
            "INSERT INTO cart_items (product_id, recipe_id, store_id, quantity, item_key, household_id) VALUES (?,?,?,?,?,?)",
            (body.product_id, body.recipe_id, store_id, body.quantity,
             (body.item_key or "").strip() or None, hid()),
        )
        await _stamp(db, mark, x_member)
        await db.commit()
        return {"status": "added"}
    finally:
        await db.close()


class DealAddRequest(BaseModel):
    product_id: int  # catalog_products.id (from the local price database)
    store_id: int
    quantity: int = 1


def _catalog_ref(ext_id: str | None) -> tuple[str, str] | None:
    """products.ext_id ('ww:123', 'paknsave:5046503-EA-000') -> (catalog source, catalog ext_id)."""
    if not ext_id or ":" not in ext_id:
        return None
    prefix, ext = ext_id.split(":", 1)
    if prefix == "ww":
        return "woolworths", ext
    if prefix in ("paknsave", "newworld"):
        return "foodstuffs", ext
    return None


async def _ensure_product_row(db, catalog_id: int, store_id: int) -> int | None:
    """A products-table row (what the cart points at) for this store's price of a catalog product."""
    from services.live_prices import chain_of
    r = await _fetchone(
        db,
        """SELECT cp.source, cp.ext_id, cp.name, cp.brand, cp.size_text, cp.category, cp.image_path,
                  p.price_cents, p.was_cents, p.unit_price_cents, p.unit_basis, p.promo_type,
                  p.promo_qty, p.promo_total_cents, s.name AS store
           FROM store_prices p JOIN catalog_products cp ON cp.id = p.product_id
           JOIN stores s ON s.id = p.store_id
           WHERE p.product_id = ? AND p.store_id = ?""",
        (catalog_id, store_id),
    )
    if not r:
        return None
    price = r["price_cents"]
    note = None
    if r["promo_type"] == "club" and r["promo_total_cents"]:
        note, price = "Member price", r["promo_total_cents"]
    elif r["promo_type"] == "multibuy" and r["promo_qty"]:
        note = f"{r['promo_qty']} for ${r['promo_total_cents'] / 100:.2f}"
    was = r["was_cents"] if r["promo_type"] != "club" else r["price_cents"]
    disc = round((was - price) / was * 100, 1) if was and was > price else 0
    chain = chain_of(r["store"]) or r["source"]
    ext = f"ww:{r['ext_id']}" if chain == "woolworths" else f"{chain}:{r['ext_id']}"
    unit = (r["unit_price_cents"] or price) / 100
    if r["unit_basis"] in ("kg", "L"):
        unit, label = unit / 10, ("100g" if r["unit_basis"] == "kg" else "100ml")  # per 100g / 100ml
    else:
        label = "ea"
    row = await _fetchone(db, "SELECT id FROM products WHERE store_id=? AND ext_id=?", (store_id, ext))
    vals = (r["name"], r["brand"], r["category"], r["category"], round(unit, 3), price / 100,
            r["size_text"], 1 if r["promo_type"] else 0, disc, (was or 0) / 100 or None, note,
            r["image_path"], label)
    if row:
        await db.execute(
            """UPDATE products SET name=?, brand=?, category=?, aisle=?, unit_price=?, pack_price=?,
                      pack_size=?, is_special=?, discount_pct=?, was_price=?, promo_note=?, image_url=?,
                      unit_label=?, verified_price=NULL, scraped_at=date('now') WHERE id=?""",
            (*vals, row[0]))
        return row[0]
    cur = await db.execute(
        """INSERT INTO products (name, brand, category, aisle, unit_price, pack_price, pack_size,
                  is_special, discount_pct, was_price, promo_note, image_url, unit_label,
                  store_id, ext_id, source, scraped_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'live',date('now'))""",
        (*vals, store_id, ext))
    return cur.lastrowid


@router.post("/add-deal")
async def add_deal(body: DealAddRequest, x_member: Optional[str] = Header(default=None)):
    """Add a special from the price database (Shop / Radar cards) to the cart."""
    db = await get_db()
    mark = await _last_line(db)
    try:
        pid = await _ensure_product_row(db, body.product_id, body.store_id)
        if pid is None:
            raise HTTPException(status_code=404, detail="That price is not in the database")
        name = (await _fetchone(db, "SELECT name FROM products WHERE id=?", (pid,)))[0]
        await db.execute(
            "INSERT INTO cart_items (product_id, store_id, quantity, item_key, household_id) VALUES (?,?,?,?,?)",
            (pid, body.store_id, body.quantity, name, hid()),
        )
        await _stamp(db, mark, x_member)
        await db.commit()
        return {"status": "added", "cart_product_id": pid}
    finally:
        await db.close()


class CartItemsRequest(BaseModel):
    items: list[dict]  # [{"name": "spring onion", "quantity": "1 bunch"}]


@router.post("/add-items")
async def add_items_by_name(body: CartItemsRequest, x_member: Optional[str] = Header(default=None)):
    """Add ingredients by name: each goes in at the store where it is cheapest right now."""
    needs = {str(i.get("name", "")).strip(): str(i.get("quantity") or "") for i in body.items}
    needs = {k: v for k, v in needs.items() if k}
    if not needs:
        raise HTTPException(status_code=400, detail="No items")
    db = await get_db()
    mark = await _last_line(db)
    try:
        priced = await price_ingredients(db, needs)
        added, missing = [], []
        for name, rows in priced.items():
            if not rows:
                missing.append(name)
                continue
            best = rows[0]
            await db.execute(
                "INSERT INTO cart_items (product_id, store_id, quantity, item_key, need, household_id) VALUES (?,?,1,?,?,?)",
                (best["product_id"], best["store_id"], name, needs.get(name, ""), hid()),
            )
            added.append({"name": name, "product": best["name"], "price": best["cost"]})
        await _stamp(db, mark, x_member)
        await db.commit()
        return {"added": added, "not_found": missing}
    finally:
        await db.close()


@router.delete("/{item_id}")
async def remove_cart_item(item_id: int):
    db = await get_db()
    try:
        await db.execute("DELETE FROM cart_items WHERE id=? AND household_id=?", (item_id, hid()))
        await db.commit()
        return {"status": "removed"}
    finally:
        await db.close()


@router.patch("/{item_id}/check")
async def check_cart_item(item_id: int):
    db = await get_db()
    try:
        await db.execute(
            "UPDATE cart_items SET checked = NOT checked WHERE id=? AND household_id=?", (item_id, hid())
        )
        await db.commit()
        return {"status": "toggled"}
    finally:
        await db.close()


class QuantityRequest(BaseModel):
    quantity: int


@router.patch("/{item_id}/quantity")
async def set_quantity(item_id: int, body: QuantityRequest):
    """How many of this item to buy (0 removes it)."""
    db = await get_db()
    try:
        if body.quantity <= 0:
            await db.execute("DELETE FROM cart_items WHERE id=? AND household_id=?", (item_id, hid()))
        else:
            await db.execute("UPDATE cart_items SET quantity=? WHERE id=? AND household_id=?",
                             (min(body.quantity, 99), item_id, hid()))
        await db.commit()
        return {"status": "ok"}
    finally:
        await db.close()


@router.post("/finish")
async def finish_trip():
    """Every line ticked: fold the ticked lines into a dated trip and clear them from the list."""
    db = await get_db()
    try:
        items = [i for i in await _get_enriched_cart(db) if i["checked"]]
        if not items:
            return {"trip": None}
        total = round(sum((i["pack_price"] or 0) * max(1, i["quantity"] or 1) for i in items), 2)
        cur = await db.execute("INSERT INTO shopping_trips (total, household_id) VALUES (?,?)", (total, hid()))
        trip_id = cur.lastrowid
        for i in items:
            row = await _fetchone(db, "SELECT item_key, need FROM cart_items WHERE id=?", (i["id"],))
            await db.execute(
                """INSERT INTO trip_items (trip_id, product_id, store_id, quantity, item_key, need,
                          name, pack_size, price, image_url, store_name)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (trip_id, i["product_id"], i["store_id"], max(1, i["quantity"] or 1),
                 row["item_key"] if row else None, row["need"] if row else None,
                 i["product_name"], i["pack_size"], i["pack_price"], i["image_url"], i["store_name"]),
            )
            await db.execute("DELETE FROM cart_items WHERE id=?", (i["id"],))
        await db.commit()
        return {"trip": trip_id, "total": total, "items": len(items)}
    finally:
        await db.close()


@router.get("/trips")
async def list_trips(limit: int = 10):
    """Past shopping trips, newest first, with what was bought."""
    db = await get_db()
    try:
        trips = [dict(r) for r in await _fetchall(
            db, "SELECT id, done_at, total FROM shopping_trips WHERE household_id=? ORDER BY id DESC LIMIT ?",
            (hid(), min(limit, 50)))]
        for t in trips:
            t["items"] = [dict(r) for r in await _fetchall(
                db,
                """SELECT id, name, pack_size, price, quantity, image_url, store_name
                   FROM trip_items WHERE trip_id=? ORDER BY id""",
                (t["id"],),
            )]
        return trips
    finally:
        await db.close()


@router.post("/trips/{trip_id}/again")
async def buy_again(trip_id: int, x_member: Optional[str] = Header(default=None)):
    """Put a past trip's items back on the list, at today's price at the same store."""
    db = await get_db()
    mark = await _last_line(db)
    try:
        rows = await _fetchall(
            db, """SELECT t.* FROM trip_items t JOIN shopping_trips s ON s.id = t.trip_id
                   WHERE t.trip_id=? AND s.household_id=?""", (trip_id, hid()))
        if not rows:
            raise HTTPException(status_code=404, detail="Trip not found")
        added = 0
        for r in rows:
            pid = r["product_id"]
            # refresh the price from the price database when we know the catalog product
            p = await _fetchone(db, "SELECT ext_id FROM products WHERE id=?", (pid,)) if pid else None
            ref = _catalog_ref(p["ext_id"]) if p else None
            if ref and r["store_id"]:
                c = await _fetchone(db, "SELECT id FROM catalog_products WHERE source=? AND ext_id=?", ref)
                if c:
                    pid = await _ensure_product_row(db, c[0], r["store_id"]) or pid
            if not pid:
                continue
            await db.execute(
                "INSERT INTO cart_items (product_id, store_id, quantity, item_key, need, household_id) VALUES (?,?,?,?,?,?)",
                (pid, r["store_id"], r["quantity"], r["item_key"] or r["name"], r["need"], hid()),
            )
            added += 1
        await _stamp(db, mark, x_member)
        await db.commit()
        return {"added": added}
    finally:
        await db.close()


@router.post("/clear")
async def clear_cart():
    db = await get_db()
    try:
        await db.execute("DELETE FROM cart_items WHERE household_id=?", (hid(),))
        await db.commit()
        return {"status": "cleared"}
    finally:
        await db.close()


async def _basket_options(db) -> dict:
    """
    For every cart line, the same item at each store, then:
      one_stop     - every line from the single store that has the most of them, cheapest
      split_basket - every line from whichever store is cheapest for it
    Lines remember what they are (item_key), so a line can move between stores.
    """
    from services.local_match import effective_cents, same_product_at_stores

    lines = [dict(r) for r in await _fetchall(
        db,
        """SELECT ci.id, ci.product_id, ci.store_id, ci.quantity, ci.item_key, ci.need,
                  p.name AS product_name, p.match_key, p.pack_size, p.ext_id, p.image_url,
                  COALESCE(p.verified_price, p.pack_price) AS price
           FROM cart_items ci JOIN products p ON p.id = ci.product_id
           WHERE ci.household_id = ?
           ORDER BY ci.id""",
        (hid(),),
    )]
    from services.areas import my_stores
    store_rows = [{**s, "label": s.get("store_name") or f"{s['name']} {s['suburb']}"} for s in await my_stores(db)]
    stores = {r["id"]: r for r in store_rows}
    if not lines:
        return {"item_count": 0, "stores": [], "one_stop": None, "split_basket": None,
                "current": None, "savings": None}

    # 1. Same product at every store from the local price database (fast, no web calls).
    #    Ingredient lines ('600g chicken thighs') keep the amount-aware pricing below.
    local: dict[int, dict[int, dict]] = {}
    for l in lines:
        if l["need"]:
            continue
        ref = _catalog_ref(l["ext_id"])
        cat_id = None
        if ref:
            row = await _fetchone(db, "SELECT id FROM catalog_products WHERE source=? AND ext_id=?", ref)
            cat_id = row[0] if row else None
        local[l["id"]] = await same_product_at_stores(db, cat_id, l["product_name"], l["pack_size"], store_rows)

    # 2. Live lookups only for ingredient lines (amount-aware) and old lines the local
    #    database cannot place at all. A store missing from a local match simply
    #    does not sell that product (we hold each store's full list).
    needs = {}
    for l in lines:
        if l["item_key"] and (l["need"] or not local.get(l["id"])):
            needs[l["item_key"]] = l["need"] or ""
    priced = await price_ingredients(db, needs) if needs else {}

    for l in lines:
        qty = max(1, l["quantity"] or 1)
        cands: dict[int, dict] = {}

        def offer(store_id, product_id, name, pack_size, cost, image=None):
            if store_id not in stores or cost is None:
                return
            c = {"product_id": product_id, "product_name": name, "pack_size": pack_size,
                 "price": round(float(cost) * qty, 2), "image_url": image}
            if store_id not in cands or c["price"] < cands[store_id]["price"]:
                cands[store_id] = c

        for sid, m in local.get(l["id"], {}).items():
            pid = await _ensure_product_row(db, m["id"], sid)
            if pid:
                offer(sid, pid, m["name"], m["size_text"], effective_cents(m) / 100, m["image_path"])
        if l["item_key"] and l["item_key"] in priced:
            for r in priced.get(l["item_key"], []):
                if l["need"] or r["store_id"] not in cands:
                    offer(r["store_id"], r["product_id"], r["name"], r["pack_size"], r["cost"])
        elif not local.get(l["id"]):
            key_sql, key_val = ("p.match_key = ?", l["match_key"]) if l["match_key"] else \
                               ("lower(p.name) = lower(?)", l["product_name"])
            for r in await _fetchall(
                db, f"""SELECT p.id, p.store_id, p.name, p.pack_size,
                               COALESCE(p.verified_price, p.pack_price) AS price
                        FROM products p WHERE {key_sql}""", (key_val,)):
                offer(r["store_id"], r["id"], r["name"], r["pack_size"], r["price"])
        # the line's own product is always an option at its store
        if l["store_id"] not in cands:
            offer(l["store_id"], l["product_id"], l["product_name"], l["pack_size"], l["price"], l["image_url"])
        l["cands"] = cands
        l["label"] = l["item_key"] or l["product_name"]

    # a line none of the household's stores sells (e.g. from before a change of area) is left out
    lines = [l for l in lines if l["cands"]]
    if not lines:
        return {"item_count": 0, "stores": [], "one_stop": None, "split_basket": None,
                "current": None, "savings": None}

    def pick(l: dict, store_id: int) -> dict:
        c = l["cands"][store_id]
        return {"line_id": l["id"], "item": l["label"], "store_id": store_id,
                "store_name": stores[store_id]["label"], **c}

    # Per-store totals
    per_store = []
    for sid, s in stores.items():
        have = [l for l in lines if sid in l["cands"]]
        per_store.append({
            "store_id": sid, "store_name": s["label"], "items_available": len(have),
            "total": round(sum(l["cands"][sid]["price"] for l in have), 2),
            "missing": [l["label"] for l in lines if sid not in l["cands"]],
        })

    # Split: cheapest store per line
    split_assign = [pick(l, min(l["cands"], key=lambda s: l["cands"][s]["price"])) for l in lines]
    split_total = round(sum(a["price"] for a in split_assign), 2)

    # What you really pay if you choose a store: its prices, plus the cheapest
    # price elsewhere for what it does not sell
    split_price = {a["line_id"]: a["price"] for a in split_assign}
    for ps in per_store:
        rest = sum(split_price[l["id"]] for l in lines if ps["store_id"] not in l["cands"])
        ps["total_if_chosen"] = round(ps["total"] + rest, 2)

    # One stop: the store with the most lines, then the lowest total.
    best = min(per_store, key=lambda s: (-s["items_available"], s["total"]))
    by_line = {a["line_id"]: a for a in split_assign}
    one_assign = [pick(l, best["store_id"]) if best["store_id"] in l["cands"] else by_line[l["id"]]
                  for l in lines]  # an item that store lacks stays at its cheapest store
    one_total = round(sum(a["price"] for a in one_assign), 2)

    cur_assign = [pick(l, l["store_id"]) for l in lines if l["store_id"] in l["cands"]]
    cur_total = round(sum(a["price"] for a in cur_assign), 2)
    current_map = {l["id"]: l["product_id"] for l in lines}

    def same(assign):
        return all(current_map[a["line_id"]] == a["product_id"] for a in assign)

    strategy = "split" if same(split_assign) else "one_stop" if same(one_assign) else "custom"
    # the store the cart is "at": every line is bought there, except lines it does not sell
    current_store = None
    for sid in stores:
        if any(l["store_id"] == sid for l in lines) and all(
                l["store_id"] == sid or sid not in l["cands"] for l in lines):
            current_store = sid
            break
    diff = round(one_total - split_total, 2)

    # ① every line's price at each store  ③ the lines the two options buy differently
    one_by_line = {a["line_id"]: a for a in one_assign}
    compare, changed = [], []
    for l in lines:
        prices = {sid: c["price"] for sid, c in l["cands"].items()}
        cheap = min(prices, key=prices.get)
        dear = max(prices.values())
        compare.append({
            "line_id": l["id"], "item": l["label"], "prices": prices,
            "cheapest_store_id": cheap, "saving_vs_dearest": round(dear - prices[cheap], 2),
            # what each store's version is (name + size), so the cart can show it
            "options": {sid: {"product_name": c["product_name"], "pack_size": c["pack_size"],
                              "price": c["price"], "image_url": c.get("image_url"),
                              "product_id": c["product_id"]}
                        for sid, c in l["cands"].items()},
            "current_store_id": l["store_id"],
        })
        o, s = one_by_line[l["id"]], by_line[l["id"]]
        if o["store_id"] != s["store_id"]:
            changed.append({
                "item": l["label"],
                "from_store": o["store_name"], "from_price": o["price"],
                "to_store": s["store_name"], "to_price": s["price"],
                "saving": round(o["price"] - s["price"], 2),
            })
    extra_stores = len({a["store_id"] for a in split_assign} - {best["store_id"]})

    return {
        "item_count": len(lines),
        "stores": per_store,
        "compare": compare,
        "changed": changed,
        "extra_stores": extra_stores,
        "one_stop": {
            "store_id": best["store_id"], "store_name": best["store_name"], "total": one_total,
            "items_available": best["items_available"], "missing": best["missing"],
            "assignments": one_assign,
        },
        "split_basket": {
            "total": split_total, "store_count": len({a["store_id"] for a in split_assign}),
            "assignments": split_assign,
        },
        "current": {"strategy": strategy, "total": cur_total, "store_id": current_store},
        "savings": {"nzd": max(diff, 0.0), "flat_whites": max(round(diff / 6.0, 1), 0.0),
                    "one_stop_is_cheaper": diff <= 0},
    }


async def relocate_lines(db) -> int:
    """After a change of area: every line goes to the cheapest of the household's new stores."""
    opts = await _basket_options(db)
    moved = 0
    for a in (opts.get("split_basket") or {}).get("assignments") or []:
        await db.execute(
            "UPDATE cart_items SET product_id=?, store_id=? WHERE id=? AND household_id=?",
            (a["product_id"], a["store_id"], a["line_id"], hid()))
        moved += 1
    return moved


@router.post("/optimize")
async def optimize_cart():
    db = await get_db()
    try:
        result = await _basket_options(db)
        await db.commit()  # live lookups may have saved products
        return result
    finally:
        await db.close()


class MoveRequest(BaseModel):
    store_id: int


@router.post("/{item_id}/store")
async def move_line(item_id: int, body: MoveRequest):
    """Buy this one item at another store (its same product there)."""
    db = await get_db()
    try:
        opts = await _basket_options(db)
        row = next((r for r in opts.get("compare") or [] if r["line_id"] == item_id), None)
        if not row:
            raise HTTPException(status_code=404, detail="No such cart line")
        opt = row["options"].get(body.store_id)
        if not opt:
            raise HTTPException(status_code=400, detail="That store does not sell this item")
        await db.execute("UPDATE cart_items SET product_id=?, store_id=? WHERE id=? AND household_id=?",
                         (opt["product_id"], body.store_id, item_id, hid()))
        await db.commit()
        return await _basket_options(db)
    finally:
        await db.close()


class ApplyRequest(BaseModel):
    strategy: str  # "one_stop" | "split" | "store"
    store_id: Optional[int] = None  # for "store": buy everything at this store


@router.post("/apply")
async def apply_strategy(body: ApplyRequest):
    """Move every cart line to the stores of the chosen option."""
    if body.strategy not in ("one_stop", "split", "store"):
        raise HTTPException(status_code=400, detail="strategy must be 'one_stop', 'split' or 'store'")
    db = await get_db()
    try:
        opts = await _basket_options(db)
        if not opts["item_count"]:
            return opts
        if body.strategy == "store":
            if not body.store_id:
                raise HTTPException(status_code=400, detail="store_id is required")
            split_by_line = {a["line_id"]: a for a in opts["split_basket"]["assignments"]}
            chosen = []
            for row in opts["compare"]:
                opt = row["options"].get(body.store_id)
                # an item this store does not sell stays at its cheapest store
                chosen.append({"line_id": row["line_id"], "store_id": body.store_id, "product_id": opt["product_id"]}
                              if opt else split_by_line[row["line_id"]])
        else:
            chosen = opts["one_stop" if body.strategy == "one_stop" else "split_basket"]["assignments"]
        for a in chosen:
            await db.execute(
                "UPDATE cart_items SET product_id = ?, store_id = ? WHERE id = ? AND household_id = ?",
                (a["product_id"], a["store_id"], a["line_id"], hid()),
            )
        await db.commit()
        return await _basket_options(db)
    finally:
        await db.close()
