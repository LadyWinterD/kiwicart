"use client";

import { useState } from "react";
import Link from "next/link";
import Icon from "@/components/ui/Icon";
import Photo, { slotFor } from "@/components/ui/Photo";
import StoreBadge from "@/components/ui/StoreBadge";
import StorePriceList, { branchOf } from "@/components/ui/StorePriceList";

const TAG_EMOJI: Record<string, string> = {
  kids: "👶",
  pets: "🐾",
  fitness: "💪",
  "plant-based": "🌱",
  "zero-cook": "🛋",
  general: "🛒",
};

export interface StorePrice {
  store_id: number;
  store_name: string;
  catalog_id: number | null;
  product_name: string | null;
  pack_size: string | null;
  price: number | null;
  was_price: number | null;
  promo_note: string | null;
  on_special: boolean;
  cheapest: boolean;
  address?: string | null;
  distance_km?: number | null;
}

export interface Deal {
  id: number;
  name: string;
  brand?: string;
  category?: string;
  aisle?: string;
  pack_size?: string;
  pack_price: number;
  unit_price?: number;
  discount_pct?: number;
  special_ends?: string;
  shelf_life_days?: number;
  is_freezable: boolean;
  lifestyle_tags: string[];
  store_name: string;
  store_suburb?: string;
  is_special?: boolean;
  stockup?: {
    badge: string | null;
    recommended_qty: number;
    reason: string;
  };
  verified_price?: number;
  verified_by?: string;
  store_id?: number;
  /** this product's price at each of your stores (price null = not sold there) */
  prices?: StorePrice[];
  // live prices (services/live_prices.py)
  source?: "seed" | "live";
  was_price?: number | null;
  promo_note?: string | null;
  image_url?: string | null;
  unit_label?: string | null;
}

interface Props {
  deal: Deal;
  hearted: boolean;
  onHeart: (deal: Deal) => void;
  /** Shows a "+ Cart" button; resolve true when it was added. */
  onAddToCart?: (deal: Deal) => Promise<boolean>;
  inCart?: boolean;
}

