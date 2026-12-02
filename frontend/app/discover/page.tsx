"use client";

import { useState, useEffect } from "react";
import ChatWidget from "@/components/discover/ChatWidget";
import MenuCard, { Recipe } from "@/components/discover/MenuCard";
import SpecialsGenerator from "@/components/discover/SpecialsGenerator";
import { api } from "@/lib/api";
import { useCart } from "@/hooks/useCart";
import { useHousehold } from "@/hooks/useHousehold";

export default function DiscoverPage() {
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [addedId, setAddedId] = useState<number | null>(null);
  const { addRecipe } = useCart();
  const { household } = useHousehold();

  useEffect(() => {
    api.getRecipes()
      .then((data) => setRecipes((data as Recipe[]).slice(0, 8)))
      .catch(() => {});
  }, []);

  const toggleSelect = (id: number) => {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };

  const handleAddToCart = async (recipeId: number) => {
    try {
      await addRecipe(recipeId);
      setAddedId(recipeId);
      setTimeout(() => setAddedId(null), 2000);
    } catch {
      // backend not running
    }
  };

  const place = household.suburb?.trim();

  return (
    <div className="space-y-4 px-4 pb-4 pt-4">
      {/* Greeting */}
      <div>
        <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">Kia ora!</p>
        <h1 className="text-xl font-extrabold leading-tight">
          {place || "Set your suburb"}
        </h1>
        {household.loyalty_enabled && (
          <span className="mt-1.5 inline-block rounded-full bg-[#e4f6e9] px-2.5 py-1 text-[10px] font-bold text-brand-dark">
            Clubcard &amp; Everyday Rewards ON
          </span>
        )}
      </div>

      {/* Add-to-cart toast */}
      {addedId !== null && (
        <div className="pointer-events-none fixed inset-x-0 top-20 z-50 flex justify-center">
          <div className="rounded-full bg-brand px-5 py-2 text-sm font-bold text-white shadow-lg">
            ✓ Ingredients added to cart
          </div>
        </div>
      )}

      {/* AI search + filters */}
      <ChatWidget onAddToCart={handleAddToCart} />

      {/* Today's specials bundle */}
      <SpecialsGenerator onAddToCart={handleAddToCart} />

      {/* Signature recipe cards */}
      {recipes.length > 0 && (
        <section>
          <div className="mb-2">
            <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#879189]">
              Made for your household
            </span>
            <h2 className="text-base font-extrabold">Signature recipes</h2>
          </div>
          <div className="grid grid-cols-2 gap-3">
            {recipes.map((r) => (
              <MenuCard
                key={r.id}
                recipe={r}
                selected={selected.has(r.id)}
                onToggle={toggleSelect}
                onAddToCart={handleAddToCart}
              />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
