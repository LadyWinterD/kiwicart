"use client";

import { useState } from "react";
import MenuCard, { Recipe } from "./MenuCard";
import Icon from "@/components/ui/Icon";
import Photo, { slotFor } from "@/components/ui/Photo";
import { api } from "@/lib/api";

interface Props {
  onAddToCart: (recipeId: number) => void;
}

export default function SpecialsGenerator({ onAddToCart }: Props) {
  const [meals, setMeals] = useState<Recipe[]>([]);
  const [loading, setLoading] = useState(false);
  const [generated, setGenerated] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());

  const generate = async () => {
    setLoading(true);
    try {
      const data = await api.postRecipesMenu({ tags: [] }) as Recipe[];
      setMeals(data.slice(0, 3));
      setGenerated(true);
    } catch {
      setMeals([]);
    } finally {
      setLoading(false);
    }
  };

  const toggleSelect = (id: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const total = meals.reduce((sum, m) => sum + (m.estimated_cost ?? 0), 0);

  if (!generated) {
    return (
      <article className="flex items-center gap-3 rounded-2xl border border-[#dceee2] bg-gradient-to-br from-brand-soft to-accent-soft p-3">
        <div className="min-w-0 flex-1">
          <span className="text-[10px] font-extrabold uppercase text-accent">
            Today’s smart bundle
          </span>
          <h2 className="mt-0.5 text-sm font-bold leading-snug">
            See today’s cheapest meal ideas from live specials
          </h2>
        </div>
        <button
          onClick={generate}
          disabled={loading}
          className="flex flex-none items-center gap-1.5 rounded-xl bg-brand px-3.5 py-2.5 text-xs font-extrabold text-white shadow-brand transition-opacity hover:opacity-90 disabled:opacity-50"
        >
          <Icon name="sparkles" size={14} />
          {loading ? "Generating…" : "Generate"}
        </button>
      </article>
    );
  }

  return (
    <div className="space-y-3">
      {/* Bundle summary */}
      <article className="flex items-center gap-3 rounded-2xl border border-[#dceee2] bg-gradient-to-br from-brand-soft to-accent-soft p-3">
        <div className="relative h-12 w-[68px] flex-none">
          {meals.slice(0, 3).map((m, i) => (
            <Photo
              key={m.id}
              slot={slotFor(m.id)}
              className="absolute top-0.5 h-11 w-11 rounded-full border-2 border-white shadow-[0_3px_7px_rgba(40,70,48,0.16)]"
              style={{ left: i * 15, zIndex: i + 1 }}
            />
          ))}
        </div>
        <div className="min-w-0 flex-1">
          <span className="text-[10px] font-extrabold uppercase text-accent">Today’s smart bundle</span>
          <h2 className="mt-0.5 text-sm font-bold leading-snug">
            {meals.length} meals{total > 0 ? ` for est. $${total.toFixed(2)}` : " from today’s specials"}
          </h2>
        </div>
        <button onClick={generate} className="flex-none text-xs font-extrabold text-brand hover:underline">
          Refresh
        </button>
      </article>

      <div className="grid grid-cols-2 gap-3">
        {meals.map((r) => (
          <MenuCard
            key={r.id}
            recipe={r}
            selected={selected.has(r.id)}
            onToggle={toggleSelect}
            onAddToCart={(id) => {
              onAddToCart(id);
              setSelected((prev) => {
                const next = new Set(prev);
                next.delete(id);
                return next;
              });
            }}
          />
        ))}
      </div>
    </div>
  );
}