export default function DealCard({ deal, hearted, onHeart, onAddToCart, inCart = false }: Props) {
  const [adding, setAdding] = useState(false);
  const [added, setAdded] = useState(inCart);
  const [open, setOpen] = useState(false); // phone row: every store shown
  // every store in your area with its price; the big price is the cheapest of them
  const storePrices = [...(deal.prices ?? [])].sort((a, b) => (a.price ?? 1e9) - (b.price ?? 1e9));
  const cheapest = storePrices.find((p) => p.price != null);
  const displayPrice = cheapest?.price ?? deal.verified_price ?? deal.pack_price;
  // Real "was" price from the store when we have it; sample data only has a %
  const wasPrice = cheapest
    ? cheapest.was_price
    : deal.was_price ??
      (deal.discount_pct && deal.source !== "live" ? displayPrice / (1 - deal.discount_pct / 100) : null);
  // the % off belongs to the price shown (the cheapest store's), not to a deal somewhere else
  const discount = cheapest
    ? cheapest.on_special && cheapest.was_price && cheapest.price
      ? Math.round(((cheapest.was_price - cheapest.price) / cheapest.was_price) * 100)
      : 0
    : Math.round(deal.discount_pct ?? 0);
  const promoNote = cheapest ? cheapest.promo_note : deal.promo_note;
  const onSpecial = cheapest ? cheapest.on_special : !!deal.is_special;

  const add = async () => {
    if (!onAddToCart) return;
    setAdding(true);
    try {
      // the store shown as cheapest (its own version of the product)
      const pick =
        cheapest && cheapest.catalog_id
          ? { ...deal, id: cheapest.catalog_id, store_id: cheapest.store_id, store_name: cheapest.store_name }
          : deal;
      if (await onAddToCart(pick)) setAdded(true);
    } finally {
      setAdding(false);
    }
  };

  // Phone: one product per row (picture, cheapest price and store, + List).
  // "Compare N stores" opens every store in your area with its price, address and distance.
  const priced = storePrices.filter((p) => p.price != null);
  const pricedCount = priced.length;
  const dearest = priced.length ? priced[priced.length - 1].price! : displayPrice;
  const row = (
    <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-card sm:hidden">
      <div className="flex items-center gap-2.5 p-2.5">
        <Link href={`/product?id=${deal.id}`} aria-label={`Open ${deal.name}`} className="relative h-16 w-16 flex-none">
          {deal.image_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={deal.image_url} alt="" loading="lazy" className="h-full w-full rounded-lg bg-white object-contain" />
          ) : (
            <Photo slot={slotFor(deal.id)} className="h-full w-full rounded-lg" />
          )}
          {hearted && <span className="absolute -right-1 -top-1 text-[13px] text-red-500">♥</span>}
        </Link>
        <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="min-w-0 flex-1 text-left">
          <span className="block truncate text-[13px] font-bold leading-tight">{deal.name}</span>
          <span className="mt-0.5 flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
            <strong className="text-[17px] font-extrabold tabular-nums text-brand-dark">${displayPrice.toFixed(2)}</strong>
            {cheapest && (
              <span className="flex items-center gap-1">
                <StoreBadge store={cheapest.store_name} />
                <span className="text-[11px] font-bold text-muted">
                  {branchOf(cheapest.store_name)}
                  {cheapest.distance_km != null && ` · ${cheapest.distance_km} km`}
                </span>
              </span>
            )}
            {discount > 0 ? (
              <span className="text-[11px] font-extrabold text-accent">🏷 -{discount}%</span>
            ) : (
              onSpecial && <span className="text-[11px] font-extrabold text-accent">🏷 Special</span>
            )}
          </span>
          <span className="block truncate text-[11px] text-muted">
            {[deal.pack_size, promoNote].filter(Boolean).join(" · ")}
          </span>
          {pricedCount > 1 && (
            <span className="block truncate text-[11px] font-bold text-brand">
              Compare {pricedCount} stores
              <span className="font-semibold text-muted">
                {" "}· ${displayPrice.toFixed(2)}–${dearest.toFixed(2)}
              </span>{" "}
              {open ? "▲" : "›"}
            </span>
          )}
        </button>
        {onAddToCart && (
          <button
            type="button"
            onClick={add}
            disabled={adding || added}
            className="flex-none rounded-xl bg-brand px-3 py-2.5 text-[12px] font-extrabold text-white disabled:bg-brand-soft disabled:text-brand-dark"
          >
            {added ? "✓" : adding ? "…" : "+ List"}
          </button>
        )}
      </div>
      {open && (
        <div className="border-t border-line px-2.5 pb-2.5">
          <StorePriceList prices={storePrices} expanded />
          <button
            type="button"
            onClick={() => onHeart(deal)}
            className={`mt-2 text-[11px] font-extrabold ${hearted ? "text-red-600" : "text-muted"}`}
          >
            {hearted ? "♥ In favourites (tap to remove)" : "♡ Add to favourites"}
          </button>
        </div>
      )}
    </div>
  );

  return (
    <>
    {row}
    <article className="hidden flex-col overflow-hidden rounded-2xl border border-line bg-white shadow-card sm:flex">
      <div className="relative h-28">
        <Link href={`/product?id=${deal.id}`} aria-label={`Open ${deal.name}`} className="block h-full w-full">
          {deal.image_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={deal.image_url}
              alt={deal.name}
              loading="lazy"
              className="h-full w-full bg-white object-contain p-2"
            />
          ) : (
            <Photo slot={slotFor(deal.id)} className="h-full w-full" />
          )}
        </Link>
        {discount > 0 ? (
          <span className="absolute bottom-2 left-2 rounded-md bg-accent px-2 py-1 text-[10px] font-extrabold text-white">
            -{discount}%
          </span>
        ) : (
          // a deal only when the price shown (the cheapest store's) really is one
          (cheapest ? cheapest.on_special : deal.is_special) && (
            <span className="absolute bottom-2 left-2 rounded-md bg-accent px-2 py-1 text-[10px] font-extrabold text-white">
              Special
            </span>
          )
        )}
        <button
          type="button"
          onClick={() => onHeart(deal)}
          aria-label={hearted ? `Remove ${deal.name} from watchlist` : `Save ${deal.name}`}
          aria-pressed={hearted}
          className={`absolute right-2 top-2 grid h-8 w-8 place-items-center rounded-full border border-white/80 bg-white/90 shadow-[0_2px_7px_rgba(20,40,26,0.12)] transition-colors ${
            hearted ? "text-red-600" : "text-[#78817b] hover:text-red-500"
          }`}
        >
          <Icon name="heart" size={16} filled={hearted} />
        </button>
      </div>

      <div className="flex flex-1 flex-col p-3">
        {storePrices.length === 0 && <StoreBadge store={deal.store_name} />}
        <Link href={`/product?id=${deal.id}`} className={storePrices.length ? "hover:underline" : "mt-1.5 hover:underline"}>
          <h3 className="min-h-[36px] text-[13px] font-bold leading-snug">{deal.name}</h3>
        </Link>
        {deal.brand && <p className="text-[11px] text-muted">{deal.brand}</p>}

        <div className="mt-1 flex items-baseline gap-1.5 tabular-nums">
          <strong className="text-lg font-extrabold text-brand-dark">
            ${displayPrice.toFixed(2)}
          </strong>
          {wasPrice && (
            <s className="text-[11px] text-[#99a19c]">${wasPrice.toFixed(2)}</s>
          )}
        </div>
        {promoNote && <p className="text-[11px] font-bold text-accent">{promoNote}</p>}
        <p className="text-[11px] text-muted">
          {[
            deal.pack_size,
            deal.unit_price && (deal.source !== "live" || deal.unit_label)
              ? `$${deal.unit_price.toFixed(2)}/${deal.unit_label ?? "100g"}`
              : null,
          ]
            .filter(Boolean)
            .join(" · ")}
          {!storePrices.length && deal.store_suburb ? ` · ${deal.store_suburb}` : ""}
        </p>

        {deal.verified_price && (
          <span className="mt-1.5 flex w-max items-center gap-1 rounded-md bg-brand-soft px-1.5 py-1 text-[10px] font-bold text-brand">
            Verified by neighbor <Icon name="check" size={10} />
          </span>
        )}

        {/* The same product at every store in your area: best per chain, "+ N more" for all */}
        <StorePriceList prices={storePrices} />

        {deal.lifestyle_tags.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {deal.lifestyle_tags.map((tag) => (
              <span
                key={tag}
                className="rounded-full bg-brand-soft px-1.5 py-0.5 text-[10px] font-semibold text-brand-dark"
              >
                {TAG_EMOJI[tag] ?? ""} {tag}
              </span>
            ))}
          </div>
        )}

        <div className="mt-auto space-y-1 pt-2">
          {hearted && <p className="text-[11px] font-bold text-red-600">♥ On your watchlist</p>}
          {onAddToCart &&
            (added ? (
              <p className="flex items-center justify-center gap-1 rounded-lg bg-brand-soft py-2 text-[11px] font-extrabold text-brand-dark">
                <Icon name="check" size={12} /> On list
              </p>
            ) : (
              <button
                type="button"
                disabled={adding}
                onClick={add}
                className="flex w-full items-center justify-center gap-1 rounded-lg bg-brand py-2 text-[11px] font-extrabold text-white disabled:opacity-60"
              >
                <Icon name="plus" size={12} /> {adding ? "Adding…" : "List"}
              </button>
            ))}
        </div>
      </div>
    </article>
    </>
  );
}
