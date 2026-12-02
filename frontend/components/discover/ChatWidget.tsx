"use client";

import { useState } from "react";
import MenuCard, { Recipe } from "./MenuCard";
import Icon from "@/components/ui/Icon";
import { api } from "@/lib/api";

const LIFESTYLE_PILLS = [
  { tag: "kids", label: "👶 Kids & Lunchbox" },
  { tag: "pets", label: "🐾 Pets" },
  { tag: "fitness", label: "💪 High-Protein" },
  { tag: "plant-based", label: "🌱 Plant-Based" },
  { tag: "zero-cook", label: "🛋️ Zero-Cook" },
];

interface Props {
  onAddToCart: (recipeId: number) => void;
}

export default function ChatWidget({ onAddToCart }: Props) {
  const [query, setQuery] = useState("");
  const [activeTags, setActiveTags] = useState<string[]>([]);
  const [results, setResults] = useState<Recipe[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const toggleTag = (tag: string) => {
    setActiveTags((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag]
    );
  };

  const submit = async () => {
    if (!query.trim() && activeTags.length === 0) return;
    setLoading(true);
    setSubmitted(true);
    try {
      const data = await api.postRecipesMenu({ query, tags: activeTags }) as Recipe[];
      setResults(data);
    } catch {
      setResults([]);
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

  return (
    <div>
      {/* AI search box */}
      <div className="flex items-center gap-2 rounded-2xl border border-line bg-white py-2 pl-3.5 pr-2 shadow-float">
        <span className="text-brand">
          <Icon name="sparkles" size={19} />
        </span>
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          placeholder="What are you craving today? 🛒"
          aria-label="What are you craving today?"
          className="min-w-0 flex-1 bg-transparent text-sm font-semibold text-[#425048] placeholder:font-medium placeholder:text-[#98a19b] focus:outline-none"
        />
        <button
          onClick={submit}
          disabled={loading}
          aria-label="Ask KiwiCart AI"
          className="grid h-10 w-10 flex-none place-items-center rounded-xl bg-brand text-white shadow-[0_4px_9px_rgba(21,128,61,0.2)] transition-opacity hover:opacity-90 disabled:opacity-50"
        >
          {loading ? <span className="text-sm">…</span> : <Icon name="sparkles" size={19} />}
        </button>
      </div>

      <p className="ml-1 mt-1.5 text-[11px] font-medium text-[#98a19b]">
        e.g. Quick dinner under $15
      </p>

      {/* Lifestyle filter pills */}
      <div className="no-scrollbar -mx-4 mt-3 flex gap-1.5 overflow-x-auto px-4 pb-0.5">
        {LIFESTYLE_PILLS.map(({ tag, label }) => (
          <button
            key={tag}
            onClick={() => toggleTag(tag)}
            aria-pressed={activeTags.includes(tag)}
            className={`flex-none whitespace-nowrap rounded-full border px-3 py-2 text-xs font-bold transition-colors ${
              activeTags.includes(tag)
                ? "border-brand bg-brand text-white"
                : "border-line bg-white text-[#536057] hover:border-brand/50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Results */}
      {submitted && (
        <div className="mt-4">
          {loading && <p className="py-4 text-center text-sm text-muted">Finding recipes…</p>}
          {!loading && results.length === 0 && (
            <p className="py-4 text-center text-sm text-muted">
              No recipes found. Try different words or filters.
            </p>
          )}
          <div className="grid grid-cols-2 gap-3">
            {results.map((r) => (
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
      )}
    </div>
  );
}
