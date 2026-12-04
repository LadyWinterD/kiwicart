"""
Pictures for recipes the AI invents.

1. TheMealDB (free test key '1', https://www.themealdb.com/api.php): a photo of the
   dish itself when it knows a dish with that name.
2. Openverse (https://openverse.org, no key): a Creative-Commons photo whose title
   matches the dish; shown with its credit line.
3. Otherwise a real supermarket photo of the dish's main ingredient (live search
   at the household's stores), so every card still has a true picture.
(Gemini image generation is not in the free tier, so it is not used.)
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import httpx

from services.live_prices import UA

MEALDB = "https://www.themealdb.com/api/json/v1/1/search.php"
OPENVERSE = "https://api.openverse.org/v1/images/"
_DISK = Path(__file__).resolve().parent.parent / "data" / "dish_photos.json"
_cache: dict[str, str | None] = {}


def _words(s: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]+", s.lower()) if len(w) > 2}


async def mealdb_photo(client: httpx.AsyncClient, dish: str) -> str | None:
    """Photo of a TheMealDB dish whose name shares most words with `dish`."""
    key = dish.lower().strip()
    if key in _cache:
        return _cache[key]
    url = None
    try:
        r = await client.get(MEALDB, params={"s": dish}, timeout=8)
        meals = (r.json() or {}).get("meals") or []
        want = _words(dish)
        best, best_score = None, 0.0
        for m in meals:
            have = _words(m.get("strMeal", ""))
            score = len(want & have) / max(len(want), 1)
            if score > best_score:
                best, best_score = m, score
        if best and best_score >= 0.5:
            url = best.get("strMealThumb")
            url = f"{url}/medium" if url and not url.endswith("/medium") else url
    except Exception as e:
        print(f"[images] mealdb '{dish}' failed: {e}")
    _cache[key] = url
    return url


def _load_disk() -> dict:
    try:
        return json.loads(_DISK.read_text(encoding="utf-8"))
    except Exception:
        return {}


_ov_cache: dict[str, dict | None] = _load_disk()


async def openverse_photo(client: httpx.AsyncClient, dish: str) -> dict | None:
    """
    A Creative-Commons photo of the dish from Openverse (no key needed).
    Returns {url, credit, link} or None. Results are kept on disk (rate limits).
    """
    key = dish.lower().strip()
    if key in _ov_cache:
        return _ov_cache[key]
    found = None
    try:
        r = await client.get(OPENVERSE, params={
            "q": dish, "page_size": 10, "license_type": "all-cc", "mature": "false",
        }, timeout=10)
        if r.status_code == 200:
            want = _words(dish)
            for x in r.json().get("results", []):
                title = x.get("title") or ""
                # most of the dish's words must be in the photo's title
                if want and len(want & _words(title)) * 2 >= len(want) and x.get("thumbnail"):
                    creator = x.get("creator") or "unknown"
                    lic = (x.get("license") or "").upper()
                    found = {"url": x["thumbnail"], "link": x.get("foreign_landing_url") or "",
                             "credit": f"Photo: {creator} · CC {lic}".strip()}
                    break
        else:
            print(f"[images] openverse {r.status_code} for '{dish}'")
            return None  # do not cache a rate-limit miss
    except Exception as e:
        print(f"[images] openverse '{dish}' failed: {e}")
        return None
    _ov_cache[key] = found
    try:
        _DISK.write_text(json.dumps(_ov_cache, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return found


async def add_images(recipes: list[dict], ingredient_photo) -> None:
    """
    Sets recipe['image_url'], recipe['image_kind'] ('dish' | 'ingredient' | None)
    and recipe['image_credit'] / ['image_link'] for Creative-Commons photos.
    ingredient_photo: async fn(name) -> url | None (real product photo).
    """
    async with httpx.AsyncClient(headers={"User-Agent": UA}, follow_redirects=True) as c:
        async def one(r: dict):
            r["image_credit"] = r["image_link"] = None
            query = r.get("image_query") or r.get("name", "")
            url = await mealdb_photo(c, query)
            if url:
                r["image_url"], r["image_kind"] = url, "dish"
                r["image_credit"] = "Photo: TheMealDB"
                return
            for q in dict.fromkeys([query, r.get("name", "")]):
                ov = await openverse_photo(c, q) if q else None
                if ov:
                    r["image_url"], r["image_kind"] = ov["url"], "dish"
                    r["image_credit"], r["image_link"] = ov["credit"], ov["link"]
                    return
            ing = r.get("main_ingredient") or (r.get("uses") or [""])[0]
            url = await ingredient_photo(ing) if ing else None
            r["image_url"], r["image_kind"] = (url, "ingredient") if url else (None, None)

        await asyncio.gather(*(one(r) for r in recipes))
