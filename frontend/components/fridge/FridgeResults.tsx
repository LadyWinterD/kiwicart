"use client";

import { useState } from "react";
import { FridgeItem } from "./CameraCapture";
import Icon from "@/components/ui/Icon";

interface MissingIngredient {
  name: string;
  on_special: boolean;
  store: string;
}

export interface RecipeMatch {
  recipe_id: number;
  recipe_name: string;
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
  onAddMissingToCart?: (recipeId: number) => void;
  onForwardDeduct?: (fridgeItems: FridgeItem[]) => void;
}

function MatchCard({
  match,
  onAdd,
}: {
  match: RecipeMatch;
  onAdd?: (id: number) => void;
}) {
  return (
    <div className="rounded-2xl border border-line bg-white p-3 shadow-card">
      <div className="mb-1 flex items-start justify-between gap-2">
        <span className="text-[13px] font-bold leading-snug">{match.recipe_name}</span>
        <span
          className={`flex-none rounded-full px-2 py-0.5 text-[11px] font-extrabold ${
            match.match_pct >= 95
              ? "bg-brand-soft text-brand-dark"
              : match.match_pct >= 75
              ? "bg-[#fff7dc] text-[#9a5a06]"
              : "bg-gray-100 text-gray-600"
          }`}
        >
          {Math.round(match.match_pct)}%
        </span>
      </div>

      {match.missing_ingredients.length > 0 && (
        <div className="mb-2">
          <p className="mb-1 text-[11px] text-muted">Still need:</p>
          <div className="flex flex-wrap gap-1">
            {match.missing_ingredients.map((ing) => (
              <span
                key={ing.name}
                className={`rounded-full px-2 py-0.5 text-[11px] ${
                  ing.on_special
                    ? "bg-brand-soft font-bold text-brand-dark"
                    : "bg-gray-100 font-medium text-gray-600"
                }`}
              >
                {ing.name}
                {ing.on_special && ` 🏷 ${ing.store}`}
              </span>
            ))}
          </div>
        </div>
      )}

      {match.eat_order === 1 && (
        <p className="mb-2 w-max rounded-md bg-accent-soft px-2 py-1 text-[11px] font-bold text-accent">
          🕐 Cook this first. Ingredients expire soon
        </p>
      )}

      {onAdd && match.missing_ingredients.length > 0 && (
        <button
          onClick={() => onAdd(match.recipe_id)}
          className="flex w-full items-center justify-center gap-1 rounded-lg bg-brand py-2 text-xs font-extrabold text-white transition-opacity hover:opacity-90"
        >
          <Icon name="plus" size={13} /> Add missing to cart
        </button>
      )}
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
  onAdd?: (id: number) => void;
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

export default function FridgeResults({ items, onAddMissingToCart, onForwardDeduct }: Props) {
  const [view, setView] = useState<"detected" | "result">("detected");
  const [matches, setMatches] = useState<MatchResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editedItems, setEditedItems] = useState<FridgeItem[]>(items);

  const runMatch = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/fridge/match", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fridge_items: editedItems, recipe_ids: [] }),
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

  const removeItem = (name: string) =>
    setEditedItems((prev) => prev.filter((i) => i.name !== name));

  const nonStaples = editedItems.filter((i) => !i.is_staple);
  const staples = editedItems.filter((i) => i.is_staple);

  return (
    <div className="space-y-4">
      {/* Detected items panel */}
      {view === "detected" && (
        <>
          <div className="rounded-2xl border border-line bg-white p-3.5 shadow-card">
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
                Finding recipes…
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
