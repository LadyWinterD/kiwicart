"""
One-off: build the 100-recipe library.

    cd D:\\Shop\\backend
    ..\\venv\\Scripts\\python -m scripts.build_recipe_library

1. 60 from TheMealDB (mains across categories) and 40 from USDA MyPlate Kitchen (via myplate.food)
2. Gemini rewrites each one for NZ: ingredient names shops use, metric amounts, short steps, tags
3. One 480px WebP photo per recipe in data/images/recipes/
4. Prices from the local price database
Safe to re-run: recipes already in the library are skipped.
"""
from __future__ import annotations

import asyncio
import io
import json
import random
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from database import get_db  # noqa: E402
from services import price_db  # noqa: E402
from services import recipe_library as lib  # noqa: E402
from services.gemini import _generate  # noqa: E402

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
MEALDB = "https://www.themealdb.com/api/json/v1/1"
MYPLATE = "https://myplate.food"
IMG_DIR = price_db.IMAGE_DIR / "recipes"
CUISINES = ["Asian", "Italian", "Indian", "Mexican", "Kiwi classics", "Salads & light", "Other"]

# how many from each TheMealDB category (60 in all)
MEALDB_PLAN = {"Chicken": 12, "Beef": 9, "Pasta": 7, "Seafood": 7, "Vegetarian": 7, "Pork": 6, "Lamb": 4,
               "Vegan": 3, "Breakfast": 3, "Side": 2}
NOT_A_MEAL = re.compile(r"\b(cakes?|cheesecake|cookies?|muffins?|brownies?|pie crust|smoothies?|parfait|puddings?|"
                        r"dressing|dips?|spreads?|jam|ice|punch|shakes?|bars?|crisp|cobbler|granola|"
                        r"popsicles?|frosting|mousse|fudgy|fudge|salsa|pickled|pickles?|pate|buns?|"
                        r"dinner rolls|feather rolls|bread rolls|bread|"
                        r"cornbread|biscuits?|scones?|loaf|jelly|candy|truffles?|tarts?)\b", re.I)
TARGET = {"themealdb": 60, "myplate": 40}

TIDY_SCHEMA = {
    "type": "object", "required": ["recipes"],
    "properties": {"recipes": {"type": "array", "items": {
        "type": "object",
        "required": ["key", "name", "description", "cuisine", "difficulty", "prep_mins", "servings", "one_pot",
                     "main_ingredient", "ingredients", "steps"],
        "properties": {
            "key": {"type": "string"},
            "name": {"type": "string"},
            "description": {"type": "string"},
            "cuisine": {"type": "string", "enum": CUISINES},
            "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"]},
            "prep_mins": {"type": "integer"},
            "servings": {"type": "integer"},
            "one_pot": {"type": "boolean"},
            "main_ingredient": {"type": "string"},
            "ingredients": {"type": "array", "items": {
                "type": "object", "required": ["name", "quantity", "is_staple"],
                "properties": {"name": {"type": "string"}, "quantity": {"type": "string"},
                               "is_staple": {"type": "boolean"}}}},
            "steps": {"type": "array", "items": {"type": "string"}},
        }}}},
}


async def fetch_mealdb(c: httpx.AsyncClient, need: int = 60, skip: set[str] | None = None) -> list[dict]:
    """Up to `need` new meals, spread over categories, skipping ids in `skip` (have / blocked)."""
    skip = skip or set()
    pools = {}
    for cat in MEALDB_PLAN:
        r = await c.get(f"{MEALDB}/filter.php", params={"c": cat})
        meals = [m for m in (r.json() or {}).get("meals") or []
                 if f"themealdb:{m['idMeal']}" not in skip and not NOT_A_MEAL.search(m["strMeal"])]
        random.Random(cat).shuffle(meals)
        pools[cat] = meals
    # take from each category in proportion to the plan, round-robin
    order = [cat for cat, n in MEALDB_PLAN.items() for _ in range(n)]
    picks = []
    while len(picks) < need and any(pools.values()):
        for cat in order:
            if len(picks) >= need:
                break
            if pools[cat]:
                picks.append((cat, pools[cat].pop(0)))
    out = []
    for cat, m in picks:
        if True:
            d = ((await c.get(f"{MEALDB}/lookup.php", params={"i": m["idMeal"]})).json() or {}).get("meals")
            if not d:
                continue
            d = d[0]
            ings = []
            for i in range(1, 21):
                name = (d.get(f"strIngredient{i}") or "").strip()
                if name:
                    ings.append(f"{(d.get(f'strMeasure{i}') or '').strip()} {name}".strip())
            steps = [s.strip() for s in re.split(r"\r?\n+|(?<=\.)\s+(?=STEP|\d+\.)", d.get("strInstructions") or "")
                     if len(s.strip()) > 3]
            out.append({"source": "themealdb", "source_id": d["idMeal"], "name": d["strMeal"],
                        "area": d.get("strArea"), "category": cat, "ingredients": ings, "steps": steps,
                        "image": d.get("strMealThumb"),
                        "url": f"https://www.themealdb.com/meal/{d['idMeal']}",
                        "credit": "Recipe & photo: TheMealDB"})
            await asyncio.sleep(0.2)
    print(f"  TheMealDB: {len(out)}")
    return out


