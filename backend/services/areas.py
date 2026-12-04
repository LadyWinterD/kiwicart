"""
Each household's area: every PAK'nSAVE, Woolworths and New World within its distance
(radius_km, default 5) of its suburb. A chain with no store that close still gets its nearest
one, so all three chains always show. Picked from every store in the database (all of New
Zealand is crawled), so changing area or distance needs no web calls.
"""
from __future__ import annotations

import json

from services import tenant
from services.live_prices import chain_of
from services.places import km

DEFAULT_RADIUS_KM = 5.0
RADIUS_CHOICES = (2, 5, 10, 20)
PER_CHAIN_MAX = 5  # at most this many stores of one chain (cards stay readable, pages stay fast)
CHAINS = ("paknsave", "woolworths", "newworld")


async def _rows(db, sql, params=()):
    async with db.execute(sql, params) as cur:
        return [dict(r) for r in await cur.fetchall()]


async def area_stores(db, lat: float, lng: float, radius_km: float = DEFAULT_RADIUS_KM) -> list[dict]:
    """Stores in the area, by chain then distance, each with chain and distance_km."""
    rows = await _rows(
        db,
        """SELECT s.*, EXISTS(SELECT 1 FROM store_prices p WHERE p.store_id = s.id) AS has_prices
           FROM stores s WHERE s.lat IS NOT NULL AND s.ext_id IS NOT NULL""")
    by_chain: dict[str, list[dict]] = {c: [] for c in CHAINS}
    for s in rows:
        chain = chain_of(s["name"])
        if chain in by_chain:
            by_chain[chain].append({**s, "chain": chain, "distance_km": round(km(lat, lng, s["lat"], s["lng"]), 1)})
    out = []
    for chain in CHAINS:
        stores = sorted(by_chain[chain], key=lambda s: s["distance_km"])
        near = [s for s in stores if s["distance_km"] <= radius_km][:PER_CHAIN_MAX]
        out += near or stores[:1]  # none that close: the nearest one
    return out


async def nearest_stores(db, lat: float, lng: float) -> list[dict]:
    """Kept for callers that want one store per chain: the nearest of each."""
    return await area_stores(db, lat, lng, 0)


async def default_stores(db) -> tuple[int, ...]:
    a = tenant.DEFAULT_AREA
    return tuple(s["id"] for s in await area_stores(db, a["lat"], a["lng"], DEFAULT_RADIUS_KM))


def _ids(text: str | None) -> list[int]:
    try:
        return [int(i) for i in json.loads(text)] if text else []
    except (TypeError, ValueError):
        return []


async def area_ids(db, household_id: int) -> list[int]:
    """Every store in the household's area (its suburb + distance), picked or not."""
    async with db.execute("SELECT store_ids FROM household WHERE id=?", (household_id,)) as cur:
        row = await cur.fetchone()
    return _ids(row[0] if row else None) or list(tenant.DEFAULT_STORES)


async def household_stores(db, household_id: int) -> tuple[int, ...] | None:
    """The stores the household shops at: its area's stores minus the ones it switched off
    in My household (at least one always stays). None = the default area, nothing switched off."""
    async with db.execute("SELECT store_ids, skip_store_ids FROM household WHERE id=?", (household_id,)) as cur:
        row = await cur.fetchone()
    if not row:
        return None
    area = _ids(row[0])
    skip = set(_ids(row[1]))
    if not area and not skip:
        return None
    area = area or list(tenant.DEFAULT_STORES)
    picked = tuple(i for i in area if i not in skip)
    return picked or tuple(area)


async def household_home(db, household_id: int) -> dict:
    """{lat, lng, radius_km, suburb} of the household (the default area when unset)."""
    rows = await _rows(db, "SELECT suburb, lat, lng, radius_km FROM household WHERE id=?", (household_id,))
    h = rows[0] if rows else {}
    if h.get("lat") is None:
        h = {**tenant.DEFAULT_AREA, "radius_km": h.get("radius_km")}
    h["radius_km"] = h.get("radius_km") or DEFAULT_RADIUS_KM
    return h


def clean_address(address: str | None) -> str | None:
    """'47 Bay Road, Kilbirnie,Kilbirnie Click and Collect,6022,Kilbirnie Click and Collect'
    -> '47 Bay Road, Kilbirnie, 6022' (Woolworths adds its pick-up point names)."""
    if not address:
        return address
    out: list[str] = []
    for part in address.replace("\t", " ").split(","):
        p = " ".join(part.split())
        low = p.lower()
        if not p or "click" in low or "collect" in low or low.endswith(" ccl") or low == "ccl" or "pick up" in low:
            continue
        if p.isupper() and len(p) > 3:
            p = p.title()  # 'WELLINGTON' -> 'Wellington'
        if p.lower() not in (o.lower() for o in out):
            out.append(p)
    return ", ".join(out) or address


