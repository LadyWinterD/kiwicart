"use client";

import { useState } from "react";
import CameraCapture, { FridgeItem } from "@/components/fridge/CameraCapture";
import FridgeResults from "@/components/fridge/FridgeResults";
import CartChecklist from "@/components/fridge/CartChecklist";
import Icon from "@/components/ui/Icon";
import { useCart } from "@/hooks/useCart";

type Tab = "scanner" | "cart";

export default function FridgePage() {
  const [tab, setTab] = useState<Tab>("cart");
  const [fridgeItems, setFridgeItems] = useState<FridgeItem[]>([]);
  const [scanError, setScanError] = useState<string | null>(null);
  const { addRecipe } = useCart();

  const handleScanComplete = (items: FridgeItem[]) => {
    setFridgeItems(items);
    setScanError(null);
  };

  const handleAddMissingToCart = async (recipeId: number) => {
    try {
      await addRecipe(recipeId);
      setTab("cart");
    } catch {
      // backend not running
    }
  };

  return (
    <div className="px-4 pb-4 pt-4">
      {/* Page header */}
      <header className="mb-3">
        <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">
          Your smart kitchen
        </p>
        <h1 className="text-xl font-extrabold leading-tight">Fridge &amp; Cart</h1>
      </header>

      {/* Segmented tab switcher */}
      <div
        role="tablist"
        className="mb-4 grid grid-cols-2 gap-1 rounded-2xl border border-line bg-white p-1 shadow-card"
      >
        {(
          [
            { id: "scanner", label: "Fridge Scanner", icon: "camera" },
            { id: "cart", label: "Cart & Checklist", icon: "fridge" },
          ] as const
        ).map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`flex items-center justify-center gap-1.5 rounded-xl py-2.5 text-xs font-extrabold transition-colors ${
              tab === t.id ? "bg-brand text-white shadow-brand" : "text-[#667168] hover:text-brand"
            }`}
          >
            <Icon name={t.icon} size={15} />
            {t.label}
          </button>
        ))}
      </div>

      {/* Scanner tab */}
      {tab === "scanner" && (
        <div className="space-y-4">
          <article className="overflow-hidden rounded-[18px] bg-gradient-to-br from-[#137838] to-[#0f662f] p-4 text-white shadow-[0_8px_18px_rgba(21,128,61,0.19)]">
            <span className="mb-1 flex items-center gap-1 text-[10px] font-extrabold uppercase text-[#bbf7d0]">
              <Icon name="sparkles" size={13} /> Vision AI
            </span>
            <h2 className="text-lg font-extrabold leading-snug">
              Shop what you need.
              <br />
              Use what you have.
            </h2>
            <p className="mb-3 mt-1.5 text-xs text-[#caecd5]">
              Snap your fridge. AI detects what you have and matches zero-spend recipes.
            </p>
            <CameraCapture onScanComplete={handleScanComplete} onError={setScanError} />
          </article>

          {scanError && (
            <div className="rounded-2xl border border-red-200 bg-red-50 p-3 text-sm font-medium text-red-700">
              {scanError}
            </div>
          )}

          {fridgeItems.length > 0 && (
            <FridgeResults
              items={fridgeItems}
              onAddMissingToCart={handleAddMissingToCart}
              onForwardDeduct={(items) => {
                // Forward deduction: items detected → switch to cart to review
                console.log("Forward deduct:", items.map((i) => i.name));
                setTab("cart");
              }}
            />
          )}

          {fridgeItems.length === 0 && !scanError && (
            <div className="rounded-2xl border border-info-soft bg-info-soft p-4 text-info">
              <p className="mb-1.5 text-sm font-extrabold">How it works</p>
              <ul className="list-inside list-disc space-y-1 text-xs font-medium">
                <li>Photo is compressed to &lt;200 KB on your device</li>
                <li>Gemini Vision identifies every item in ~1.5 s</li>
                <li>Tap &quot;What can I make now?&quot; for instant recipe matches</li>
                <li>Eat-first ordering puts expiring items at the top</li>
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Cart tab */}
      {tab === "cart" && <CartChecklist />}
    </div>
  );
}