async def fetch_myplate(c: httpx.AsyncClient, want: int = 40, have: set | None = None) -> list[dict]:
    page = (await c.get(f"{MYPLATE}/recipes")).text
    links = sorted(set(re.findall(r'href="(/recipes/[a-z0-9-]+)"', page)))
    random.Random(7).shuffle(links)
    out = []
    for path in links:
        if len(out) >= want:
            break
        if NOT_A_MEAL.search(path.replace("-", " ")):
            continue
        if have and f"myplate:{path.rsplit('/', 1)[-1]}" in have:
            continue
        html = (await c.get(MYPLATE + path)).text
        rec = None
        for b in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', html, re.S):
            try:
                d = json.loads(b)
            except Exception:
                continue
            for x in d if isinstance(d, list) else [d]:
                if x.get("@type") in ("Recipe", ["Recipe"]):
                    rec = x
        await asyncio.sleep(0.3)
        if not rec or not rec.get("image") or len(rec.get("recipeIngredient") or []) < 4:
            continue
        if NOT_A_MEAL.search(rec.get("name", "")):
            continue
        img = rec["image"][0] if isinstance(rec["image"], list) else rec["image"]
        steps = [s.get("text", "") for s in rec.get("recipeInstructions") or [] if isinstance(s, dict)]
        out.append({"source": "myplate", "source_id": path.rsplit("/", 1)[-1], "name": rec["name"],
                    "area": "", "category": "", "ingredients": rec["recipeIngredient"], "steps": steps,
                    "image": img, "url": MYPLATE + path,
                    "credit": "Recipe: USDA MyPlate Kitchen (public domain)"})
    print(f"  MyPlate: {len(out)}")
    return out


def tidy_batch(batch: list[dict]) -> list[dict]:
    raw = [{"key": f"{b['source']}:{b['source_id']}", "name": b["name"], "area": b["area"],
            "ingredients": b["ingredients"], "steps": b["steps"][:20]} for b in batch]
    prompt = (
        "Rewrite these recipes for a New Zealand grocery app. For each one, keep the same `key`.\n"
        "- name: short English dish name.\n"
        "- description: one plain sentence in your own words.\n"
        f"- cuisine: one of {CUISINES} ('Kiwi classics' for British/American/NZ home cooking; "
        "'Salads & light' for salads and light meals).\n"
        "- difficulty, prep_mins (total time), servings, one_pot (cooked in one pot/pan/tray).\n"
        "- main_ingredient: the most important ingredient.\n"
        "- ingredients: plain names NZ supermarkets use (courgette not zucchini, capsicum not bell pepper, "
        "coriander not cilantro, mince not ground beef), no brands; quantity in metric (g, ml, or a count); "
        "is_staple=true only for oil, salt, pepper, sugar, flour, dried herbs/spices, stock cubes, soy sauce, "
        "vinegar, water.\n"
        "- steps: 3-7 short steps, rewritten in your own words, metric and Celsius.\n"
        "Return JSON only.\n\n" + json.dumps(raw, ensure_ascii=False)
    )
    return _generate([prompt], TIDY_SCHEMA, 0.3).get("recipes", [])


