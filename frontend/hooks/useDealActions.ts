"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Deal } from "@/components/radar/DealCard";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";
import { FAVORITES_CHANGED, notifyFavoritesChanged } from "@/hooks/useNavBadges";

interface Favorite {
  id: number;
  ref_id: number | null;
  name: string;
}

/** ♥ (watchlist) and + Cart for deal cards, shared by Shop and Radar. No login needed. */
export function useDealActions() {
  const [favs, setFavs] = useState<Favorite[]>([]);

  const load = useCallback(() => {
    api.getFavorites().then((f) => setFavs(f as Favorite[])).catch(() => {});
  }, []);

  useEffect(() => {
    load();
    window.addEventListener(FAVORITES_CHANGED, load);
    return () => window.removeEventListener(FAVORITES_CHANGED, load);
  }, [load]);

  const isHearted = (d: Deal) => favs.some((f) => f.ref_id === d.id || f.name.toLowerCase() === d.name.toLowerCase());

  const toggleHeart = async (d: Deal) => {
    const fav = favs.find((f) => f.ref_id === d.id || f.name.toLowerCase() === d.name.toLowerCase());
    try {
      if (fav) await api.deleteFavorite(fav.id);
      else await api.postFavorite({ type: "item", ref_id: d.id, name: d.name });
    } catch { /* backend down */ }
    notifyFavoritesChanged();
  };

  const addToCart = async (d: Deal) => {
    if (!d.store_id) return false;
    try {
      await api.postCartAddDeal(d.id, d.store_id);
      notifyCartChanged();
      return true;
    } catch {
      return false;
    }
  };

  return { isHearted, toggleHeart, addToCart };
}