async def my_stores(db) -> list[dict]:
    """The current household's stores (mine()), by chain then distance from its suburb,
    each with chain, distance_km and address. Every page lists stores in this order."""
    home = await household_home(db, tenant.hid())
    rows = await _rows(db, "SELECT * FROM stores WHERE mine(id)")
    for s in rows:
        s["chain"] = chain_of(s["name"]) or ""
        s["distance_km"] = round(km(home["lat"], home["lng"], s["lat"], s["lng"]), 1) if s["lat"] is not None else None
        s["address"] = clean_address(s["address"])
    order = {c: i for i, c in enumerate(CHAINS)}
    return sorted(rows, key=lambda s: (order.get(s["chain"], 9), s["distance_km"] if s["distance_km"] is not None else 1e9))


async def refresh_household(db, household_id: int) -> tuple[int, ...] | None:
    """Recompute a household's stores from its suburb and distance (after either changes)."""
    rows = await _rows(db, "SELECT lat, lng, radius_km, store_ids FROM household WHERE id=?", (household_id,))
    if not rows or rows[0]["lat"] is None:
        return None
    h = rows[0]
    ids = [s["id"] for s in await area_stores(db, h["lat"], h["lng"], h["radius_km"] or DEFAULT_RADIUS_KM)]
    await db.execute("UPDATE household SET store_ids=? WHERE id=?", (json.dumps(ids), household_id))
    return tuple(ids)


async def fix_woolworths_places(db) -> int:
    """Woolworths' store list has no map position, so each store was placed at the place name in
    its title ('Mt Wellington' landed in Wellington, but it is in Auckland). Woolworths does say
    which region a store is in (stored in stores.city): a store far from the other stores of its
    region is placed again at a place of that name near the region, or left unplaced (still
    crawled, never picked as someone's store). Returns how many were moved."""
    from statistics import median
    from services.places import suggest

    rows = await _rows(db, "SELECT id, store_name, suburb, city, lat, lng FROM stores WHERE name='Woolworths'")
    by_region: dict[str, list[dict]] = {}
    for s in rows:
        if s["city"] and s["lat"] is not None:
            by_region.setdefault(s["city"], []).append(s)
    moved = 0
    # Regions can be 300 km across (Otago/Southland), so only a store clearly in another part of
    # the country is moved, and only to a place with the same name near its region. Never unplaced.
    for region, stores in by_region.items():
        if len(stores) < 3:
            continue
        mid = (median(s["lat"] for s in stores), median(s["lng"] for s in stores))
        for s in stores:
            if km(s["lat"], s["lng"], *mid) <= 300:
                continue
            want = (s["suburb"] or "").strip().lower().replace("mt ", "mount ")
            near = [p for p in suggest(s["suburb"] or s["store_name"], 10)
                    if p["name"].lower() in (want, want.replace("mount ", "mt "))
                    and km(p["lat"], p["lng"], *mid) <= 150]
            if not near:
                continue
            await db.execute("UPDATE stores SET lat=?, lng=? WHERE id=?", (near[0]["lat"], near[0]["lng"], s["id"]))
            print(f"[stores] {s['store_name']}: moved to {near[0]['name']}, {near[0]['area']} ({region})")
            moved += 1
    if moved:
        await db.commit()
    return moved


async def area_store_list(db, household_id: int) -> list[dict]:
    """The household's area stores for My household: chain, branch, address, distance, picked."""
    home = await household_home(db, household_id)
    ids = await area_ids(db, household_id)
    picked = set(await household_stores(db, household_id) or ids)
    if not ids:
        return []
    rows = await _rows(db, f"SELECT * FROM stores WHERE id IN ({','.join('?' * len(ids))})", ids)
    order = {c: i for i, c in enumerate(CHAINS)}
    for s in rows:
        s["chain"] = chain_of(s["name"]) or ""
        s["distance_km"] = round(km(home["lat"], home["lng"], s["lat"], s["lng"]), 1) if s["lat"] is not None else None
        s["address"] = clean_address(s["address"])
        s["picked"] = s["id"] in picked
    return sorted(rows, key=lambda s: (order.get(s["chain"], 9), s["distance_km"] if s["distance_km"] is not None else 1e9))


async def used_store_ids(db) -> set[int]:
    """Stores someone shops at (every household's, plus the default area's): crawled first."""
    used = set(tenant.DEFAULT_STORES)
    for r in await _rows(db, "SELECT store_ids FROM household WHERE store_ids IS NOT NULL"):
        try:
            used.update(int(i) for i in json.loads(r["store_ids"]))
        except (TypeError, ValueError):
            pass
    return used
