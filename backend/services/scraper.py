"""
Weekly specials scraper.

Strategy (demo-safe):
1. Try to fetch real specials JSON feeds from each chain.
2. If a chain's endpoint fails (network, auth, 403) → enrich the seeded DB specials
   with Gemini AI filtering instead, so live demos never show empty results.
3. Gemini AI filter: strips pseudo-discounts, tags items by lifestyle/household category.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# ── Chain feed URLs (public endpoints; may require cookie/token in production) ──
CHAIN_FEEDS: list[dict[str, Any]] = [
    {
        "store_key": "paknsave",
        "display_name": "PAK'nSAVE",
        "url": "https://www.paknsave.co.nz/CommonApi/PageContent/GetCategories",
        "params": {"categoryUrlSlug": "specials"},
    },
    {
        "store_key": "woolworths",
        "display_name": "Woolworths",
        "url": "https://www.woolworths.co.nz/api/2/page/catalogue",
        "params": {},
    },
    {
        "store_key": "newworld",
        "display_name": "New World",
        "url": "https://www.newworld.co.nz/CommonApi/PageContent/GetCategories",
        "params": {"categoryUrlSlug": "specials"},
    },
]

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

        client = genai.Client(api_key=api_key)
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
            model="gemini-2.5-flash",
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


async def fetch_chain_specials(chain: dict[str, Any]) -> list[dict]:
    """Attempt to fetch real specials from a chain endpoint."""
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            headers = {
                "User-Agent": "KiwiCartAI/1.0 (demo)",
                "Accept": "application/json",
            }
            resp = await client.get(chain["url"], params=chain.get("params", {}), headers=headers)
            resp.raise_for_status()
            data = resp.json()
            # Try to extract a product list from common response shapes
            products = (
                data.get("products")
                or data.get("items")
                or data.get("specials")
                or (data if isinstance(data, list) else [])
            )
            return products[:40] if isinstance(products, list) else []
    except Exception as e:
        print(f"[scraper] {chain['display_name']} fetch failed: {e}")
        return []


async def run_full_scrape(db) -> dict[str, Any]:
    """
    Main scrape entry point.
    Tries live feeds → falls back to enriching seeded DB products.
    Returns summary: {chains_live, items_upserted, filtered_out}.
    """
    chains_live = 0
    all_raw: list[dict] = []

    for chain in CHAIN_FEEDS:
        items = await fetch_chain_specials(chain)
        if items:
            chains_live += 1
            for item in items:
                item["_chain"] = chain["display_name"]
            all_raw.extend(items)

    # Always enrich seeded specials from DB (guarantees demo data)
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
    async with db.execute("SELECT id, name FROM stores") as cur:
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