async def save_image(c: httpx.AsyncClient, url: str, name: str) -> str | None:
    from PIL import Image
    try:
        r = await c.get(url)
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        im.thumbnail((480, 480))
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        fname = f"{lib.slug(name)}.webp"
        im.save(IMG_DIR / fname, "WEBP", quality=80, method=4)
        return f"/product-images/recipes/{fname}"
    except Exception as e:
        print(f"  image failed for {name}: {e}")
        return None


async def main():
    db = await get_db()
    try:
        await lib.init(db)
        await db.execute("CREATE TABLE IF NOT EXISTS recipe_library_blocked (source TEXT, source_id TEXT, "
                         "PRIMARY KEY (source, source_id))")
        # Not a main meal (muffins, salsa, mousse...): remove and never fetch again
        async with db.execute("SELECT id, source, source_id, name FROM recipe_library") as cur:
            for rid, src, sid, name in await cur.fetchall():
                if NOT_A_MEAL.search(name):
                    print(f"  removing (not a meal): {name}")
                    await db.execute("INSERT OR IGNORE INTO recipe_library_blocked VALUES (?, ?)", (src, sid))
                    await db.execute("DELETE FROM recipe_library_prices WHERE recipe_id = ?", (rid,))
                    await db.execute("DELETE FROM recipe_library WHERE id = ?", (rid,))
        await db.commit()
        async with db.execute("SELECT source || ':' || source_id FROM recipe_library "
                              "UNION SELECT source || ':' || source_id FROM recipe_library_blocked") as cur:
            skip = {r[0] for r in await cur.fetchall()}
        async with db.execute("SELECT source, COUNT(*) FROM recipe_library GROUP BY 1") as cur:
            counts = {r[0]: r[1] for r in await cur.fetchall()}
        need = {s: max(0, n - counts.get(s, 0)) for s, n in TARGET.items()}
        print(f"library has {sum(counts.values())} recipes; need {need}")
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers={"User-Agent": UA}) as c:
            print("downloading recipes…")
            raw = []
            if need["themealdb"]:
                raw += await fetch_mealdb(c, need["themealdb"], skip)
            if need["myplate"]:
                raw += await fetch_myplate(c, need["myplate"], skip)
            raw = [r for r in raw if f"{r['source']}:{r['source_id']}" not in skip]
            print(f"{len(raw)} new recipes to tidy")
            by_key = {f"{r['source']}:{r['source_id']}": r for r in raw}
            batches = [raw[i:i + 5] for i in range(0, len(raw), 5)]
            gate = asyncio.Semaphore(1)  # one at a time: the free Gemini quota is per minute

            async def run(b):
                async with gate:
                    for attempt in range(3):
                        try:
                            return await asyncio.to_thread(tidy_batch, b)
                        except Exception as e:
                            print(f"  tidy retry {attempt + 1}: {e}")
                            await asyncio.sleep(5 * (attempt + 1))
                    return []

            tidied = [t for res in await asyncio.gather(*(run(b) for b in batches)) for t in res]
            print(f"tidied {len(tidied)}")
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            saved = 0
            for t in tidied:
                src = by_key.get(t.get("key", ""))
                if not src:
                    continue
                if NOT_A_MEAL.search(t["name"]):
                    await db.execute("INSERT OR IGNORE INTO recipe_library_blocked VALUES (?, ?)",
                                     (src["source"], src["source_id"]))
                    continue
                img = await save_image(c, src["image"], f"{src['source']}-{t['name']}") if src.get("image") else None
                await db.execute(
                    """INSERT OR IGNORE INTO recipe_library
                       (source, source_id, source_url, credit, name, description, cuisine, difficulty, prep_mins,
                        servings, one_pot, main_ingredient, ingredients, steps, image_path, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (src["source"], src["source_id"], src["url"], src["credit"], t["name"], t["description"],
                     t["cuisine"], t["difficulty"], t["prep_mins"], t["servings"], int(t["one_pot"]),
                     t["main_ingredient"], json.dumps(t["ingredients"], ensure_ascii=False),
                     json.dumps(t["steps"], ensure_ascii=False), img, now))
                saved += 1
            await db.commit()
            print(f"saved {saved} recipes")
        await lib.reprice(db)
        async with db.execute("SELECT source, COUNT(*), SUM(image_path IS NOT NULL) FROM recipe_library GROUP BY 1") as cur:
            print("library:", [tuple(r) for r in await cur.fetchall()])
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
