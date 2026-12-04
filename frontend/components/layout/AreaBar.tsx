"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useHousehold } from "@/hooks/useHousehold";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";
import StoreBadge from "@/components/ui/StoreBadge";
import { branchOf } from "@/components/ui/StorePriceList";
import { OPEN_LOCATION, STORES_CHANGED } from "@/components/layout/LocationPicker";

export interface AreaStore {
  id: number;
  name: string;
  store_name: string | null;
  suburb: string;
  address?: string | null;
  distance_km: number | null;
}

export const RADIUS_CHOICES = [2, 5, 10, 20];

/** After the suburb or distance changed: everything priced at the old stores reloads. */
export function areaChanged() {
  sessionStorage.removeItem("kiwicart_recipes_state");
  notifyCartChanged();
  window.dispatchEvent(new Event(STORES_CHANGED));
}

/** "Kilbirnie · 11 stores within 5 km": chains counted, distance to choose, tap for every store. */
export default function AreaBar({ stores }: { stores: AreaStore[] }) {
  const { household, updateHousehold } = useHousehold();
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const radius = household.radius_km ?? 5;

  const setRadius = async (km: number) => {
    setSaving(true);
    try {
      await api.putRadius(km);
      updateHousehold({ radius_km: km });
      areaChanged();
    } catch { /* backend down */ }
    setSaving(false);
  };

  if (!stores.length) return null;

  return (
    <div className="mt-2 rounded-xl border border-line bg-white px-2.5 py-2 text-[11px]">
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => window.dispatchEvent(new Event(OPEN_LOCATION))}
          className="flex-none font-extrabold text-ink"
        >
          📍 {household.suburb || "Your area"}
        </button>
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="min-w-0 flex-1 truncate text-left font-bold text-brand"
        >
          {stores.length} store{stores.length === 1 ? "" : "s"} {open ? "▲" : "›"}
        </button>
        <label className="flex flex-none items-center gap-1 font-bold text-muted">
          within
          <select
            value={radius}
            disabled={saving}
            onChange={(e) => setRadius(Number(e.target.value))}
            aria-label="Distance from your suburb"
            className="rounded-lg border border-line bg-white px-1.5 py-0.5 text-[11px] font-extrabold text-ink"
          >
            {RADIUS_CHOICES.map((k) => (
              <option key={k} value={k}>
                {k} km
              </option>
            ))}
          </select>
        </label>
      </div>
      {open && (
        <ul className="mt-2 divide-y divide-line border-t border-line">
          {stores.map((s) => (
            <li key={s.id} className="flex items-center gap-2 py-1.5">
              <StoreBadge store={s.store_name ?? s.name} />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-bold">{branchOf(s.store_name ?? s.suburb)}</span>
                {s.address && <span className="block truncate text-[10px] text-muted">{s.address}</span>}
              </span>
              {s.distance_km != null && <span className="flex-none font-bold tabular-nums text-muted">{s.distance_km} km</span>}
            </li>
          ))}
        </ul>
      )}
      {saving && <p className="mt-1 text-[10px] text-muted">Finding stores…</p>}
    </div>
  );
}
