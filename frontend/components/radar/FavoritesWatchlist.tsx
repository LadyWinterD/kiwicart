"use client";

import { useState, useEffect } from "react";
import { api } from "@/lib/api";
import Icon from "@/components/ui/Icon";

interface Favorite {
  id: number;
  type: "recipe" | "item";
  name: string;
  email_alert: number;
  created_at: string;
}

interface FavoriteMatch {
  favorite_id: number;
  favorite_name: string;
  type: string;
  deal: {
    name: string;
    store_name: string;
    pack_price: number;
    discount_pct: number;
    pack_size?: string;
  };
}

interface Props {
  onSimulateAlert?: () => void;
  simulatingAlert?: boolean;
}

export default function FavoritesWatchlist({ onSimulateAlert, simulatingAlert = false }: Props) {
  const [favorites, setFavorites] = useState<Favorite[]>([]);
  const [matches, setMatches] = useState<FavoriteMatch[]>([]);

  useEffect(() => {
    api.getFavorites().then((data) => setFavorites(data as Favorite[])).catch(() => {});
    fetch("/api/favorites/matches")
      .then((r) => r.json())
      .then((d) => setMatches(d.matches ?? []))
      .catch(() => {});
  }, []);

  const removeFavorite = async (id: number) => {
    await api.deleteFavorite(id).catch(() => {});
    setFavorites((prev) => prev.filter((f) => f.id !== id));
  };

  if (favorites.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
        <span className="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-brand-soft text-brand">
          <Icon name="heart" size={26} />
        </span>
        <p className="text-sm font-bold">No saved deals yet</p>
        <p className="mt-1 text-xs text-muted">
          Heart a deal or recipe to watch for specials.
        </p>
      </div>
    );
  }

  const matchedIds = new Set(matches.map((m) => m.favorite_id));

  return (
    <div className="space-y-3">
      {/* Active matches banner */}
      {matches.length > 0 && (
        <article className="rounded-2xl border border-[#ffdfc5] border-l-4 border-l-accent bg-accent-soft p-3">
          <span className="text-[10px] font-extrabold uppercase tracking-wider text-accent">
            Watchlist match
          </span>
          <h2 className="mt-0.5 text-sm font-extrabold">
            🎉 {matches.length} saved item{matches.length !== 1 ? "s" : ""} on special today!
          </h2>
          <div className="mt-1.5 space-y-0.5">
            {matches.map((m) => (
              <div key={m.favorite_id} className="flex justify-between gap-2 text-xs text-[#8f6952]">
                <span className="min-w-0 truncate">
                  {m.deal.name} at {m.deal.store_name}
                </span>
                <span className="flex-none font-extrabold tabular-nums">
                  ${m.deal.pack_price.toFixed(2)} (-{m.deal.discount_pct}%)
                </span>
              </div>
            ))}
          </div>
        </article>
      )}

      {/* Favorite list */}
      {favorites.map((fav) => (
        <div
          key={fav.id}
          className="flex items-center gap-3 rounded-2xl border border-line bg-white px-3 py-2.5 shadow-card"
        >
          <span className="grid h-9 w-9 flex-none place-items-center rounded-xl bg-brand-soft text-base">
            {fav.type === "recipe" ? "🍽" : "🛒"}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[13px] font-bold">{fav.name}</p>
            <p className="text-[11px] capitalize text-muted">{fav.type}</p>
          </div>
          {matchedIds.has(fav.id) && (
            <span className="flex-none rounded-full bg-accent px-2 py-0.5 text-[10px] font-extrabold text-white">
              On special
            </span>
          )}
          {fav.email_alert === 1 && (
            <span className="flex-none text-info" title="Email alerts on">
              <Icon name="bell" size={15} />
            </span>
          )}
          <button
            onClick={() => removeFavorite(fav.id)}
            aria-label={`Remove ${fav.name}`}
            className="flex-none text-lg leading-none text-[#c3cbc6] transition-colors hover:text-red-500"
          >
            ×
          </button>
        </div>
      ))}

      {/* Simulate alert button (demo only, shown when a handler is passed) */}
      {onSimulateAlert && (
      <button
        onClick={onSimulateAlert}
        disabled={simulatingAlert}
        className="flex w-full items-center justify-center gap-2 rounded-xl border border-[#fed7aa] bg-accent-soft py-2.5 text-xs font-extrabold text-accent transition-opacity hover:opacity-90 disabled:opacity-50"
      >
        {simulatingAlert ? (
          <>
            <span className="animate-spin">⏳</span> Simulating…
          </>
        ) : (
          <>
            <Icon name="bell" size={15} /> Simulate Tomorrow&apos;s Deal Alert
          </>
        )}
      </button>
      )}
    </div>
  );
}
