"use client";

import { useState, useCallback } from "react";
import { api } from "@/lib/api";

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
}

export interface OptimizeResult {
  one_stop: { store_id: number; store_name: string; total: number; items_available: number } | null;
  split_basket: {
    assignments: { product_name: string; store_id: number; store_name: string; pack_price: number; unit_price: number }[];
    total: number;
  } | null;
  savings: { nzd: number; flat_whites: number; one_stop_is_cheaper: boolean } | null;
  item_count: number;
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
  };

  const addRecipe = async (recipeId: number) => {
    await api.postCartAdd({ recipe_id: recipeId });
    await refresh();
  };

  const remove = async (itemId: number) => {
    await api.deleteCartItem(itemId);
    setItems((prev) => prev.filter((i) => i.id !== itemId));
  };

  const toggleCheck = async (itemId: number) => {
    await api.patchCartCheck(itemId);
    setItems((prev) =>
      prev.map((i) => (i.id === itemId ? { ...i, checked: !i.checked } : i))
    );
  };

  const runOptimize = async () => {
    const result = await api.postCartOptimize() as OptimizeResult;
    setOptimize(result);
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
    checkedCount,
    total,
  };
}
