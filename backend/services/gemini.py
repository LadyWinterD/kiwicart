"""
Gemini Vision service using the google-genai SDK (not the deprecated google-generativeai).
Loads GEMINI_API_KEY from backend/.env via python-dotenv.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the backend directory (works whether called from backend/ or D:\Shop)
_env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_env_path)

try:
    from google import genai
    from google.genai import types as genai_types
    _GENAI_AVAILABLE = True
except ImportError:
    _GENAI_AVAILABLE = False

# gemini-2.5-flash is closed to new API keys; override with GEMINI_MODEL in backend/.env
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")


def _client():
    if not _GENAI_AVAILABLE:
        raise RuntimeError("google-genai package not installed")
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key or api_key.startswith("your"):
        raise RuntimeError("GEMINI_API_KEY not set in backend/.env")
    return genai.Client(api_key=api_key, http_options=genai_types.HttpOptions(timeout=60_000))


def _generate(contents: list, schema: dict, temperature: float) -> dict:
    """One structured Gemini call. Any API failure becomes a RuntimeError (routers -> 503)."""
    client = _client()
    try:
        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=contents,
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                temperature=temperature,
            ),
        )
        return json.loads(response.text)
    except RuntimeError:
        raise
    except Exception as e:  # bad key, retired model, quota, timeout, bad JSON
        msg = str(e)
        if "API_KEY_INVALID" in msg or "API key not valid" in msg:
            raise RuntimeError("Gemini API key is not valid - check GEMINI_API_KEY in backend/.env")
        if "NOT_FOUND" in msg:
            raise RuntimeError(f"Gemini model '{GEMINI_MODEL}' is not available - set GEMINI_MODEL in backend/.env")
        if "RESOURCE_EXHAUSTED" in msg or "429" in msg:
            raise RuntimeError("Gemini free quota used up - try again later")
        raise RuntimeError(f"Gemini request failed: {msg[:200]}")


# ─────────────────────────────────────────────────────────────
# JSON schemas (match design.md §4)
# ─────────────────────────────────────────────────────────────

_FRIDGE_SCHEMA = {
    "type": "object",
    "required": ["items"],
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "estimated_quantity", "shelf_life_days"],
                "properties": {
                    "name":               {"type": "string"},
                    "estimated_quantity": {"type": "string"},
                    "shelf_life_days":    {"type": "integer"},
                    "is_staple":          {"type": "boolean"},
                    "confidence":         {"type": "number"},
                },
            },
        }
    },
}

_SHELF_TAG_SCHEMA = {
    "type": "object",
    "required": ["product_name", "pack_price", "pack_size", "unit_price", "unit"],
    "properties": {
        "product_name":  {"type": "string"},
        "pack_price":    {"type": "number"},
        "pack_size":     {"type": "string"},
        "unit_price":    {"type": "number"},
        "unit":          {"type": "string", "enum": ["per_100g", "per_100ml", "per_unit"]},
        "is_special":    {"type": "boolean"},
        "special_label": {"type": "string"},
        "confidence":    {"type": "number"},
    },
}

_RECIPE_MATCH_SCHEMA = {
    "type": "object",
    "required": ["matches"],
    "properties": {
        "matches": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["recipe_id", "match_pct", "mode", "missing_ingredients"],
                "properties": {
                    "recipe_id":   {"type": "integer"},
                    "recipe_name": {"type": "string"},
                    "match_pct":   {"type": "number"},
                    "mode": {
                        "type": "string",
                        "enum": ["zero_spend", "one_item_topup", "needs_shopping"],
                    },
                    "missing_ingredients": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name":       {"type": "string"},
                                "on_special": {"type": "boolean"},
                                "store":      {"type": "string"},
                            },
                        },
                    },
                    "eat_order": {"type": "integer"},
                },
            },
        }
    },
}


# ─────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────

def _image_part(base64_data: str):
    """Build an inline image part from raw base64 (no data-URL prefix)."""
    return genai_types.Part.from_bytes(
        data=base64_data,
        mime_type="image/jpeg",
    )


async def scan_fridge(base64_image: str) -> dict:
    """
    Pass a compressed fridge photo to Gemini Vision.
    Returns parsed JSON matching _FRIDGE_SCHEMA.
    """
    prompt = (
        "Identify every visible food and drink item in this fridge photo. "
        "Include partial items (e.g. 'half an onion'). "
        "Estimate shelf life in days from today. "
        "Mark common condiments and pantry staples (soy sauce, butter, ketchup) as is_staple=true. "
        "Return JSON only — no markdown, no explanation."
    )
    return _generate([_image_part(base64_image), prompt], _FRIDGE_SCHEMA, 0.1)


async def verify_shelf_tag(base64_image: str) -> dict:
    """
    Read price and product name from a supermarket shelf-tag photo.
    Returns parsed JSON matching _SHELF_TAG_SCHEMA.
    """
    prompt = (
        "Read the price and product name from this New Zealand supermarket shelf tag. "
        "Extract pack_price (NZD), pack_size (e.g. '500g'), "
        "unit_price per 100g or 100ml, and whether it is a special/deal. "
        "Return JSON only — no markdown, no explanation."
    )
    return _generate([_image_part(base64_image), prompt], _SHELF_TAG_SCHEMA, 0.1)


async def match_recipes_to_fridge(
    fridge_items: list[dict],
    recipes: list[dict],
    specials: list[dict],
) -> dict:
    """
    Given detected fridge items, available recipes, and today's specials,
    return recipe match groups (zero_spend / one_item_topup / needs_shopping)
    sorted by eat_order (shortest shelf-life items first).
    """
    # Build a compact context string — keep token count low
    fridge_str = json.dumps(
        [{"name": i["name"], "qty": i.get("estimated_quantity", ""), "shelf_days": i.get("shelf_life_days", 7)}
         for i in fridge_items],
        indent=None,
    )
    recipe_str = json.dumps(
        [{"id": r["id"], "name": r["name"],
          "ingredients": [ing["ingredient_name"] for ing in r.get("ingredients", []) if not ing.get("is_staple")]}
         for r in recipes],
        indent=None,
    )
    specials_str = json.dumps(
        [{"name": s["name"], "store": s.get("store_name", "")} for s in specials[:20]],
        indent=None,
    )

    prompt = (
        f"Fridge contents: {fridge_str}\n"
        f"Available recipes: {recipe_str}\n"
        f"Today's specials: {specials_str}\n\n"
        "For each recipe calculate match_pct (0-100) based on how many non-staple ingredients "
        "are already in the fridge. "
        "Classify mode: zero_spend (>=95% match), one_item_topup (>=75% and missing <=2 items), "
        "needs_shopping (everything else). "
        "For missing_ingredients check if the item is in today's specials. "
        "eat_order: rank recipes so those using shortest-shelf-life fridge items come first (1=cook first). "
        "Return JSON only — no markdown, no explanation."
    )
    return _generate([prompt], _RECIPE_MATCH_SCHEMA, 0.2)


# ─────────────────────────────────────────────────────────────
# Recipes invented from what is in the fridge (no preset recipe list)
# ─────────────────────────────────────────────────────────────

_FRIDGE_RECIPES_SCHEMA = {
    "type": "object",
    "required": ["recipes"],
    "properties": {
        "recipes": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "description", "prep_mins", "uses", "missing",
                             "mode", "match_pct", "eat_order", "steps", "image_query", "main_ingredient"],
                "properties": {
                    "name":        {"type": "string"},
                    "description": {"type": "string"},
                    "prep_mins":   {"type": "integer"},
                    "uses":        {"type": "array", "items": {"type": "string"}},
                    "missing": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["name", "quantity"],
                            "properties": {"name": {"type": "string"}, "quantity": {"type": "string"}},
                        },
                    },
                    "mode": {"type": "string", "enum": ["zero_spend", "one_item_topup", "needs_shopping"]},
                    "match_pct":   {"type": "number"},
                    "eat_order":   {"type": "integer"},
                    "steps":       {"type": "array", "items": {"type": "string"}},
                    "image_query": {"type": "string"},
                    "main_ingredient": {"type": "string"},
                },
            },
        }
    },
}


async def recipes_from_fridge(
    fridge_items: list[dict],
    specials: list[str],
    servings: int = 2,
    lifestyle_tags: list[str] | None = None,
    count: int = 6,
) -> dict:
    """
    Invent `count` home-cooked dishes from what is actually in the fridge.
    Pantry staples (oil, salt, pepper, flour, sugar, soy sauce...) are assumed.
    """
    fridge_str = json.dumps(
        [{"name": i.get("name"), "qty": i.get("estimated_quantity") or i.get("quantity") or "",
          "shelf_days": i.get("shelf_life_days", 7)} for i in fridge_items],
        ensure_ascii=False,
    )
    prompt = (
        f"My fridge has: {fridge_str}\n"
        f"Cooking for {servings} people in New Zealand."
        + (f" Household: {', '.join(lifestyle_tags)}." if lifestyle_tags else "")
        + (f"\nFood on special at my supermarkets today (use only if it fits a dish): "
           f"{', '.join(specials[:30])}" if specials else "")
        + f"\n\nSuggest {count} different, realistic dishes I can cook, built around the fridge items. "
        "Assume basic pantry staples (oil, salt, pepper, flour, sugar, rice, pasta, soy sauce, spices). "
        "Prefer dishes needing nothing extra; a few may need 1-3 extra items, ideally ones on special. "
        "uses: fridge item names used, exactly as written above. "
        "missing: extra food ingredients to buy (not pantry staples), as a plain ingredient name "
        "like 'canned tuna' or 'bread rolls' (not a brand or product title), with the amount, e.g. '400g'. "
        "mode: zero_spend if missing is empty, one_item_topup if 1 missing, else needs_shopping. "
        "match_pct: share of the dish's main ingredients I already have (0-100). "
        "eat_order: 1 = cook first because it uses the items that expire soonest. "
        "steps: 3-5 short cooking steps. "
        "image_query: the common English name of the dish, e.g. 'Fried rice'. "
        "main_ingredient: the single most important ingredient, e.g. 'chicken thighs'. "
        "Return JSON only."
    )
    return _generate([prompt], _FRIDGE_RECIPES_SCHEMA, 0.6)


# ─────────────────────────────────────────────────────────────
# Recipe ideas for the Recipes page (filters + budget + optional fridge)
# ─────────────────────────────────────────────────────────────

_IDEAS_SCHEMA = {
    "type": "object",
    "required": ["recipes"],
    "properties": {
        "recipes": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "description", "cuisine", "prep_mins", "difficulty",
                             "ingredients", "steps", "image_query", "main_ingredient"],
                "properties": {
                    "name":        {"type": "string"},
                    "description": {"type": "string"},
                    "cuisine":     {"type": "string"},
                    "prep_mins":   {"type": "integer"},
                    "difficulty":  {"type": "string", "enum": ["easy", "medium", "hard"]},
                    "ingredients": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "required": ["name", "quantity", "from_fridge", "is_staple"],
                            "properties": {
                                "name":        {"type": "string"},
                                "quantity":    {"type": "string"},
                                "from_fridge": {"type": "boolean"},
                                "is_staple":   {"type": "boolean"},
                            },
                        },
                    },
                    "steps":       {"type": "array", "items": {"type": "string"}},
                    "image_query": {"type": "string"},
                    "main_ingredient": {"type": "string"},
                },
            },
        }
    },
}

EFFORT_TEXT = {
    "quick": "ready in 20 minutes or less",
    "easy": "easy for a beginner, 7 ingredients or fewer",
    "one-pot": "cooked in one pot, pan or tray",
}


async def recipe_ideas(
    query: str = "",
    cuisines: list[str] | None = None,
    efforts: list[str] | None = None,
    budget: float | None = None,
    servings: int = 2,
    lifestyle_tags: list[str] | None = None,
    specials: list[str] | None = None,
    fridge_items: list[dict] | None = None,
    avoid: list[str] | None = None,
    count: int = 6,
) -> dict:
    """New dish ideas each call: filters, a total budget, and (optionally) the fridge."""
    rules = []
    if query:
        rules.append(f"The cook asked for: {query!r}.")
    if cuisines:
        rules.append(f"Cuisines: {', '.join(cuisines)} (spread the dishes across them).")
    if efforts:
        rules.append("Every dish must be " + " and ".join(EFFORT_TEXT.get(e, e) for e in efforts) + ".")
    if budget:
        rules.append(f"Total shopping cost for the whole meal must be under NZ${budget:.0f} "
                     "at New Zealand supermarket prices (fridge items and pantry staples are free).")
    if lifestyle_tags:
        rules.append(f"Household: {', '.join(lifestyle_tags)}.")
    if fridge_items:
        fr = ", ".join(f"{i.get('name')}" + (f" ({i.get('quantity') or i.get('estimated_quantity')})"
                       if (i.get('quantity') or i.get('estimated_quantity')) else "") for i in fridge_items)
        rules.append(f"Use what is already in my fridge where it fits: {fr}. "
                     "Mark those ingredients from_fridge=true.")
    else:
        rules.append("Assume the fridge is empty: from_fridge=false for every ingredient.")
    if specials:
        rules.append(f"Food on special today: {', '.join(specials[:30])}. At most 2 dishes may "
                     "build on a special; the rest should not.")
    rules.append("Make the dishes truly different: each a different main protein or vegetable "
                 "and a different cooking style.")
    if avoid:
        rules.append(f"Do not repeat these dishes: {', '.join(avoid[:20])}.")

    prompt = (
        f"Suggest {count} different, realistic home-cooked dishes for {servings} people in New Zealand.\n"
        + "\n".join(rules)
        + "\nIngredients: plain names like 'chicken thighs' or 'canned tomatoes' (no brands), with amounts "
        "for the whole meal, e.g. '600g', '1', '2 cups'. "
        "is_staple=true for pantry basics (oil, salt, pepper, sugar, flour, soy sauce, dried spices, stock cubes). "
        "steps: 3-6 short steps. image_query: the common English dish name. "
        "main_ingredient: the most important ingredient. Use English. Return JSON only."
    )
    # runs in a thread, so several requests can be made at once
    import asyncio
    return await asyncio.to_thread(_generate, [prompt], _IDEAS_SCHEMA, 0.9)
