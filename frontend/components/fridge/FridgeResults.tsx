"use client";

import { useState } from "react";
import Link from "next/link";
import { FridgeItem } from "./CameraCapture";
import Icon from "@/components/ui/Icon";
import { api } from "@/lib/api";

export interface MissingIngredient {
  name: string;
  quantity?: string;
  on_special: boolean;
  store: string;
  special_price?: number | null;
}

/** A dish the AI made up from what is in the fridge (backend POST /fridge/recipes). */
export interface RecipeMatch {
  recipe_id: number;
  recipe_name: string;
  description?: string;
  prep_mins?: number;
  uses?: string[];
  steps?: string[];
  image_url?: string | null;
  image_kind?: "dish" | "ingredient" | null;
  image_credit?: string | null;
  image_link?: string | null;
  match_pct: number;
  mode: "zero_spend" | "one_item_topup" | "needs_shopping";
  missing_ingredients: MissingIngredient[];
  eat_order: number;
}

interface MatchResult {
  zero_spend: RecipeMatch[];
  one_item_topup: RecipeMatch[];
  needs_shopping: RecipeMatch[];
  fridge_item_count: number;
}

interface Props {
  items: FridgeItem[];
  onAddMissingToCart?: (missing: MissingIngredient[]) => Promise<boolean | void> | boolean | void;
  onForwardDeduct?: (fridgeItems: FridgeItem[]) => void;
  /** Hide the "items detected" card (the page shows its own editable list). */
  compact?: boolean;
}

