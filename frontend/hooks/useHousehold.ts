"use client";
import { useState, useEffect } from "react";

export type LifestyleTag =
  | "kids"
  | "pets"
  | "fitness"
  | "plant-based"
  | "zero-cook";

export interface Household {
  suburb: string;
  city: string;
  loyalty_enabled: boolean;
  lifestyle_tags: LifestyleTag[];
  meals_per_week: number;
  servings: number;
}

const DEFAULT_HOUSEHOLD: Household = {
  suburb: "",
  city: "",
  loyalty_enabled: true,
  lifestyle_tags: [],
  meals_per_week: 4,
  servings: 2,
};

const STORAGE_KEY = "kiwicart_household";
// Lets every component using this hook see updates made elsewhere (e.g. the profile sheet)
const SYNC_EVENT = "kiwicart:household";

function readStored(): Household | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Household) : null;
  } catch {
    return null;
  }
}

export function useHousehold() {
  const [household, setHousehold] = useState<Household>(DEFAULT_HOUSEHOLD);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    const stored = readStored();
    if (stored) setHousehold(stored);
    setLoaded(true);

    const onSync = () => {
      const latest = readStored();
      if (latest) setHousehold(latest);
    };
    window.addEventListener(SYNC_EVENT, onSync);
    return () => window.removeEventListener(SYNC_EVENT, onSync);
  }, []);

  const updateHousehold = (updates: Partial<Household>) => {
    const next = { ...household, ...updates };
    setHousehold(next);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    window.dispatchEvent(new Event(SYNC_EVENT));
    // Sync to backend (fire-and-forget)
    fetch(`${process.env.NEXT_PUBLIC_API_URL ?? "/backend"}/household`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(next),
    }).catch(() => {});
  };

  const isEmpty =
    loaded && !household.suburb && !household.city;

  return { household, updateHousehold, loaded, isEmpty };
}
