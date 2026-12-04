"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { CART_CHANGED } from "@/hooks/useRecipesInCart";
import { MEMBER_CHANGED } from "@/lib/member";

/** Fired when the watchlist changes, so the Radar badge updates. */
export const FAVORITES_CHANGED = "kiwicart:favorites-changed";

export function notifyFavoritesChanged() {
  window.dispatchEvent(new Event(FAVORITES_CHANGED));
}

/** Numbers on the tab bar: items in the cart, watched items on special. */
export function useNavBadges(): { cart: number; radar: number } {
  const [cart, setCart] = useState(0);
  const [radar, setRadar] = useState(0);

  useEffect(() => {
    const loadCart = () =>
      api.getCart().then((c) => setCart((c as unknown[]).length)).catch(() => {});
    const loadRadar = () =>
      api.getRadarAlerts().then((r) => setRadar((r as { count: number }).count)).catch(() => {});
    loadCart();
    loadRadar();
    window.addEventListener(CART_CHANGED, loadCart);
    window.addEventListener(FAVORITES_CHANGED, loadRadar);
    // a new phone gets its household a moment after the page opens
    window.addEventListener(MEMBER_CHANGED, loadCart);
    window.addEventListener(MEMBER_CHANGED, loadRadar);
    const t = setInterval(loadRadar, 10 * 60 * 1000); // new specials arrive once a day
    return () => {
      window.removeEventListener(CART_CHANGED, loadCart);
      window.removeEventListener(FAVORITES_CHANGED, loadRadar);
      window.removeEventListener(MEMBER_CHANGED, loadCart);
      window.removeEventListener(MEMBER_CHANGED, loadRadar);
      clearInterval(t);
    };
  }, []);

  return { cart, radar };
}
