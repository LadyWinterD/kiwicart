"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

/** Fired whenever the cart changes, so every card can update its "in cart" state. */
export const CART_CHANGED = "kiwicart:cart-changed";

export function notifyCartChanged() {
  window.dispatchEvent(new Event(CART_CHANGED));
}

/** Set of recipe ids that already have ingredients in the cart (read from the real cart). */
export function useRecipesInCart(): Set<number> {
  const [ids, setIds] = useState<Set<number>>(new Set());

  useEffect(() => {
    const load = () =>
      api
        .getCart()
        .then((items) => {
          const s = new Set<number>();
          for (const i of items as { recipe_id: number | null }[]) if (i.recipe_id) s.add(i.recipe_id);
          setIds(s);
        })
        .catch(() => {});
    load();
    window.addEventListener(CART_CHANGED, load);
    return () => window.removeEventListener(CART_CHANGED, load);
  }, []);

  return ids;
}
