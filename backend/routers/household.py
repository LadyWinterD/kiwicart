import json
from fastapi import APIRouter, HTTPException
from database import get_db
from services.tenant import hid
from models.household import HouseholdUpdate, HouseholdOut

router = APIRouter(prefix="/household", tags=["household"])


async def _fetch_household(db):
    async with db.execute("SELECT * FROM household WHERE id = ?", (hid(),)) as cur:
        row = await cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Household not found")
    r = dict(row)
    r["lifestyle_tags"] = json.loads(r.get("lifestyle_tags") or "[]")
    r["loyalty_enabled"] = bool(r["loyalty_enabled"])
    return r


@router.get("", response_model=HouseholdOut)
async def get_household():
    db = await get_db()
    try:
        return await _fetch_household(db)
    finally:
        await db.close()


@router.put("", response_model=HouseholdOut)
async def update_household(body: HouseholdUpdate):
    db = await get_db()
    try:
        updates = body.model_dump(exclude_none=True)
        if "lifestyle_tags" in updates:
            updates["lifestyle_tags"] = json.dumps(updates["lifestyle_tags"])
        if "loyalty_enabled" in updates:
            updates["loyalty_enabled"] = int(updates["loyalty_enabled"])

        if updates:
            set_clause = ", ".join(f"{k} = :{k}" for k in updates)
            await db.execute(
                f"UPDATE household SET {set_clause} WHERE id = {int(hid())}", updates
            )
            await db.commit()

        return await _fetch_household(db)
    finally:
        await db.close()
