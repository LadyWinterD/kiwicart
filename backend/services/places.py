"""
NZ suburb / town lookup with fuzzy matching ("kilbern" -> Kilbirnie).

Data: backend/data/nz_places.json, built once from OpenStreetMap
(c) OpenStreetMap contributors, ODbL 1.0 - https://www.openstreetmap.org/copyright
"""
from __future__ import annotations

import json
import math
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "data" / "nz_places.json"

# Bigger places first when scores tie
_TYPE_BOOST = {"city": 0.06, "town": 0.05, "suburb": 0.04, "quarter": 0.02, "village": 0.01, "neighbourhood": 0.0}


def _fold(s: str) -> str:
    """lower-case, drop macrons: 'Taupō' -> 'taupo'."""
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


@lru_cache(maxsize=1)
def places() -> list[dict]:
    data = json.loads(_PATH.read_text(encoding="utf-8"))
    out = data["places"]
    for p in out:
        p["_key"] = _fold(p["name"])
    return out


def _score(q: str, key: str) -> float:
    if key == q:
        return 1.0
    if key.startswith(q):
        return 0.9 + 0.1 * len(q) / len(key)
    if q in key:
        return 0.75
    # typo tolerance: compare against the same-length start of the name, and the whole name
    head = SequenceMatcher(None, q, key[: len(q) + 1]).ratio()
    whole = SequenceMatcher(None, q, key).ratio()
    return max(head * 0.85, whole * 0.8)


def suggest(query: str, limit: int = 8) -> list[dict]:
    q = _fold(query)
    for short, full in (("mt ", "mount "), ("mt. ", "mount "), ("st ", "saint ")):
        if q.startswith(short):
            q = full + q[len(short):]
    if len(q) < 2:
        return []
    scored = []
    for p in places():
        s = _score(q, p["_key"])
        if s >= 0.6:
            scored.append((s + _TYPE_BOOST.get(p["type"], 0), p))
    scored.sort(key=lambda x: (-x[0], x[1]["name"]))
    seen: set[tuple[str, str]] = set()
    out: list[dict] = []
    for s, p in scored:
        k = (p["name"], p["area"])
        if k in seen:
            continue
        seen.add(k)
        out.append({"name": p["name"], "area": p["area"], "type": p["type"],
                    "lat": p["lat"], "lng": p["lng"], "score": round(s, 3)})
        if len(out) >= limit:
            break
    return out


def find_in_text(text: str) -> dict | None:
    """First known place name that appears as a word in `text` (longest name wins)."""
    t = f" {_fold(text)} "
    best = None
    for p in places():
        k = p["_key"]
        if len(k) >= 4 and f" {k} " in t and (best is None or len(k) > len(best["_key"])):
            best = p
    return best


def km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
