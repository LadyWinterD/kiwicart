"use client";

import { useState, useEffect } from "react";
import { useHousehold, LifestyleTag } from "@/hooks/useHousehold";
import Icon from "@/components/ui/Icon";

const LIFESTYLE_OPTIONS: { tag: LifestyleTag; label: string; emoji: string }[] = [
  { tag: "kids", label: "Kids & Lunchbox", emoji: "👶" },
  { tag: "pets", label: "Pets", emoji: "🐾" },
  { tag: "fitness", label: "High-Protein", emoji: "💪" },
  { tag: "plant-based", label: "Plant-Based", emoji: "🌱" },
  { tag: "zero-cook", label: "Zero-Cook", emoji: "🛋️" },
];

function SectionCard({
  eyebrow,
  title,
  children,
}: {
  eyebrow: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-line bg-white p-3.5 shadow-card">
      <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#879189]">
        {eyebrow}
      </span>
      <h3 className="mb-2.5 text-[15px] font-extrabold">{title}</h3>
      {children}
    </section>
  );
}

export default function ProfileDrawer() {
  const { household, updateHousehold, isEmpty } = useHousehold();
  const [open, setOpen] = useState(false);

  // Auto-open on first visit
  useEffect(() => {
    if (isEmpty) setOpen(true);
  }, [isEmpty]);

  const toggleTag = (tag: LifestyleTag) => {
    const tags = household.lifestyle_tags.includes(tag)
      ? household.lifestyle_tags.filter((t) => t !== tag)
      : [...household.lifestyle_tags, tag];
    updateHousehold({ lifestyle_tags: tags });
  };

  const avatarEmoji = LIFESTYLE_OPTIONS.filter((o) =>
    household.lifestyle_tags.includes(o.tag)
  )
    .slice(0, 3)
    .map((o) => o.emoji)
    .join(" ");

  const inputClass =
    "w-full rounded-xl border border-line bg-canvas px-3 py-2.5 text-sm font-semibold placeholder:font-medium placeholder:text-[#98a19b] focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/30";

  return (
    <>
      {/* Trigger: household avatar (emoji of chosen lifestyle tags) */}
      <button
        onClick={() => setOpen(true)}
        className="relative grid h-11 min-w-[44px] place-items-center rounded-full border-[3px] border-white bg-gradient-to-br from-[#f1f8f2] to-[#dcefe0] px-1.5 text-ink shadow-[0_4px_13px_rgba(23,45,32,0.13)] transition-transform hover:scale-105"
        aria-label="Open household profile"
      >
        {avatarEmoji ? (
          <span className="whitespace-nowrap text-[11px] leading-none tracking-[-0.1em]">
            {avatarEmoji}
          </span>
        ) : (
          <Icon name="user" size={19} />
        )}
        <span className="absolute bottom-0 right-0 h-3 w-3 rounded-full border-2 border-white bg-green-500" />
      </button>

      {/* Overlay */}
      {open && (
        <div
          className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-sm"
          onClick={() => setOpen(false)}
        />
      )}

      {/* Sheet: bottom sheet on mobile, side panel on large screens */}
      <div
        role="dialog"
        aria-label="Household profile"
        aria-hidden={!open}
        className={`fixed inset-x-0 bottom-0 z-50 mx-auto flex max-h-[92vh] max-w-md flex-col rounded-t-[28px] bg-canvas shadow-2xl transition-transform duration-300 lg:inset-y-0 lg:bottom-auto lg:left-auto lg:right-0 lg:mx-0 lg:max-h-none lg:w-96 lg:max-w-full lg:rounded-l-[28px] lg:rounded-tr-none ${
          open
            ? "translate-y-0 lg:translate-x-0"
            : "translate-y-full lg:translate-x-full lg:translate-y-0"
        }`}
      >
        {/* Grab handle (mobile) */}
        <div className="mx-auto mt-2 h-1 w-10 flex-none rounded-full bg-[#d5ddd8] lg:hidden" />

        {/* Header */}
        <div className="flex flex-none items-start justify-between px-4 pb-2 pt-3">
          <div>
            <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">
              Kia ora!
            </p>
            <h2 className="text-xl font-extrabold leading-tight">
              {household.suburb || "Household profile"}
            </h2>
            {household.loyalty_enabled && (
              <span className="mt-1.5 inline-block rounded-full bg-[#e4f6e9] px-2.5 py-1 text-[10px] font-bold text-brand-dark">
                Clubcard &amp; Everyday Rewards ON
              </span>
            )}
          </div>
          <button
            onClick={() => setOpen(false)}
            aria-label="Close"
            className="grid h-9 w-9 place-items-center rounded-full border border-line bg-white text-xl leading-none text-[#78817b] hover:text-ink"
          >
            ×
          </button>
        </div>

        {/* Scrollable content */}
        <div className="flex-1 space-y-3 overflow-y-auto px-4 pb-4 pt-2">
          <SectionCard eyebrow="Where you shop" title="Location">
            <input
              type="text"
              placeholder="Suburb (e.g. Kilbirnie)"
              value={household.suburb}
              onChange={(e) => updateHousehold({ suburb: e.target.value })}
              className={`${inputClass} mb-2`}
            />
            <input
              type="text"
              placeholder="City (e.g. Wellington)"
              value={household.city}
              onChange={(e) => updateHousehold({ city: e.target.value })}
              className={inputClass}
            />
          </SectionCard>

          <SectionCard eyebrow="Prices" title="Loyalty card pricing">
            <div className="flex items-center justify-between gap-3">
              <p className="text-xs font-medium text-muted">
                Use Clubcard &amp; Everyday Rewards prices
              </p>
              <button
                role="switch"
                aria-checked={household.loyalty_enabled}
                aria-label="Loyalty card pricing"
                onClick={() => updateHousehold({ loyalty_enabled: !household.loyalty_enabled })}
                className={`relative inline-flex h-7 w-12 flex-none items-center rounded-full transition-colors ${
                  household.loyalty_enabled ? "bg-brand" : "bg-gray-300"
                }`}
              >
                <span
                  className={`inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform ${
                    household.loyalty_enabled ? "translate-x-6" : "translate-x-1"
                  }`}
                />
              </button>
            </div>
          </SectionCard>

          <SectionCard eyebrow="Made for your household" title="Lifestyle">
            <div className="flex flex-wrap gap-1.5">
              {LIFESTYLE_OPTIONS.map(({ tag, label, emoji }) => {
                const active = household.lifestyle_tags.includes(tag);
                return (
                  <button
                    key={tag}
                    onClick={() => toggleTag(tag)}
                    aria-pressed={active}
                    className={`whitespace-nowrap rounded-full border px-3 py-2 text-xs font-bold transition-colors ${
                      active
                        ? "border-brand bg-brand text-white"
                        : "border-line bg-white text-[#536057] hover:border-brand/50"
                    }`}
                  >
                    {emoji} {label}
                  </button>
                );
              })}
            </div>
          </SectionCard>

          <div className="grid grid-cols-2 gap-3">
            <SectionCard eyebrow="Cooking" title="Meals / week">
              <p className="text-3xl font-extrabold tabular-nums text-brand">
                {household.meals_per_week}
              </p>
              <input
                type="range"
                min={1}
                max={14}
                value={household.meals_per_week}
                onChange={(e) => updateHousehold({ meals_per_week: Number(e.target.value) })}
                aria-label="Meals cooked at home per week"
                className="mt-2 w-full accent-brand"
              />
            </SectionCard>

            <SectionCard eyebrow="Portions" title="Serving size">
              <p className="text-3xl font-extrabold tabular-nums text-brand">
                {household.servings}
                <span className="ml-1 text-xs font-bold text-muted">
                  {household.servings === 1 ? "person" : "people"}
                </span>
              </p>
              <input
                type="range"
                min={1}
                max={8}
                value={household.servings}
                onChange={(e) => updateHousehold({ servings: Number(e.target.value) })}
                aria-label="Serving size"
                className="mt-2 w-full accent-brand"
              />
            </SectionCard>
          </div>
        </div>

        {/* Save */}
        <div className="flex-none border-t border-line bg-white/90 px-4 pb-4 pt-3">
          <button
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-brand py-3 text-sm font-extrabold text-white shadow-brand transition-opacity hover:opacity-90"
          >
            <Icon name="check" size={16} /> Save profile
          </button>
        </div>
      </div>
    </>
  );
}
