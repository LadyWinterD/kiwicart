"use client";

import Icon from "@/components/ui/Icon";
import Photo, { slotFor } from "@/components/ui/Photo";

const TAG_EMOJI: Record<string, string> = {
  kids: "👶",
  pets: "🐾",
  fitness: "💪",
  "plant-based": "🌱",
  "zero-cook": "🛋️",
};

export interface Recipe {
  id: number;
  name: string;
  description?: string;
  prep_mins?: number;
  servings: number;
  tags: string[];
  estimated_cost?: number | null;
  specials_match_count?: number;
  ingredients?: { ingredient_name: string; is_staple: number }[];
}

interface Props {
  recipe: Recipe;
  selected: boolean;
  onToggle: (id: number) => void;
  onAddToCart: (id: number) => void;
  hearted?: boolean;
  onHeart?: (recipe: Recipe) => void;
}

export default function MenuCard({ recipe, selected, onToggle, onAddToCart, hearted, onHeart }: Props) {
  const specials = recipe.specials_match_count ?? 0;

  return (
    <article
      className={`flex flex-col overflow-hidden rounded-2xl border bg-white shadow-card transition-colors ${
        selected ? "border-brand" : "border-line"
      }`}
    >
      <div className="relative">
        <Photo slot={slotFor(recipe.id)} className="h-28 w-full" />
        {specials > 0 && (
          <span className="absolute bottom-2 left-2 rounded-md bg-accent px-2 py-1 text-[10px] font-extrabold uppercase text-white">
            {specials} {specials === 1 ? "special" : "specials"}
          </span>
        )}
        {onHeart && (
          <button
            type="button"
            aria-label={hearted ? `Remove ${recipe.name} from watchlist` : `Save ${recipe.name}`}
            onClick={() => onHeart(recipe)}
            className={`absolute right-2 top-2 grid h-8 w-8 place-items-center rounded-full border border-white/80 bg-white/90 shadow-[0_2px_7px_rgba(20,40,26,0.12)] transition-colors ${
              hearted ? "text-red-600" : "text-[#78817b] hover:text-red-500"
            }`}
          >
            <Icon name="heart" size={16} filled={!!hearted} />
          </button>
        )}
      </div>

      <div className="flex flex-1 flex-col p-3">
        <h3 className="min-h-[36px] text-[13px] font-bold leading-snug">{recipe.name}</h3>

        <div className="mt-1.5 flex items-center justify-between text-[11px] text-muted">
          <span className="flex items-center gap-1">
            <Icon name="clock" size={13} />
            {recipe.prep_mins ? `${recipe.prep_mins} mins` : `${recipe.servings} servings`}
          </span>
          {recipe.estimated_cost ? (
            <strong className="tabular-nums text-brand">Est. ${recipe.estimated_cost.toFixed(2)}</strong>
          ) : null}
        </div>

        {recipe.tags.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {recipe.tags.slice(0, 3).map((tag) => (
              <span
                key={tag}
                className="rounded-full bg-brand-soft px-1.5 py-0.5 text-[10px] font-semibold text-brand-dark"
              >
                {TAG_EMOJI[tag] ?? ""} {tag}
              </span>
            ))}
          </div>
        )}

        <div className="mt-auto space-y-1.5 pt-3">
          <button
            type="button"
            aria-pressed={selected}
            onClick={() => onToggle(recipe.id)}
            className={`flex w-full items-center justify-center gap-1 rounded-lg border py-2 text-[11px] font-extrabold transition-colors ${
              selected
                ? "border-brand bg-brand text-white"
                : "border-[#cfe8d7] bg-[#f6fcf8] text-brand hover:bg-brand-soft"
            }`}
          >
            {selected ? (
              <>
                <Icon name="check" size={14} /> Selected
              </>
            ) : (
              <>
                <Icon name="plus" size={14} /> Select
              </>
            )}
          </button>
          {selected && (
            <button
              type="button"
              onClick={() => onAddToCart(recipe.id)}
              className="w-full rounded-lg bg-brand-dark py-2 text-[11px] font-extrabold text-white transition-opacity hover:opacity-90"
            >
              + Add ingredients to cart
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
