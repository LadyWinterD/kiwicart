"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import type { StorePrice } from "@/components/radar/DealCard";
import Icon from "@/components/ui/Icon";
import StorePriceList from "@/components/ui/StorePriceList";
import { api } from "@/lib/api";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";
import { FAVORITES_CHANGED, notifyFavoritesChanged } from "@/hooks/useNavBadges";

interface Fav {
  favorite_id: number;
  catalog_id: number | null;
  name: string;
  pack_size: string | null;
  image_url: string | null;
  prices: StorePrice[];
  cheapest_store_id: number | null;
  cheapest_price: number | null;
  cheapest_catalog_id: number | null;
  on_special: boolean;
}

async function addCheapest(f: Fav) {
  if (!f.cheapest_catalog_id || !f.cheapest_store_id) return false;
  await api.postCartAddDeal(f.cheapest_catalog_id, f.cheapest_store_id);
  return true;
}

function FavRow({ f, onUnheart }: { f: Fav; onUnheart: (id: number) => void }) {
  const [state, setState] = useState<"idle" | "adding" | "added">("idle");
  const add = async () => {
    setState("adding");
    try {
      if (await addCheapest(f)) {
        notifyCartChanged();
        setState("added");
      } else setState("idle");
    } catch {
      setState("idle");
    }
  };
  return (
    <li
      className={`rounded-2xl border bg-white p-2.5 ${
        f.on_special ? "border-[#ffdfc5] border-l-4 border-l-accent" : "border-line"
      }`}
    >
      <div className="flex items-center gap-2.5">
        <Link href={f.catalog_id ? `/product?id=${f.catalog_id}` : `/product?q=${encodeURIComponent(f.name)}`} className="flex min-w-0 flex-1 items-center gap-2.5">
          <span className="h-11 w-11 flex-none overflow-hidden rounded-lg bg-white">
            {f.image_url && (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={f.image_url} alt="" loading="lazy" className="h-full w-full object-contain" />
            )}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[13px] font-bold">{f.name}</span>
            <span className="block truncate text-[11px] text-muted">
              {f.pack_size}
              {f.on_special && <b className="ml-1 text-accent">· On special</b>}
            </span>
          </span>
        </Link>
        <button
          type="button"
          onClick={() => onUnheart(f.favorite_id)}
          aria-label={`Remove ${f.name} from favourites`}
          className="grid h-8 w-8 flex-none place-items-center rounded-full text-red-500 hover:bg-red-50"
        >
          <Icon name="heart" size={16} />
        </button>
        <button
          type="button"
          onClick={add}
          disabled={state !== "idle" || !f.cheapest_catalog_id}
          className="flex-none rounded-lg bg-brand px-2.5 py-2 text-[11px] font-extrabold text-white disabled:bg-brand-soft disabled:text-brand-dark"
        >
          {state === "added" ? "✓ On list" : state === "adding" ? "…" : "+ List"}
        </button>
      </div>
      <StorePriceList prices={f.prices} />
    </li>
  );
}

/** Favourites: the things you buy often, with today's price at each of your 3 stores. */
export default function FavouritesPage() {
  const [items, setItems] = useState<Fav[]>([]);
  const [loading, setLoading] = useState(true);
  const [addingAll, setAddingAll] = useState<"idle" | "adding" | "done">("idle");

  const load = useCallback(() => {
    api
      .getFavoritePrices()
      .then((r) => setItems((r as { items: Fav[] }).items))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
    window.addEventListener(FAVORITES_CHANGED, load);
    return () => window.removeEventListener(FAVORITES_CHANGED, load);
  }, [load]);

  const unheart = async (id: number) => {
    setItems((prev) => prev.filter((f) => f.favorite_id !== id));
    await api.deleteFavorite(id).catch(() => {});
    notifyFavoritesChanged();
  };

  const addAll = async () => {
    setAddingAll("adding");
    for (const f of items) await addCheapest(f).catch(() => false);
    notifyCartChanged();
    setAddingAll("done");
  };

  const special = items.filter((f) => f.on_special);
  const normal = items.filter((f) => !f.on_special);
  const total = items.reduce((s, f) => s + (f.cheapest_price ?? 0), 0);

  return (
    <div className="px-4 pb-4 pt-4">
      <header>
        <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">Favourites</p>
        <h1 className="text-xl font-extrabold leading-tight">Things you buy often</h1>
      </header>

      {loading ? (
        <p className="py-10 text-center text-sm text-muted">Loading…</p>
      ) : items.length === 0 ? (
        <div className="mt-4 rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
          <span className="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-brand-soft text-brand">
            <Icon name="heart" size={26} />
          </span>
          <p className="text-sm font-bold">No favourites yet</p>
          <p className="mx-auto mt-1 max-w-xs text-xs text-muted">
            Tap ♥ on things you buy often. They show up here with the price at each store.
          </p>
          <Link href="/" className="mt-3 inline-block rounded-xl bg-brand px-4 py-2 text-sm font-extrabold text-white">
            Browse the shop
          </Link>
        </div>
      ) : (
        <>
          <button
            type="button"
            onClick={addAll}
            disabled={addingAll !== "idle"}
            className="mt-3 flex w-full items-center justify-between rounded-2xl bg-brand px-4 py-3 text-white shadow-brand disabled:opacity-80"
          >
            <span className="text-[14px] font-extrabold">
              {addingAll === "done"
                ? "✓ All added to your list"
                : addingAll === "adding"
                  ? "Adding…"
                  : `+ Add all ${items.length} to list`}
            </span>
            <span className="text-sm font-bold tabular-nums">${total.toFixed(2)}</span>
          </button>

          {special.length > 0 && (
            <section className="mt-4">
              <h2 className="mb-1.5 text-[11px] font-extrabold uppercase tracking-[0.1em] text-accent">On special now</h2>
              <ul className="space-y-2">
                {special.map((f) => (
                  <FavRow key={f.favorite_id} f={f} onUnheart={unheart} />
                ))}
              </ul>
            </section>
          )}
          {normal.length > 0 && (
            <section className="mt-4">
              <h2 className="mb-1.5 text-[11px] font-extrabold uppercase tracking-[0.1em] text-muted">Normal price</h2>
              <ul className="space-y-2">
                {normal.map((f) => (
                  <FavRow key={f.favorite_id} f={f} onUnheart={unheart} />
                ))}
              </ul>
            </section>
          )}
          <p className="mt-3 text-center text-[11px] text-muted">+ List adds the cheapest store. Prices update daily.</p>
        </>
      )}
    </div>
  );
}
