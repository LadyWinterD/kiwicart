"""Shared favorites <-> specials matching."""
from __future__ import annotations

import json


async def match_favorites(db) -> list[dict]:
    """Return one match per favorite (with email_alert=1) whose name appears in a current special."""
    async with db.execute("SELECT * FROM favorites WHERE email_alert = 1 AND household_id = 1") as cur:
        favs = await cur.fetchall()
    matches: list[dict] = []
    for fav in favs:
        async with db.execute(
            """SELECT p.name, p.pack_price, p.discount_pct, p.pack_size, s.name AS store_name
               FROM products p JOIN stores s ON p.store_id = s.id
               WHERE p.is_special = 1 AND lower(p.name) LIKE lower(?)
               ORDER BY p.discount_pct DESC LIMIT 1""",
            (f"%{fav['name']}%",),
        ) as cur:
            sp = await cur.fetchone()
        if sp:
            matches.append({
                "favorite_id": fav["id"],
                "favorite_name": fav["name"],
                "type": fav["type"],
                "deal": {
                    "name": sp["name"],
                    "store_name": sp["store_name"],
                    "pack_price": sp["pack_price"],
                    "discount_pct": sp["discount_pct"],
                    "pack_size": sp["pack_size"],
                },
            })
    return matches