function MatchCard({
  match,
  onAdd,
}: {
  match: RecipeMatch;
  onAdd?: (missing: MissingIngredient[]) => Promise<boolean | void> | boolean | void;
}) {
  const [open, setOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [added, setAdded] = useState(false);

  return (
    <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-card">
      <div className="relative h-36 bg-canvas">
        {match.image_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={match.image_url}
            alt={match.recipe_name}
            loading="lazy"
            className={`h-full w-full ${match.image_kind === "dish" ? "object-cover" : "object-contain p-3"}`}
          />
        ) : (
          <div className="grid h-full place-items-center text-5xl">🍳</div>
        )}
        <span
          className={`absolute right-2 top-2 rounded-full px-2 py-0.5 text-[11px] font-extrabold shadow ${
            match.match_pct >= 95
              ? "bg-brand-soft text-brand-dark"
              : match.match_pct >= 75
              ? "bg-[#fff7dc] text-[#9a5a06]"
              : "bg-gray-100 text-gray-600"
          }`}
        >
          {Math.round(match.match_pct)}%
        </span>
        {added && (
          <span className="absolute left-2 top-2 rounded-md bg-brand px-2 py-1 text-[10px] font-extrabold text-white shadow">
            ✓ In cart
          </span>
        )}
        {match.image_credit && (
          <a
            href={match.image_link ?? undefined}
            target="_blank"
            rel="noreferrer"
            className="absolute bottom-1 right-1.5 max-w-[70%] truncate rounded bg-black/45 px-1.5 py-0.5 text-[9px] text-white"
          >
            {match.image_credit}
          </a>
        )}
      </div>

      <div className="p-3">
      <div className="mb-1 flex items-start justify-between gap-2">
        <span className="text-[14px] font-extrabold leading-snug">{match.recipe_name}</span>
        {match.prep_mins ? (
          <span className="flex flex-none items-center gap-1 text-[11px] font-bold text-muted">
            <Icon name="clock" size={12} /> {match.prep_mins} min
          </span>
        ) : null}
      </div>
      {match.description && <p className="mb-2 text-[12px] text-muted">{match.description}</p>}

      {match.uses && match.uses.length > 0 && (
        <div className="mb-2">
          <p className="mb-1 text-[11px] text-muted">From your fridge:</p>
          <div className="flex flex-wrap gap-1">
            {match.uses.map((u) => (
              <span key={u} className="rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-bold text-brand-dark">
                ✓ {u}
              </span>
            ))}
          </div>
        </div>
      )}

      {match.missing_ingredients.length > 0 && (
        <div className="mb-2">
          <p className="mb-1 text-[11px] text-muted">Still need:</p>
          <div className="flex flex-wrap gap-1">
            {match.missing_ingredients.map((ing) => (
              <Link
                key={ing.name}
                href={`/product?${new URLSearchParams({ q: ing.name, need: ing.quantity ?? "" })}`}
                className={`rounded-full px-2 py-0.5 text-[11px] underline decoration-transparent hover:decoration-current ${
                  ing.on_special
                    ? "bg-brand-soft font-bold text-brand-dark"
                    : "bg-gray-100 font-medium text-gray-600"
                }`}
              >
                {ing.name}
                {ing.quantity && ` · ${ing.quantity}`}
                {ing.on_special && ` 🏷 ${ing.store}${ing.special_price ? ` $${ing.special_price.toFixed(2)}` : ""}`}
              </Link>
            ))}
          </div>
        </div>
      )}

      {match.eat_order === 1 && (
        <p className="mb-2 w-max rounded-md bg-accent-soft px-2 py-1 text-[11px] font-bold text-accent">
          🕐 Cook this first. Ingredients expire soon
        </p>
      )}

      {match.steps && match.steps.length > 0 && (
        <div className="mb-2">
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            className="text-xs font-extrabold text-brand"
          >
            {open ? "Hide steps ▲" : `How to cook (${match.steps.length} steps) ▼`}
          </button>
          {open && (
            <ol className="mt-1.5 list-decimal space-y-1 pl-5 text-[12px] leading-snug text-ink">
              {match.steps.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
          )}
        </div>
      )}

      {onAdd && match.missing_ingredients.length > 0 &&
        (added ? (
          <p className="flex w-full items-center justify-center gap-1 rounded-lg bg-brand-soft py-2 text-xs font-extrabold text-brand-dark">
            <Icon name="check" size={13} /> Added to cart
          </p>
        ) : (
          <button
            onClick={async () => {
              setAdding(true);
              try {
                if ((await onAdd(match.missing_ingredients)) !== false) setAdded(true);
              } finally {
                setAdding(false);
              }
            }}
            disabled={adding}
            className="flex w-full items-center justify-center gap-1 rounded-lg bg-brand py-2 text-xs font-extrabold text-white transition-opacity hover:opacity-90 disabled:opacity-60"
          >
            <Icon name="plus" size={13} /> {adding ? "Finding best prices…" : "Add missing to cart"}
          </button>
        ))}
      </div>
    </div>
  );
}

function GroupSection({
  title,
  emoji,
  color,
  matches,
  onAdd,
}: {
  title: string;
  emoji: string;
  color: string;
  matches: RecipeMatch[];
  onAdd?: (missing: MissingIngredient[]) => Promise<boolean | void> | boolean | void;
}) {
  if (matches.length === 0) return null;
  return (
    <div>
      <h4 className={`mb-2 text-[11px] font-extrabold uppercase tracking-wide ${color}`}>
        {emoji} {title} ({matches.length})
      </h4>
      <div className="space-y-2">
        {matches.map((m) => (
          <MatchCard key={m.recipe_id} match={m} onAdd={onAdd} />
        ))}
      </div>
    </div>
  );
}

export default function FridgeResults({ items, onAddMissingToCart, onForwardDeduct, compact = false }: Props) {
  const [view, setView] = useState<"detected" | "result">("detected");
  const [matches, setMatches] = useState<MatchResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editedItems, setEditedItems] = useState<FridgeItem[]>(items);

  const runMatch = async () => {
    setLoading(true);
    setError(null);
    try {
      // Dishes invented from these fridge items (no preset recipe list)
      const res = await fetch(`${process.env.NEXT_PUBLIC_API_URL ?? "/backend"}/fridge/recipes`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fridge_items: editedItems, count: 6 }),
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        throw new Error(e.detail ?? "Match failed");
      }
      const data: MatchResult = await res.json();
      setMatches(data);
      setView("result");
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  };

  // Save removals too, so the Recipes page uses the corrected fridge list
  const removeItem = (name: string) =>
    setEditedItems((prev) => {
      const next = prev.filter((i) => i.name !== name);
      api
        .putFridgeItems(next.map((i) => ({ name: i.name, quantity: i.estimated_quantity, shelf_life_days: i.shelf_life_days })))
        .catch(() => {});
      return next;
    });

  const nonStaples = editedItems.filter((i) => !i.is_staple);
  const staples = editedItems.filter((i) => i.is_staple);

  return (
    <div className="space-y-4">
      {/* Detected items panel */}
      {view === "detected" && (
        <>
          <div className={compact ? "hidden" : "rounded-2xl border border-line bg-white p-3.5 shadow-card"}>
            <div className="mb-2 flex items-center justify-between">
              <div>
                <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#89938c]">
                  Kiwi Vision AI
                </span>
                <h3 className="text-[15px] font-extrabold">
                  {editedItems.length} items detected
                </h3>
              </div>
              {onForwardDeduct && (
                <button
                  onClick={() => onForwardDeduct(editedItems)}
                  className="text-[11px] font-extrabold text-brand hover:underline"
                >
                  ← Remove from recipes
                </button>
              )}
            </div>

            <div className="mb-2 flex flex-wrap gap-1.5">
              {nonStaples.map((item) => (
                <span
                  key={item.name}
                  className="flex items-center gap-1.5 rounded-full border border-[#cfe8d7] bg-brand-soft py-1 pl-2.5 pr-1.5 text-xs font-bold text-brand-dark"
                >
                  <span
                    className={`h-2 w-2 flex-none rounded-full ${
                      item.shelf_life_days <= 2
                        ? "bg-red-500"
                        : item.shelf_life_days <= 5
                        ? "bg-amber-400"
                        : "bg-green-500"
                    }`}
                  />
                  {item.name}
                  {item.estimated_quantity && (
                    <span className="font-medium text-[#6b9a7a]">· {item.estimated_quantity}</span>
                  )}
                  <button
                    onClick={() => removeItem(item.name)}
                    aria-label={`Remove ${item.name}`}
                    className="ml-0.5 grid h-5 w-5 place-items-center rounded-full text-base leading-none text-[#6b9a7a] transition-colors hover:bg-white hover:text-red-500"
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>

            {staples.length > 0 && (
              <p className="text-[11px] text-muted">
                + {staples.length} staple{staples.length !== 1 ? "s" : ""} (sauces, butter…)
              </p>
            )}

            <div className="mt-2 flex gap-3 text-[11px] text-muted">
              <span className="flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-red-500" /> ≤2 days
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-amber-400" /> ≤5 days
              </span>
              <span className="flex items-center gap-1">
                <span className="h-2 w-2 rounded-full bg-green-500" /> &gt;5 days
              </span>
            </div>
          </div>

          <button
            onClick={runMatch}
            disabled={loading || editedItems.length === 0}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand py-3 text-sm font-extrabold text-white shadow-brand transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {loading ? (
              <>
                <span className="animate-spin">⏳</span>
                Cooking up ideas from your fridge…
              </>
            ) : (
              <>
                <Icon name="sparkles" size={17} />
                What can I make now?
              </>
            )}
          </button>
          {error && <p className="text-center text-xs font-semibold text-red-600">{error}</p>}
        </>
      )}

      {/* Match results */}
      {view === "result" && matches && (
        <div className="space-y-5">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-extrabold">Recipe matches</h3>
            <button
              onClick={() => setView("detected")}
              className="text-xs font-extrabold text-brand hover:underline"
            >
              ← Edit fridge items
            </button>
          </div>

          <GroupSection
            title="Zero-Spend Cook Now"
            emoji="✅"
            color="text-brand-dark"
            matches={matches.zero_spend}
            onAdd={onAddMissingToCart}
          />
          <GroupSection
            title="1-Item Special Top-Up"
            emoji="🏷"
            color="text-accent"
            matches={matches.one_item_topup}
            onAdd={onAddMissingToCart}
          />
          <GroupSection
            title="Needs Shopping"
            emoji="🛒"
            color="text-muted"
            matches={matches.needs_shopping}
            onAdd={onAddMissingToCart}
          />

          {matches.zero_spend.length === 0 &&
            matches.one_item_topup.length === 0 &&
            matches.needs_shopping.length === 0 && (
              <p className="py-6 text-center text-sm text-muted">
                No recipe matches found. Try scanning your fridge again.
              </p>
            )}
        </div>
      )}
    </div>
  );
}
