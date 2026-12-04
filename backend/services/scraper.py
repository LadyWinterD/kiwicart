"""
Weekly specials scraper.

Strategy:
1. Fetch real specials from each store through services/live_prices.py
   (Woolworths, PAK'nSAVE and New World website APIs).
2. Once a store answers, its sample (seed) products are deleted, so only real
   prices remain. A store that fails keeps the data it already had.
3. Only if every store fails do we refresh the seeded sample specials (offline demo).
4. Optional Gemini pass tags items by lifestyle and estimates shelf life.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from services.live_prices import cost_for, fetch_specials, guess_shelf_life, match_key, search_many

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

_FILTER_SCHEMA = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["product_name", "is_genuine_deal", "lifestyle_tags"],
                "properties": {
                    "product_name":    {"type": "string"},
                    "is_genuine_deal": {"type": "boolean"},
                    "pseudo_reason":   {"type": "string"},
                    "lifestyle_tags":  {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["kids", "pets", "fitness", "plant-based", "zero-cook", "general"],
                        },
                    },
                    "shelf_life_days": {"type": "integer"},
                    "is_freezable":    {"type": "boolean"},
                },
            },
        }
    },
}


async def _gemini_filter(raw_items: list[dict]) -> list[dict]:
    """Call Gemini to strip pseudo-discounts and add lifestyle tags."""
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key or api_key == "your_key_here":
        # No key — return items as-is (all genuine, general tag)
        return [
            {**item, "is_genuine_deal": True, "lifestyle_tags": ["general"],
             "pseudo_reason": "", "shelf_life_days": item.get("shelf_life_days", 7),
             "is_freezable": item.get("is_freezable", False)}
            for item in raw_items
        ]

    try:
        from google import genai
        from google.genai import types as genai_types
        from services.gemini import GEMINI_MODEL

        client = genai.Client(api_key=api_key, http_options=genai_types.HttpOptions(timeout=60_000))
        compact = json.dumps(
            [{"name": i.get("name", i.get("product_name", "")),
              "discount": i.get("discount_pct", 0)}
             for i in raw_items[:40]],  # cap at 40 to keep tokens low
            indent=None,
        )
        prompt = (
            f"Given these NZ supermarket specials: {compact}\n"
            "For each item: decide if it is a genuine deal (not a 'was/now' trick or minor rounding), "
            "assign lifestyle_tags (kids/pets/fitness/plant-based/zero-cook/general), "
            "estimate shelf_life_days, and is_freezable. "
            "Return JSON only."
        )
        resp = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=[prompt],
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_FILTER_SCHEMA,
                temperature=0.1,
            ),
        )
        filtered = json.loads(resp.text).get("items", [])
        # Merge back
        result = []
        for orig, filt in zip(raw_items, filtered):
            result.append({**orig, **filt})
        # Items beyond the 40-item cap were not sent to Gemini; keep them unfiltered
        result.extend(raw_items[len(result):])
        return result
    except Exception as e:
        print(f"[scraper] Gemini filter error: {e} — using raw items")
        return raw_items


async def _stores(db) -> list[dict]:
    async with db.execute("SELECT id, name, suburb, ext_id FROM stores WHERE mine(id) ORDER BY id") as cur:
        return [dict(r) for r in await cur.fetchall()]


async def upsert_live_product(db, store_id: int, item: dict, match_key: str | None = None,
                              tags: list | None = None, shelf: int | None = None,
                              freezable: bool | None = None) -> int:
    """Insert/update one live product row (keyed by store_id + ext_id). Returns its id."""
    if shelf is None or freezable is None:
        g_shelf, g_freeze = guess_shelf_life(item.get("category") or "", item.get("name") or "")
        shelf = g_shelf if shelf is None else shelf
        freezable = g_freeze if freezable is None else freezable
    today = date.today().isoformat()
    async with db.execute(
        "SELECT id, match_key FROM products WHERE store_id=? AND ext_id=?",
        (store_id, item["ext_id"]),
    ) as cur:
        row = await cur.fetchone()
    vals = (
        item["name"], item.get("brand"), item.get("category"), item.get("aisle"),
        item["unit_price"], item["pack_price"], item.get("pack_size"),
        int(bool(item.get("is_special"))), item.get("discount_pct"), item.get("special_ends"),
        shelf, int(bool(freezable)), json.dumps(tags or []), today,
        item.get("was_price"), item.get("promo_note"), item.get("image_url"), item.get("unit_label"),
    )
    cols = ("name, brand, category, aisle, unit_price, pack_price, pack_size, is_special, "
            "discount_pct, special_ends, shelf_life_days, is_freezable, lifestyle_tags, scraped_at, "
            "was_price, promo_note, image_url, unit_label")
    if row:
        sets = ", ".join(f"{c.strip()} = ?" for c in cols.split(","))
        await db.execute(
            f"UPDATE products SET {sets}, match_key = COALESCE(?, match_key), "
            "verified_price = NULL, verified_at = NULL WHERE id = ?",
            (*vals, match_key, row["id"]),
        )
        return row["id"]
    cur = await db.execute(
        f"INSERT INTO products (store_id, {cols}, source, ext_id, match_key) "
        f"VALUES (?, {', '.join('?' * len(vals))}, 'live', ?, ?)",
        (store_id, *vals, item["ext_id"], match_key),
    )
    return cur.lastrowid


async def _drop_seed_products(db, store_id: int) -> int:
    """Remove the sample (fake) products of a store once real data has arrived."""
    async with db.execute(
        "SELECT id FROM products WHERE store_id=? AND COALESCE(source,'seed')='seed'", (store_id,)
    ) as cur:
        ids = [r[0] for r in await cur.fetchall()]
    if not ids:
        return 0
    marks = ",".join("?" * len(ids))
    await db.execute(f"DELETE FROM cart_items WHERE product_id IN ({marks})", ids)
    await db.execute(f"DELETE FROM price_corrections WHERE product_id IN ({marks})", ids)
    await db.execute(f"DELETE FROM products WHERE id IN ({marks})", ids)
    return len(ids)


async def run_live_scrape(db, limit_per_store: int | None = None,
                          with_ingredients: bool = True) -> dict[str, Any] | None:
    """
    Pull real specials from every store. Returns None when no store answered,
    so the caller can fall back to the sample data.
    """
    limit = limit_per_store or int(os.environ.get("LIVE_SPECIALS_PER_STORE", "120"))
    stores = await _stores(db)
    results = await fetch_specials(stores, limit)
    live_ok = {sid: items for sid, items in results.items() if items}
    if not live_ok:
        return None

    # Optional Gemini pass for lifestyle tags / shelf life (skipped without a real key)
    flat = [dict(i, _store=sid) for sid, items in live_ok.items() for i in items]
    enriched = await _gemini_filter(flat) if _has_gemini_key() else flat
    filtered_out = 0
    inserted = 0
    removed_seed = 0
    seen: dict[int, list[str]] = {}
    for item in enriched:
        # These are the chains' own promo prices, so they are kept even if Gemini
        # calls one "not genuine"; we only count it.
        if item.get("is_genuine_deal") is False:
            filtered_out += 1
        tags = [t for t in (item.get("lifestyle_tags") or []) if t != "general"]
        await upsert_live_product(
            db, item["_store"], item, tags=tags,
            shelf=item.get("shelf_life_days") if _has_gemini_key() else None,
            freezable=item.get("is_freezable") if _has_gemini_key() else None,
        )
        inserted += 1

        seen.setdefault(item["_store"], []).append(item["ext_id"])

    today = date.today().isoformat()
    for sid in live_ok:
        # Specials-feed rows of this store missing from today's feed are no longer on special.
        # (Rows found by ingredient search carry a match_key and are refreshed on lookup.)
        ext_ids = seen.get(sid, [])
        marks = ",".join("?" * len(ext_ids)) or "''"
        await db.execute(
            f"""UPDATE products SET is_special = 0, discount_pct = NULL, was_price = NULL, promo_note = NULL
                WHERE store_id = ? AND source = 'live' AND is_special = 1 AND match_key IS NULL
                  AND ext_id NOT IN ({marks})""",
            (sid, *ext_ids),
        )
        removed_seed += await _drop_seed_products(db, sid)
    await db.commit()

    # Real prices for every recipe ingredient (recipe costs, recipe -> cart)
    ingredients_priced = 0
    if with_ingredients:
        try:
            priced = await price_ingredients(db, await recipe_needs(db), force=True)
            ingredients_priced = sum(1 for rows in priced.values() if rows)
        except Exception as e:
            print(f"[scraper] ingredient pricing failed: {e}")

    fav = await check_favorites_and_alert(db)
    return {
        "chains_live": len(live_ok),
        "chains_failed": [s["name"] for s in stores if s["id"] not in live_ok],
        "items_upserted": inserted,
        "items_inserted": inserted,
        "items_updated": 0,
        "filtered_out": filtered_out,
        "sample_products_removed": removed_seed,
        "ingredients_priced": ingredients_priced,
        "favorite_matches": fav["matches"],
        "alerts_sent": fav["alerts_sent"],
        "today": today,
    }


async def recipe_needs(db, recipe_id: int | None = None) -> dict[str, str]:
    """{ingredient_name: quantity} for non-staple ingredients (one recipe or all)."""
    sql = "SELECT ingredient_name, quantity FROM recipe_ingredients WHERE is_staple = 0"
    params: tuple = ()
    if recipe_id is not None:
        sql += " AND recipe_id = ?"
        params = (recipe_id,)
    async with db.execute(sql + " ORDER BY id", params) as cur:
        rows = await cur.fetchall()
    needs: dict[str, str] = {}
    for name, qty in rows:
        needs.setdefault(name, qty or "")
    return needs


async def price_ingredients(db, needs: dict[str, str], force: bool = False) -> dict[str, list[dict]]:
    """
    Real price of each ingredient at every store.
    Returns {ingredient_name: [{product_id, store_id, cost, ...}]} cheapest first.
    Uses today's saved lookups unless force=True; otherwise searches the stores live.
    """
    stores = await _stores(db)
    today = date.today().isoformat()
    todo: list[str] = []
    for name in needs:
        if force:
            todo.append(name)
            continue
        async with db.execute(
            "SELECT COUNT(DISTINCT store_id) FROM products WHERE match_key = ? AND scraped_at >= ?",
            (match_key(name), today),
        ) as cur:
            if (await cur.fetchone())[0] < len(stores):
                todo.append(name)

    if todo:
        live = await search_many(stores, todo, {n: needs[n] for n in todo})
        for name in todo:
            key = match_key(name)
            for sid, hit in (live.get(name) or {}).items():
                # forget the old pick (it may have been a bad match), then save today's
                await db.execute(
                    "UPDATE products SET match_key = NULL WHERE store_id = ? AND match_key = ?",
                    (sid, key),
                )
                if hit:
                    await upsert_live_product(db, sid, hit, match_key=key)
        await db.commit()

    out: dict[str, list[dict]] = {}
    for name, qty in needs.items():
        async with db.execute(
            """SELECT id, store_id, name, pack_price, unit_price, pack_size, unit_label, ext_id
               FROM products WHERE match_key = ?""",
            (match_key(name),),
        ) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
        for r in rows:
            r["product_id"] = r["id"]
            r["cost"] = cost_for(r, qty)
        out[name] = sorted(rows, key=lambda r: r["cost"])
    return out


def _has_gemini_key() -> bool:
    k = os.environ.get("GEMINI_API_KEY", "")
    return bool(k) and not k.startswith("your")


async def run_full_scrape(db) -> dict[str, Any]:
    """
    Main scrape entry point.
    Real specials from the chains' APIs first; only if every store fails do we
    fall back to refreshing the seeded sample specials.
    """
    live = await run_live_scrape(db)
    if live is not None:
        return live

    chains_live = 0
    all_raw: list[dict] = []

    # Fallback: enrich seeded specials from DB (keeps the demo working offline)
    async with db.execute(
        """SELECT p.id, p.name, p.pack_price, p.unit_price, p.pack_size,
                  p.discount_pct, p.shelf_life_days, p.is_freezable, p.lifestyle_tags,
                  p.is_special, s.name AS store_name
           FROM products p
           JOIN stores s ON p.store_id = s.id
           WHERE p.is_special = 1
           ORDER BY p.discount_pct DESC"""
    ) as cur:
        db_rows = await cur.fetchall()

    db_specials = [
        {
            "product_name": r["name"],
            "name": r["name"],
            "pack_price": r["pack_price"],
            "unit_price": r["unit_price"],
            "pack_size": r["pack_size"],
            "discount_pct": r["discount_pct"],
            "shelf_life_days": r["shelf_life_days"],
            "is_freezable": bool(r["is_freezable"]),
            "lifestyle_tags": json.loads(r["lifestyle_tags"] or "[]"),
            "is_special": True,
            "_db_id": r["id"],
            "_chain": r["store_name"],
        }
        for r in db_rows
    ]
    all_raw.extend(db_specials)

    if not all_raw:
        return {"chains_live": chains_live, "items_upserted": 0, "filtered_out": 0}

    # Gemini filter pass
    filtered = await _gemini_filter(all_raw)
    genuine = [i for i in filtered if i.get("is_genuine_deal", True)]
    filtered_out = len(filtered) - len(genuine)

    today = date.today().isoformat()
    store_ids = await _store_id_map(db)
    inserted = 0
    updated = 0

    for item in genuine:
        tags = item.get("lifestyle_tags") or []
        shelf = item.get("shelf_life_days")
        freezable = item.get("is_freezable")
        db_id = item.get("_db_id")

        if db_id:
            # Existing seeded special: refresh metadata
            updates: list = [today]
            set_parts = ["scraped_at = ?"]
            if tags:
                set_parts.append("lifestyle_tags = ?")
                updates.append(json.dumps(tags))
            if shelf:
                set_parts.append("shelf_life_days = ?")
                updates.append(shelf)
            if freezable is not None:
                set_parts.append("is_freezable = ?")
                updates.append(int(freezable))
            updates.append(db_id)
            await db.execute(
                f"UPDATE products SET {', '.join(set_parts)} WHERE id = ?", updates
            )
            updated += 1
            continue

        # Live item: upsert into products by (store_id, name)
        norm = _normalize_live_item(item)
        store_id = store_ids.get(_norm_key(item.get("_chain", "")))
        if not norm or store_id is None:
            continue
        async with db.execute(
            "SELECT id FROM products WHERE store_id = ? AND lower(name) = lower(?)",
            (store_id, norm["name"]),
        ) as cur:
            existing = await cur.fetchone()
        if existing:
            await db.execute(
                """UPDATE products SET pack_price = ?, unit_price = ?,
                          pack_size = COALESCE(?, pack_size),
                          is_special = 1, discount_pct = ?, lifestyle_tags = ?,
                          shelf_life_days = COALESCE(?, shelf_life_days),
                          is_freezable = COALESCE(?, is_freezable), scraped_at = ?
                   WHERE id = ?""",
                (
                    norm["pack_price"], norm["unit_price"], norm["pack_size"],
                    norm["discount_pct"], json.dumps(tags or ["general"]),
                    shelf, None if freezable is None else int(freezable),
                    today, existing["id"],
                ),
            )
            updated += 1
        else:
            await db.execute(
                """INSERT INTO products
                   (store_id, name, category, aisle, pack_size, pack_price, unit_price,
                    is_special, discount_pct, shelf_life_days, is_freezable, lifestyle_tags, scraped_at)
                   VALUES (?,?,?,?,?,?,?,1,?,?,?,?,?)""",
                (
                    store_id, norm["name"], norm["category"], norm["category"],
                    norm["pack_size"], norm["pack_price"], norm["unit_price"],
                    norm["discount_pct"], shelf or 7, int(bool(freezable)),
                    json.dumps(tags or ["general"]), today,
                ),
            )
            inserted += 1

    await db.commit()

    # Cross-reference favorites and send alerts for new matches
    fav = await check_favorites_and_alert(db)

    return {
        "chains_live": chains_live,
        "items_upserted": inserted + updated,
        "items_inserted": inserted,
        "items_updated": updated,
        "filtered_out": filtered_out,
        "favorite_matches": fav["matches"],
        "alerts_sent": fav["alerts_sent"],
        "today": today,
    }


def _norm_key(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())


async def _store_id_map(db) -> dict[str, int]:
    async with db.execute("SELECT id, name FROM stores WHERE mine(id)") as cur:
        rows = await cur.fetchall()
    return {_norm_key(r["name"]): r["id"] for r in rows}


def _to_float(v: Any) -> float | None:
    try:
        if v is None:
            return None
        if isinstance(v, str):
            v = v.replace("$", "").strip()
        f = float(v)
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def _normalize_live_item(item: dict) -> dict | None:
    """Map a raw chain-feed item onto our products columns. None if unusable."""
    name = str(item.get("name") or item.get("product_name") or "").strip()
    price = _to_float(item.get("pack_price") or item.get("price") or item.get("salePrice"))
    if not name or price is None:
        return None
    was = _to_float(item.get("was_price") or item.get("originalPrice") or item.get("wasPrice"))
    discount = _to_float(item.get("discount_pct"))
    if discount is None and was and was > price:
        discount = round((was - price) / was * 100, 1)
    return {
        "name": name,
        "pack_price": round(price, 2),
        "unit_price": _to_float(item.get("unit_price")) or round(price, 2),
        "pack_size": item.get("pack_size") or item.get("size"),
        "category": item.get("category") or "Specials",
        "discount_pct": discount or 0,
    }


async def check_favorites_and_alert(db) -> dict[str, Any]:
    """
    Match favorites against current specials, persist match status in
    favorite_matches, and email once per day per newly matched favorite.
    Recipient comes from ALERT_EMAIL; without it matches are recorded but no mail is sent.
    """
    from services.favorites_matcher import match_favorites
    from services.email_alert import send_deal_alert

    matches = await match_favorites(db)
    today = date.today().isoformat()
    new_matches: list[dict] = []
    for m in matches:
        async with db.execute(
            "SELECT matched_on FROM favorite_matches WHERE favorite_id = ?",
            (m["favorite_id"],),
        ) as cur:
            prev = await cur.fetchone()
        if prev is None or prev["matched_on"] != today:
            new_matches.append(m)
        await db.execute(
            """INSERT INTO favorite_matches (favorite_id, deal_json, matched_on, alerted)
               VALUES (?,?,?,0)
               ON CONFLICT(favorite_id) DO UPDATE SET
                 deal_json = excluded.deal_json,
                 alerted = CASE WHEN favorite_matches.matched_on = excluded.matched_on
                                THEN favorite_matches.alerted ELSE 0 END,
                 matched_on = excluded.matched_on""",
            (m["favorite_id"], json.dumps(m["deal"]), today),
        )
    # Drop stale rows for favorites that no longer match
    ids = [m["favorite_id"] for m in matches]
    if ids:
        marks = ",".join("?" * len(ids))
        await db.execute(f"DELETE FROM favorite_matches WHERE favorite_id NOT IN ({marks})", ids)
    else:
        await db.execute("DELETE FROM favorite_matches")
    await db.commit()

    alerts_sent = 0
    to_email = os.environ.get("ALERT_EMAIL", "").strip()
    if new_matches and to_email:
        async with db.execute("SELECT suburb FROM household WHERE id = 1") as cur:
            hh = await cur.fetchone()
        payload = [
            {
                "name": m["deal"]["name"],
                "pack_price": float(m["deal"]["pack_price"]),
                "discount_pct": m["deal"]["discount_pct"],
                "store_name": m["deal"]["store_name"],
            }
            for m in new_matches
        ]
        try:
            result = await send_deal_alert(to_email, payload, hh["suburb"] if hh else "")
            if result.get("sent"):
                alerts_sent = len(new_matches)
                marks = ",".join("?" * len(new_matches))
                await db.execute(
                    f"UPDATE favorite_matches SET alerted = 1 WHERE favorite_id IN ({marks})",
                    [m["favorite_id"] for m in new_matches],
                )
                await db.commit()
        except Exception as e:
            print(f"[scraper] alert send failed: {e}")
    elif new_matches:
        print("[scraper] ALERT_EMAIL not set - favorite matches recorded, no email sent")

    return {"matches": len(matches), "alerts_sent": alerts_sent}
