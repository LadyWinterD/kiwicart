"""
Find the nearest PAK'nSAVE, Woolworths and New World to a suburb.

- PAK'nSAVE / New World store lists carry lat/lng.
- Woolworths' list has no coordinates, so each store is placed at the suburb
  named in its title or address (services/places.py).
Store lists are cached for a day.
"""
from __future__ import annotations

import time
from typing import Any

import httpx

from services.live_prices import FOODSTUFFS, UA, WW_SITE
from services.places import find_in_text, km

_CACHE: dict[str, tuple[float, list[dict]]] = {}
_TTL = 24 * 3600

CHAIN_LABEL = {"paknsave": "PAK'nSAVE", "woolworths": "Woolworths", "newworld": "New World"}


async def _foodstuffs(chain: str) -> list[dict]:
    site, api = FOODSTUFFS[chain]
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": UA}) as c:
        r = await c.post(site + "/api/user/get-current-user",
                         headers={"Content-Type": "application/json"}, content="{}")
        r.raise_for_status()
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        r = await c.get(api + "/v1/edge/store", headers=h)
        r.raise_for_status()
    out = []
    for s in r.json().get("stores", []):
        if s.get("latitude") is None:
            continue
        label = CHAIN_LABEL[chain]
        out.append({
            "chain": chain, "ext_id": s["id"], "name": s["name"],
            "suburb": s["name"].replace(label, "").strip() or s.get("address", ""),
            "address": s.get("address", ""), "lat": s["latitude"], "lng": s["longitude"],
        })
    return out


async def _woolworths() -> list[dict]:
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": UA}) as c:
        r = await c.get(WW_SITE + "/api/v1/addresses/pickup-addresses",
                        headers={"x-requested-with": "OnlineShopping.WebApp", "Accept": "application/json"})
        r.raise_for_status()
    out, seen = [], set()
    # the first area lists every store; the others are regions ('Wellington', 'Canterbury', ...)
    region_of = {}
    for area in r.json().get("storeAreas", []):
        if not (area.get("name") or "").lower().startswith("all "):
            for s in area.get("storeAddresses", []):
                region_of[s["id"]] = area["name"]
    for area in r.json().get("storeAreas", []):
        for s in area.get("storeAddresses", []):
            name = (s.get("name") or "").strip()
            if s["id"] in seen or not name.lower().startswith(("woolworths", "countdown")):
                continue  # skip lockers / click & collect points
            seen.add(s["id"])
            title = name.split(" ", 1)[1] if " " in name else name
            # placed at the suburb in its name or address; a few cannot be placed (lat None):
            # still crawled, just never picked as someone's nearest store
            place = find_in_text(title) or find_in_text(s.get("address", "")) or {}
            out.append({
                "chain": "woolworths", "ext_id": str(s["id"]), "name": name.strip(),
                "suburb": title.strip(), "address": s.get("address", ""),
                "lat": place.get("lat"), "lng": place.get("lng"), "area": region_of.get(s["id"]),
            })
    return out


async def chain_stores(chain: str) -> list[dict]:
    hit = _CACHE.get(chain)
    if hit and time.time() - hit[0] < _TTL:
        return hit[1]
    stores = await (_woolworths() if chain == "woolworths" else _foodstuffs(chain))
    _CACHE[chain] = (time.time(), stores)
    return stores


# Regions crawled in full: every store of the three chains there.
# Woolworths says which region a store is in; Foodstuffs stores are taken by distance.
REGIONS = {
    "wellington": {"centre": (-41.2865, 174.7762), "km": 55, "woolworths_area": "Wellington"},
    "nz": None,  # every store in New Zealand
}


async def region_stores(region: str) -> list[dict]:
    """Every PAK'nSAVE, Woolworths and New World in a region ('nz' = the whole country)."""
    r = REGIONS[region]
    out = []
    for chain in ("paknsave", "woolworths", "newworld"):
        for s in await chain_stores(chain):
            if r is None:
                out.append(s)
                continue
            if chain == "woolworths":
                if s.get("area") != r["woolworths_area"]:
                    continue  # e.g. Auckland's 'Mt Wellington' sits near Wellington by name only
            elif s["lat"] is None or km(*r["centre"], s["lat"], s["lng"]) > r["km"]:
                continue
            out.append(s)
    return out


async def nearest(lat: float, lng: float) -> dict[str, dict[str, Any] | None]:
    """{chain: nearest store with distance_km} for all three chains."""
    out: dict[str, dict | None] = {}
    for chain in ("paknsave", "woolworths", "newworld"):
        try:
            stores = await chain_stores(chain)
        except Exception as e:
            print(f"[stores] {chain} list failed: {e}")
            out[chain] = None
            continue
        stores = [s for s in stores if s["lat"] is not None]
        if not stores:
            out[chain] = None
            continue
        best = min(stores, key=lambda s: km(lat, lng, s["lat"], s["lng"]))
        out[chain] = {**best, "distance_km": round(km(lat, lng, best["lat"], best["lng"]), 1)}
    return out
