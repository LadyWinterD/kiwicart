"""
Frequency-aware shelf-life stock-up advice.
Combines household meals_per_week with product shelf_life_days + is_freezable
to recommend how many units to buy without risking food waste.
"""
from __future__ import annotations
from typing import Any


def stockup_advice(
    product: dict[str, Any],
    meals_per_week: int = 4,
) -> dict[str, Any]:
    """
    Returns:
      {
        "badge": "🧊 Buy 3 extra — locks in savings" | "⚠️ 1 pack only — 2-day shelf life" | None,
        "recommended_qty": int,          # total units to buy (1 = just one)
        "reason": "freezable" | "long_shelf" | "perishable" | "regular",
      }
    """
    shelf_days: int = product.get("shelf_life_days") or 7
    is_freezable: bool = bool(product.get("is_freezable"))
    is_special: bool = bool(product.get("is_special"))
    discount_pct: float = float(product.get("discount_pct") or 0)

    # Only add stock-up advice on actual specials
    if not is_special or discount_pct < 10:
        return {"badge": None, "recommended_qty": 1, "reason": "regular"}

    # Perishable guard: short shelf life AND not freezable → buy exactly 1
    if shelf_days <= 3 and not is_freezable:
        return {
            "badge": f"⚠️ 1 pack only — {shelf_days}-day shelf life",
            "recommended_qty": 1,
            "reason": "perishable",
        }

    # Freezable or long shelf life → recommend extra units
    if is_freezable or shelf_days >= 60:
        # How many weeks does the discount cover? Based on cooking frequency.
        # Rule: buy enough for 2–3 weeks of use, capped at 4 units.
        weekly_use = max(1, meals_per_week // 3)       # rough sessions per product per week
        extra = min(3, max(1, round(2.5 / weekly_use)))
        total = 1 + extra
        shelf_label = "freezable" if is_freezable else f"{shelf_days}-day shelf life"
        return {
            "badge": f"🧊 Buy {extra} extra — locks in savings ({shelf_label})",
            "recommended_qty": total,
            "reason": "freezable" if is_freezable else "long_shelf",
        }

    # Mid-range perishable (4–59 days): light stock-up if meals frequency supports it
    if shelf_days >= 7 and meals_per_week >= 3:
        return {
            "badge": "🛒 Buy 1 extra — good deal while it lasts",
            "recommended_qty": 2,
            "reason": "long_shelf",
        }

    return {"badge": None, "recommended_qty": 1, "reason": "regular"}


def enrich_specials_with_advice(
    products: list[dict[str, Any]],
    meals_per_week: int = 4,
) -> list[dict[str, Any]]:
    """Add stockup_advice to each product dict in-place and return the list."""
    for p in products:
        p["stockup"] = stockup_advice(p, meals_per_week)
    return products
