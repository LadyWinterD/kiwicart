import json
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Literal, Optional
from database import get_db
from services.tenant import hid
from services.email_alert import send_deal_alert

router = APIRouter(prefix="/favorites", tags=["favorites"])


class FavoriteAddRequest(BaseModel):
    type: Literal["recipe", "item"]
    ref_id: Optional[int] = None   # recipe_id or product_id
    name: str
    email_alert: bool = True


async def _fetchall(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchall()


async def _fetchone(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return await cur.fetchone()


@router.get("")
async def get_favorites():
    db = await get_db()
    try:
        rows = await _fetchall(db, "SELECT * FROM favorites WHERE household_id=? ORDER BY created_at DESC", (hid(),))
        return [dict(r) for r in rows]
    finally:
        await db.close()


@router.post("")
async def add_favorite(body: FavoriteAddRequest):
    db = await get_db()
    try:
        # Idempotent: skip if same name+type already favorited
        existing = await _fetchone(
            db, "SELECT id FROM favorites WHERE name=? AND type=? AND household_id=?", (body.name, body.type, hid())
        )
        if existing:
            return {"status": "already_exists", "id": existing[0]}

        cur = await db.execute(
            "INSERT INTO favorites (type, ref_id, name, email_alert, household_id) VALUES (?,?,?,?,?)",
            (body.type, body.ref_id, body.name, int(body.email_alert), hid()),
        )
        await db.commit()
        return {"status": "added", "id": cur.lastrowid}
    finally:
        await db.close()


@router.delete("/{fav_id}")
async def delete_favorite(fav_id: int):
    db = await get_db()
    try:
        row = await _fetchone(db, "SELECT id FROM favorites WHERE id=? AND household_id=?", (fav_id, hid()))
        if not row:
            raise HTTPException(status_code=404, detail="Favorite not found")
        await db.execute("DELETE FROM favorites WHERE id=?", (fav_id,))
        await db.commit()
        return {"status": "removed"}
    finally:
        await db.close()


@router.get("/matches")
async def get_favorite_matches():
    """
    Cross-reference favorites against today's specials.
    Returns matches with deal details attached.
    """
    db = await get_db()
    try:
        favs = await _fetchall(
            db, "SELECT * FROM favorites WHERE email_alert=1 AND household_id=?", (hid(),)
        )
        matches = []
        for fav in favs:
            fav_name = fav["name"]
            # Check if the favorite name appears in today's specials
            specials = await _fetchall(
                db,
                """SELECT p.*, s.name AS store_name
                   FROM products p
                   JOIN stores s ON p.store_id = s.id
                   WHERE p.is_special=1 AND lower(p.name) LIKE lower(?)
                   ORDER BY p.discount_pct DESC LIMIT 1""",
                (f"%{fav_name}%",),
            )
            if specials:
                sp = dict(specials[0])
                sp["lifestyle_tags"] = json.loads(sp.get("lifestyle_tags") or "[]")
                matches.append({
                    "favorite_id": fav["id"],
                    "favorite_name": fav_name,
                    "type": fav["type"],
                    "deal": {
                        "name": sp["name"],
                        "store_name": sp["store_name"],
                        "pack_price": sp["pack_price"],
                        "discount_pct": sp["discount_pct"],
                        "pack_size": sp.get("pack_size"),
                    },
                })
        return {"matches": matches, "count": len(matches)}
    finally:
        await db.close()


@router.post("/alert/simulate")
async def simulate_alert(body: dict = {}):
    """
    Demo button: simulates tomorrow's deal alert using seeded specials.
    Sends email if RESEND_API_KEY is set, otherwise returns in-app toast payload.
    """
    to_email = body.get("email", "demo@kiwicart.app")

    db = await get_db()
    try:
        # Grab top 5 specials as simulated matches
        rows = await _fetchall(
            db,
            """SELECT p.name, p.pack_price, p.discount_pct, s.name AS store_name
               FROM products p
               JOIN stores s ON p.store_id = s.id
               WHERE p.is_special=1
               ORDER BY p.discount_pct DESC LIMIT 5""",
        )
        matches = [
            {
                "name": r["name"],
                "pack_price": float(r["pack_price"]),
                "discount_pct": r["discount_pct"],
                "store_name": r["store_name"],
            }
            for r in rows
        ]

        hh = await _fetchone(db, "SELECT suburb FROM household WHERE id=?", (hid(),))
        suburb = hh[0] if hh else ""
    finally:
        await db.close()

    result = await send_deal_alert(to_email, matches, suburb)
    return {
        "simulated": True,
        "matches_count": len(matches),
        "matches": matches,
        **result,
    }
