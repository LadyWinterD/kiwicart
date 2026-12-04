"use client";

import { useState, useCallback } from "react";
import { api } from "@/lib/api";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";

export interface CartProduct {
  id: number;
  product_id: number | null;
  recipe_id: number | null;
  quantity: number;
  store_id: number | null;
  checked: boolean;
  product_name: string;
  category: string;
  aisle: string;
  pack_size: string;
  pack_price: number;
  unit_price: number;
  is_special: boolean;
  discount_pct: number | null;
  shelf_life_days: number | null;
  is_freezable: boolean;
  lifestyle_tags: string[];
  store_name: string;
  suburb: string;
  image_url?: string | null;
  promo_note?: string | null;
  was_price?: number | null;
  /** family member who put it on the list */
  added_by?: string | null;
}

export interface Assignment {
  line_id: number;
  item: string;
  store_id: number;
  store_name: string;
  product_id: number;
  product_name: string;
  pack_size: string | null;
  price: number;
}

export type Strategy = "one_stop" | "split";

/** backend POST /cart/optimize and /cart/apply */
export interface OptimizeResult {
  item_count: number;
  stores: {
    store_id: number;
    store_name: string;
    total: number;
    /** what you pay if you pick this store (+ cheapest elsewhere for what it lacks) */
    total_if_chosen?: number;
    items_available: number;
    missing: string[];
  }[];
  one_stop: {
    store_id: number;
    store_name: string;
    total: number;
    items_available: number;
    missing: string[];
    assignments: Assignment[];
  } | null;
  split_basket: { total: number; store_count: number; assignments: Assignment[] } | null;
  /** ① each line's price at every store (keys are store ids) */
  compare?: {
    line_id: number;
    item: string;
    prices: Record<string, number>;
    cheapest_store_id: number;
    saving_vs_dearest: number;
    current_store_id: number;
    options: Record<string, { product_name: string; pack_size: string | null; price: number; image_url: string | null; product_id: number }>;
  }[];
  /** ③ lines the two options buy at different stores */
  changed?: { item: string; from_store: string; from_price: number; to_store: string; to_price: number; saving: number }[];
  extra_stores?: number;
  current: { strategy: Strategy | "custom"; total: number; store_id: number | null } | null;
  savings: { nzd: number; flat_whites: number; one_stop_is_cheaper: boolean } | null;
}

export function useCart() {
  const [items, setItems] = useState<CartProduct[]>([]);
  const [optimize, setOptimize] = useState<OptimizeResult | null>(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.getCart() as CartProduct[];
      setItems(data);
    } catch {
      // backend not running yet
    } finally {
      setLoading(false);
    }
  }, []);

  const addProduct = async (productId: number, storeId?: number) => {
    await api.postCartAdd({ product_id: productId, store_id: storeId });
    await refresh();
    notifyCartChanged();
  };

  const addRecipe = async (recipeId: number) => {
    await api.postCartAdd({ recipe_id: recipeId });
    await refresh();
    notifyCartChanged();
  };

  const remove = async (itemId: number) => {
    await api.deleteCartItem(itemId);
    setItems((prev) => prev.filter((i) => i.id !== itemId));
    notifyCartChanged();
  };

  const toggleCheck = async (itemId: number) => {
    await api.patchCartCheck(itemId);
    setItems((prev) =>
      prev.map((i) => (i.id === itemId ? { ...i, checked: !i.checked } : i))
    );
  };

  const runOptimize = useCallback(async () => {
    const result = await api.postCartOptimize() as OptimizeResult;
    setOptimize(result);
    return result;
  }, []);

  /** How many to buy (0 removes the line). */
  const setQuantity = async (itemId: number, quantity: number) => {
    setItems((prev) =>
      quantity <= 0 ? prev.filter((i) => i.id !== itemId) : prev.map((i) => (i.id === itemId ? { ...i, quantity } : i)),
    );
    await api.patchCartQuantity(itemId, quantity);
    notifyCartChanged();
  };

  /** Buy one line at another store. */
  const moveLine = async (itemId: number, storeId: number) => {
    const result = await api.postCartMoveLine(itemId, storeId) as OptimizeResult;
    setOptimize(result);
    await refresh();
    return result;
  };

  /** Move every cart line to the stores of the chosen option. */
  const applyStrategy = async (strategy: Strategy | "store", storeId?: number) => {
    const result = await api.postCartApply(strategy, storeId) as OptimizeResult;
    setOptimize(result);
    await refresh();
    return result;
  };

  const checkedCount = items.filter((i) => i.checked).length;
  const total = items.reduce((s, i) => s + (i.pack_price ?? 0), 0);

  return {
    items,
    optimize,
    loading,
    refresh,
    addProduct,
    addRecipe,
    remove,
    toggleCheck,
    runOptimize,
    applyStrategy,
    moveLine,
    setQuantity,
    checkedCount,
    total,
  };
}
