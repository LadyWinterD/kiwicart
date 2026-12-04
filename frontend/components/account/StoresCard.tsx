"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useHousehold } from "@/hooks/useHousehold";
import StoreBadge from "@/components/ui/StoreBadge";
import { branchOf } from "@/components/ui/StorePriceList";
import { OPEN_LOCATION, STORES_CHANGED } from "@/components/layout/LocationPicker";
import { RADIUS_CHOICES, areaChanged } from "@/components/layout/AreaBar";

interface Store {
  id: number;
  store_name: string | null;
  name: string;
  suburb: string;
  address: string | null;
  distance_km: number | null;
  picked: boolean;
}

/** My stores: every store in your area; tick the ones you go to. Only those show on every page. */
export default function StoresCard({ suburb }: { suburb: string }) {
  const { household, updateHousehold } = useHousehold();
  const [stores, setStores] = useState<Store[]>([]);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const load = useCallback(() => {
    api.getAreaStores().then((s) => setStores(s as Store[])).catch(() => {});
  }, []);
  useEffect(() => {
    load();
    window.addEventListener(STORES_CHANGED, load);
    return () => window.removeEventListener(STORES_CHANGED, load);
  }, [load]);

  const picked = stores.filter((s) => s.picked);

  const toggle = async (id: number) => {
    const next = stores.map((s) => (s.id === id ? { ...s, picked: !s.picked } : s));
    const ids = next.filter((s) => s.picked).map((s) => s.id);
    if (!ids.length) {
      setMsg("Keep at least one store.");
      return;
    }
    setMsg(null);
    setStores(next);
    setSaving(true);
    try {
      await api.putPickedStores(ids);
      areaChanged();
    } catch {
      setMsg("Couldn't save. Try again.");
      load();
    } finally {
      setSaving(false);
    }
  };

  const setRadius = async (km: number) => {
    setSaving(true);
    try {
      await api.putRadius(km);
      updateHousehold({ radius_km: km });
      areaChanged();
    } catch { /* backend down */ }
    setSaving(false);
  };

  return (
    <section className="rounded-2xl border border-line bg-white p-4 shadow-card">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div>
          <h2 className="text-[15px] font-extrabold">My stores</h2>
          <p className="text-xs text-muted">
            {suburb ? `Near ${suburb}` : "Pick your suburb"} · using {picked.length} of {stores.length}
          </p>
        </div>
        <button
          type="button"
          onClick={() => window.dispatchEvent(new Event(OPEN_LOCATION))}
          className="rounded-xl border border-line px-3 py-1.5 text-xs font-extrabold text-brand"
        >
          📍 Change suburb
        </button>
      </div>

      <label className="mb-2 flex items-center gap-2 text-xs font-bold text-muted">
        Stores within
        <select
          value={household.radius_km ?? 5}
          disabled={saving}
          onChange={(e) => setRadius(Number(e.target.value))}
          className="rounded-lg border border-line bg-white px-2 py-1 text-xs font-extrabold text-ink"
        >
          {RADIUS_CHOICES.map((k) => (
            <option key={k} value={k}>
              {k} km
            </option>
          ))}
        </select>
      </label>

      <ul className="divide-y divide-line">
        {stores.map((s) => (
          <li key={s.id}>
            <button
              type="button"
              role="checkbox"
              aria-checked={s.picked}
              disabled={saving}
              onClick={() => toggle(s.id)}
              className="flex w-full items-center gap-2.5 py-2 text-left"
            >
              <span
                className={`grid h-5 w-5 flex-none place-items-center rounded-md border-[1.5px] text-[12px] font-extrabold ${
                  s.picked ? "border-brand bg-brand text-white" : "border-[#99b7a2] bg-white"
                }`}
              >
                {s.picked && "✓"}
              </span>
              <StoreBadge store={s.store_name ?? s.name} />
              <span className={`min-w-0 flex-1 ${s.picked ? "" : "opacity-50"}`}>
                <span className="block truncate text-[13px] font-bold">{branchOf(s.store_name ?? s.suburb) || s.suburb}</span>
                {s.address && <span className="block truncate text-[11px] text-muted">{s.address}</span>}
              </span>
              {s.distance_km != null && (
                <span className="flex-none text-[11px] font-bold tabular-nums text-muted">{s.distance_km.toFixed(1)} km</span>
              )}
            </button>
          </li>
        ))}
      </ul>
      {msg && <p className="mt-1 text-xs font-bold text-red-600">{msg}</p>}
      <p className="mt-2 text-[11px] text-muted">
        Tick the stores you go to. Search, specials, favourites and your shopping list only use those.
        Your family shares the same stores.
      </p>
    </section>
  );
}
