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

GEMINI_MODEL = "gemini-2.5-flash"


def _client():
    if not _GENAI_AVAILABLE:
        raise RuntimeError("google-genai package not installed")
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set in backend/.env")
    return genai.Client(api_key=api_key)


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
    client = _client()
    prompt = (
        "Identify every visible food and drink item in this fridge photo. "
        "Include partial items (e.g. 'half an onion'). "
        "Estimate shelf life in days from today. "
        "Mark common condiments and pantry staples (soy sauce, butter, ketchup) as is_staple=true. "
        "Return JSON only — no markdown, no explanation."
    )
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[_image_part(base64_image), prompt],
        config=genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_FRIDGE_SCHEMA,
            temperature=0.1,
        ),
    )
    return json.loads(response.text)


async def verify_shelf_tag(base64_image: str) -> dict:
    """
    Read price and product name from a supermarket shelf-tag photo.
    Returns parsed JSON matching _SHELF_TAG_SCHEMA.
    """
    client = _client()
    prompt = (
        "Read the price and product name from this New Zealand supermarket shelf tag. "
        "Extract pack_price (NZD), pack_size (e.g. '500g'), "
        "unit_price per 100g or 100ml, and whether it is a special/deal. "
        "Return JSON only — no markdown, no explanation."
    )
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[_image_part(base64_image), prompt],
        config=genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_SHELF_TAG_SCHEMA,
            temperature=0.1,
        ),
    )
    return json.loads(response.text)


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
    client = _client()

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
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=[prompt],
        config=genai_types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_RECIPE_MATCH_SCHEMA,
            temperature=0.2,
        ),
    )
    return json.loads(response.text)
