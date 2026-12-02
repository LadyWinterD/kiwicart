"use client";

import Icon from "@/components/ui/Icon";
import Photo, { slotFor } from "@/components/ui/Photo";
import StoreBadge from "@/components/ui/StoreBadge";

const TAG_EMOJI: Record<string, string> = {
  kids: "👶",
  pets: "🐾",
  fitness: "💪",
  "plant-based": "🌱",
  "zero-cook": "🛋",
  general: "🛒",
};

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
  stockup?: {
    badge: string | null;
    recommended_qty: number;
    reason: string;
  };
  verified_price?: number;
  verified_by?: string;
}

interface Props {
  deal: Deal;
  hearted: boolean;
  onHeart: (deal: Deal) => void;
}

export default function DealCard({ deal, hearted, onHeart }: Props) {
  const displayPrice = deal.verified_price ?? deal.pack_price;
  const hasDiscount = !!deal.discount_pct && deal.discount_pct > 0;
  // Approximate the pre-discount price for the strike-through
  const wasPrice = hasDiscount ? displayPrice / (1 - deal.discount_pct! / 100) : null;

  return (
    <article className="flex flex-col overflow-hidden rounded-2xl border border-line bg-white shadow-card">
      <div className="relative h-28">
        <Photo slot={slotFor(deal.id)} className="h-full w-full" />
        {hasDiscount && (
          <span className="absolute bottom-2 left-2 rounded-md bg-accent px-2 py-1 text-[10px] font-extrabold text-white">
            -{deal.discount_pct}%
          </span>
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
        <StoreBadge store={deal.store_name} />
        <h3 className="mt-1.5 min-h-[36px] text-[13px] font-bold leading-snug">{deal.name}</h3>
        {deal.brand && <p className="text-[11px] text-muted">{deal.brand}</p>}

        <div className="mt-1 flex items-baseline gap-1.5 tabular-nums">
          <strong className="text-lg font-extrabold text-brand-dark">
            ${displayPrice.toFixed(2)}
          </strong>
          {wasPrice && (
            <s className="text-[11px] text-[#99a19c]">${wasPrice.toFixed(2)}</s>
          )}
        </div>
        <p className="text-[11px] text-muted">
          {[deal.pack_size, deal.unit_price ? `$${deal.unit_price.toFixed(2)}/100g` : null]
            .filter(Boolean)
            .join(" · ")}
          {deal.store_suburb ? ` · ${deal.store_suburb}` : ""}
        </p>

        {deal.verified_price && (
          <span className="mt-1.5 flex w-max items-center gap-1 rounded-md bg-brand-soft px-1.5 py-1 text-[10px] font-bold text-brand">
            Verified by neighbor <Icon name="check" size={10} />
          </span>
        )}

        {deal.stockup?.badge && (
          <p
            className={`mt-2 rounded-lg px-2 py-1.5 text-[11px] font-bold leading-snug ${
              deal.stockup.reason === "perishable"
                ? "bg-[#fff7dc] text-[#9a5a06]"
                : "bg-info-soft text-info"
            }`}
          >
            {deal.stockup.badge}
          </p>
        )}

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

        {hearted && (
          <p className="mt-auto pt-2 text-[11px] font-bold text-red-600">Saved to watchlist</p>
        )}
      </div>
    </article>
  );
}
