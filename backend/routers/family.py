"""
Households and the family code.

Anyone can use the site: the first visit starts a new household (its own shopping list,
favourites and past trips). Every household has a 6-letter family code; another phone that
enters the code joins that household and shares its list, area and stores.
No passwords: the code is sent with every request (X-Family-Code, see main.py).
"""
from __future__ import annotations

import secrets
import time
from urllib.parse import unquote

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from database import get_db
from services import tenant
from services.tenant import OWNER, hid

router = APIRouter(prefix="/family", tags=["family"])

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I


async def _unused_code(db) -> str:
    while True:
        code = "".join(secrets.choice(_ALPHABET) for _ in range(6))
        async with db.execute("SELECT 1 FROM household WHERE code=?", (code,)) as cur:
            if not await cur.fetchone():
                return code


async def household_code(db, household_id: int) -> str:
    """This household's code (made on first use)."""
    async with db.execute("SELECT code FROM household WHERE id=?", (household_id,)) as cur:
        row = await cur.fetchone()
    if row and row[0]:
        return row[0]
    code = await _unused_code(db)
    await db.execute("UPDATE household SET code=? WHERE id=?", (code, household_id))
    await db.commit()
    return code


async def household_for_code(db, code: str) -> int | None:
    code = (code or "").strip().upper()
    if len(code) != 6:
        return None
    await household_code(db, OWNER)  # the owner's household always has a code
    async with db.execute("SELECT id FROM household WHERE code=?", (code,)) as cur:
        row = await cur.fetchone()
    return row[0] if row else None


def member_name(x_member: str | None) -> str | None:
    """The X-Member header (URL-encoded name) -> a clean name, or None."""
    name = unquote(x_member or "").strip()[:30]
    return name or None


# --- limits on the two open endpoints (wrong codes, new households) -----------------
_HITS: dict[str, list[float]] = {}


def _visitor(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


def _over(kind: str, who: str, per_visitor: int, overall: int, window: float) -> bool:
    """True when this visitor, or everyone together (the address can be faked), hit the limit."""
    now = time.time()
    for k in (f"{kind}:{who}", f"{kind}:*"):
        _HITS[k] = [t for t in _HITS.get(k, []) if now - t < window]
    return len(_HITS[f"{kind}:{who}"]) >= per_visitor or len(_HITS[f"{kind}:*"]) >= overall


def _count(kind: str, who: str) -> None:
    now = time.time()
    _HITS.setdefault(f"{kind}:{who}", []).append(now)
    _HITS.setdefault(f"{kind}:*", []).append(now)


# --- endpoints ------------------------------------------------------------------------
async def _members(db, household_id: int) -> list[dict]:
    async with db.execute(
        "SELECT id, name, joined_at FROM household_members WHERE household_id=? ORDER BY id",
        (household_id,),
    ) as cur:
        return [dict(r) for r in await cur.fetchall()]


@router.post("/start")
async def start(request: Request):
    """First visit on a phone: a new household of its own (open: needs no code)."""
    who = _visitor(request)
    if _over("start", who, 20, 300, 3600):
        raise HTTPException(status_code=429, detail="Too many new households. Try again later.")
    _count("start", who)
    db = await get_db()
    try:
        code = await _unused_code(db)
        # starts in the default area (its stores: tenant.DEFAULT_STORES); change it any time
        a = tenant.DEFAULT_AREA
        cur = await db.execute(
            """INSERT INTO household (suburb, city, lat, lng, loyalty_enabled, lifestyle_tags,
                                      meals_per_week, servings, code)
               VALUES (?, ?, ?, ?, 1, '[]', 4, 2, ?)""",
            (a["suburb"], a["city"], a["lat"], a["lng"], code),
        )
        await db.commit()
        return {"household_id": cur.lastrowid, "code": code}
    finally:
        await db.close()


@router.get("")
async def family():
    db = await get_db()
    try:
        h = hid()
        return {"code": await household_code(db, h), "members": await _members(db, h), "is_owner": h == OWNER}
    finally:
        await db.close()


class JoinRequest(BaseModel):
    code: str
    name: str = ""


@router.post("/join")
async def join(body: JoinRequest, request: Request):
    """Join another household with its family code (open: the code is the check)."""
    name = body.name.strip()[:30]
    who = _visitor(request)
    if _over("fail", who, 8, 30, 15 * 60):
        raise HTTPException(status_code=429, detail="Too many wrong codes. Try again in 15 minutes.")
    db = await get_db()
    try:
        household_id = await household_for_code(db, body.code)
        if household_id is None:
            _count("fail", who)
            raise HTTPException(status_code=403, detail="That code is not right")
        member_id = None
        if name:
            async with db.execute(
                "SELECT id FROM household_members WHERE household_id=? AND lower(name)=lower(?)",
                (household_id, name),
            ) as cur:
                row = await cur.fetchone()
            if row:
                member_id = row[0]
            else:
                cur = await db.execute(
                    "INSERT INTO household_members (name, household_id) VALUES (?,?)", (name, household_id))
                member_id = cur.lastrowid
                await db.commit()
        return {"id": member_id, "name": name, "code": await household_code(db, household_id),
                "household_id": household_id}
    finally:
        await db.close()


class NameRequest(BaseModel):
    name: str


@router.post("/me")
async def set_my_name(body: NameRequest):
    """Name this phone in its own household (shown as 'added by ...')."""
    name = body.name.strip()[:30]
    if not name:
        raise HTTPException(status_code=400, detail="Enter your name")
    db = await get_db()
    try:
        h = hid()
        async with db.execute(
            "SELECT id FROM household_members WHERE household_id=? AND lower(name)=lower(?)", (h, name)) as cur:
            row = await cur.fetchone()
        if row:
            mid = row[0]
        else:
            cur = await db.execute("INSERT INTO household_members (name, household_id) VALUES (?,?)", (name, h))
            mid = cur.lastrowid
            await db.commit()
        return {"id": mid, "name": name, "code": await household_code(db, h)}
    finally:
        await db.close()


@router.delete("/members/{member_id}")
async def remove_member(member_id: int):
    db = await get_db()
    try:
        await db.execute("DELETE FROM household_members WHERE id=? AND household_id=?", (member_id, hid()))
        await db.commit()
        return {"status": "removed"}
    finally:
        await db.close()


@router.post("/new-code")
async def new_code():
    """Make a new code (phones with the old one must join again)."""
    db = await get_db()
    try:
        code = await _unused_code(db)
        await db.execute("UPDATE household SET code=? WHERE id=?", (code, hid()))
        await db.commit()
        return {"code": code}
    finally:
        await db.close()
