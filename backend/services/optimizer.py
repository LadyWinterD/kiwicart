"""
Price optimizer service.
Compares one-stop-shop vs split-basket for a given list of cart items.
All comparisons use unit_price ($/100g or $/100ml) for fairness.
"""
from __future__ import annotations
from typing import Any


def one_stop_cheapest(cart_products: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Given cart_products — each row contains the product variants across all
    stores — return the single store whose total pack_price is lowest.

    cart_products shape:
      [
        {
          "product_name": "Chicken Thighs",
          "variants": [
            {"store_id": 1, "store_name": "PAK'nSAVE Kilbirnie",
             "pack_price": 8.27, "unit_price": 0.828},
            ...
          ]
        },
        ...
      ]
    """
    # Collect all store ids
    store_totals: dict[int, dict] = {}

    for item in cart_products:
        for v in item.get("variants", []):
            sid = v["store_id"]
            if sid not in store_totals:
                store_totals[sid] = {
                    "store_id": sid,
                    "store_name": v["store_name"],
                    "total": 0.0,
                    "items_available": 0,
                }
            store_totals[sid]["total"] = round(
                store_totals[sid]["total"] + v["pack_price"], 2
            )
            store_totals[sid]["items_available"] += 1

    if not store_totals:
        return {"store_id": None, "store_name": "—", "total": 0.0}

    best = min(store_totals.values(), key=lambda s: s["total"])
    return best


def split_basket_optimal(cart_products: list[dict[str, Any]]) -> dict[str, Any]:
    """
    For each item, pick the cheapest store by unit_price.
    Returns per-item assignments and grand total.
    """
    assignments: list[dict] = []
    grand_total = 0.0

    for item in cart_products:
        variants = item.get("variants", [])
        if not variants:
            continue
        # Totals are sums of pack prices, so pick on pack price too; otherwise a
        # big cheap-per-100g pack "wins" and the split basket costs more.
        cheapest = min(variants, key=lambda v: (v["pack_price"], v["unit_price"]))
        assignments.append(
            {
                "product_name": item["product_name"],
                "store_id": cheapest["store_id"],
                "store_name": cheapest["store_name"],
                "pack_price": cheapest["pack_price"],
                "unit_price": cheapest["unit_price"],
            }
        )
        grand_total += cheapest["pack_price"]

    return {"assignments": assignments, "total": round(grand_total, 2)}


def compute_savings(one_stop_total: float, split_total: float) -> dict[str, Any]:
    savings_nzd = round(one_stop_total - split_total, 2)
    # 1 flat white ≈ NZD 6.00
    flat_whites = round(savings_nzd / 6.0, 1)
    return {
        "nzd": max(savings_nzd, 0.0),
        "flat_whites": max(flat_whites, 0.0),
        "one_stop_is_cheaper": one_stop_total <= split_total,
    }
