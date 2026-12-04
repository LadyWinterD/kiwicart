"use client";

import { useState } from "react";
import Link from "next/link";
import Icon from "@/components/ui/Icon";
import StoreBadge from "@/components/ui/StoreBadge";

export interface IdeaIngredient {
  name: string;
  quantity: string;
  from_fridge: boolean;
  is_staple: boolean;
  price: number | null;
  store: string | null;
  /** the product that was priced (opens its product page; added to the cart as is) */
  catalog_id?: number | null;
  store_id?: number | null;
  product_name?: string | null;
  pack_size?: string | null;
  /** how many products match this ingredient (brands, sizes) */
  options?: number;
  /** no exact match: this is the closest product (e.g. beef strips -> diced beef) */
  approx?: boolean;
}

/** backend POST /recipes/ideas */
export interface Idea {
  id: number;
  name: string;
  description: string;
  cuisine: string;
  prep_mins: number;
  difficulty: "easy" | "medium" | "hard";
  ingredients: IdeaIngredient[];
  steps: string[];
  cost: number;
  per_person: number;
  within_budget: boolean;
  fridge_used: string[];
  unpriced: string[];
  image_url: string | null;
  image_kind: "dish" | "ingredient" | null;
  image_credit: string | null;
  image_link: string | null;
  image_query?: string;
  main_ingredient?: string;
  /** library recipes */
  servings?: number;
  specials_count?: number;
  source?: "library";
}

interface Props {
  idea: Idea;
  /** items: the ingredients the user ticked */
  onAddToCart: (idea: Idea, items: IdeaIngredient[]) => Promise<boolean>;
  /** kept by the page, so coming back from a product page shows the card as you left it */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  picked?: string[];
  onPickedChange?: (names: string[]) => void;
  /** called just before an ingredient's product page opens */
  onOpenIngredient?: (ingredient: string) => void;
}

export const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

export default function IdeaCard({
  idea,
  onAddToCart,
  open: openProp,
  onOpenChange,
  picked: pickedProp,
  onPickedChange,
  onOpenIngredient,
}: Props) {
  const [openLocal, setOpenLocal] = useState(false);
  const open = openProp ?? openLocal;
  const setOpen = (v: boolean | ((o: boolean) => boolean)) => {
    const next = typeof v === "function" ? v(open) : v;
    setOpenLocal(next);
    onOpenChange?.(next);
  };
  const [adding, setAdding] = useState(false);
  const [added, setAdded] = useState(false);
  const toBuy = idea.ingredients.filter((i) => !i.from_fridge && !i.is_staple);
  // what to buy: starts as everything not in the fridge or pantry; the user can change it
  const [pickedLocal, setPickedLocal] = useState<Set<string>>(() => new Set(pickedProp ?? toBuy.map((i) => i.name)));
  const picked = pickedProp ? new Set(pickedProp) : pickedLocal;
  const toggle = (name: string) => {
    const n = new Set(picked);
    if (n.has(name)) n.delete(name);
    else n.add(name);
    setPickedLocal(n);
    onPickedChange?.(Array.from(n));
  };
  const chosen = idea.ingredients.filter((i) => picked.has(i.name));
  const chosenCost = chosen.reduce((s, i) => s + (i.price ?? 0), 0);

  return (
    <article id={`idea-${slug(idea.name)}`} className="flex scroll-mt-20 flex-col overflow-hidden rounded-2xl border border-line bg-white shadow-card">
      <div className="relative h-36 bg-canvas">
        {idea.image_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={idea.image_url}
            alt={idea.name}
            loading="lazy"
            className={`h-full w-full ${idea.image_kind === "dish" ? "object-cover" : "object-contain p-3"}`}
          />
        ) : (
          <div className="grid h-full place-items-center text-5xl">🍳</div>
        )}
        {added && (
          <span className="absolute left-2 top-2 rounded-md bg-brand px-2 py-1 text-[10px] font-extrabold text-white shadow">
            ✓ On list
          </span>
        )}
        <span
          className={`absolute right-2 top-2 rounded-md px-2 py-1 text-[11px] font-extrabold shadow ${
            idea.within_budget ? "bg-white text-brand-dark" : "bg-[#fff1e6] text-accent"
          }`}
        >
          ${idea.cost.toFixed(2)}
          {!idea.within_budget && " · over budget"}
        </span>
        {idea.image_credit && (
          <a
            href={idea.image_link ?? undefined}
            target="_blank"
            rel="noreferrer"
            className="absolute bottom-1 right-1.5 max-w-[70%] truncate rounded bg-black/45 px-1.5 py-0.5 text-[9px] text-white"
          >
            {idea.image_credit}
          </a>
        )}
      </div>

      <div className="flex flex-1 flex-col p-3">
        <h3 className="text-[14px] font-extrabold leading-snug">{idea.name}</h3>
        <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted">
          <span className="flex items-center gap-1">
            <Icon name="clock" size={12} /> {idea.prep_mins} min
          </span>
          <span className="capitalize">{idea.difficulty}</span>
          <span>{idea.cuisine}</span>
          {idea.servings ? <span>Serves {idea.servings}</span> : null}
          {idea.per_person > 0 && <span>${idea.per_person.toFixed(2)} / person</span>}
          {(idea.specials_count ?? 0) > 0 && (
            <span className="font-bold text-accent">🏷 {idea.specials_count} on special</span>
          )}
        </div>
        <p className="mt-1.5 text-[12px] text-muted">{idea.description}</p>

        {idea.fridge_used.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {idea.fridge_used.map((f) => (
              <span key={f} className="rounded-full bg-brand-soft px-2 py-0.5 text-[11px] font-bold text-brand-dark">
                ✓ {f}
              </span>
            ))}
          </div>
        )}

        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="mt-2 w-max text-xs font-extrabold text-brand"
        >
          {open ? "Hide recipe ▲" : "Ingredients & steps ▼"}
        </button>
        {open && (
          <div className="mt-1.5 space-y-2">
            <p className="text-[11px] text-muted">Tick what you need to buy. Tap a name to see the product.</p>
            <ul className="divide-y divide-line rounded-xl border border-line text-[12px]">
              {idea.ingredients.map((g) => {
                const on = picked.has(g.name);
                const href = `/product?${new URLSearchParams({
                  ...(g.catalog_id ? { id: String(g.catalog_id) } : {}),
                  q: g.name,
                  need: g.quantity ?? "",
                })}`;
                return (
                  <li
                    key={g.name}
                    id={`ing-${slug(idea.name)}-${slug(g.name)}`}
                    className="flex scroll-mt-24 items-center gap-2 px-2 py-2"
                  >
                    <button
                      type="button"
                      role="checkbox"
                      aria-checked={on}
                      aria-label={`Buy ${g.name}`}
                      onClick={() => toggle(g.name)}
                      className={`grid h-5 w-5 flex-none place-items-center rounded-md border-[1.5px] ${
                        on ? "border-brand bg-brand text-white" : "border-[#99b7a2] bg-white"
                      }`}
                    >
                      {on && <Icon name="check" size={12} />}
                    </button>
                    <Link href={href} onClick={() => onOpenIngredient?.(g.name)} className="min-w-0 flex-1">
                      <span className="block truncate">
                        <b className="capitalize underline decoration-line underline-offset-2">{g.name}</b>
                        {g.quantity && <span className="text-muted"> · {g.quantity}</span>}
                      </span>
                      {g.product_name && (
                        <span className="block truncate text-[10px] text-muted">
                          {g.approx && <span className="font-bold text-accent">closest: </span>}
                          {g.product_name}
                          {g.pack_size && ` · ${g.pack_size}`}
                        </span>
                      )}
                    </Link>
                    <span className="flex flex-none flex-col items-end gap-0.5 text-[11px] tabular-nums">
                      <span className="flex items-center gap-1">
                        {(g.from_fridge || g.is_staple) && (
                          <span className={g.from_fridge ? "font-bold text-brand" : "text-muted"}>
                            {g.from_fridge ? "in fridge" : "pantry"}
                          </span>
                        )}
                        {g.price != null ? (
                          <span className={`flex items-center gap-1 ${g.from_fridge || g.is_staple ? "text-muted" : ""}`}>
                            {g.store && <StoreBadge store={g.store} />} ${g.price.toFixed(2)}
                          </span>
                        ) : (
                          !g.from_fridge && !g.is_staple && <span className="text-muted">no price</span>
                        )}
                      </span>
                      <Link
                        href={href}
                        onClick={() => onOpenIngredient?.(g.name)}
                        aria-label={`Open ${g.name}`}
                        className="text-[10px] font-bold text-brand"
                      >
                        {(g.options ?? 0) > 1 ? `cheapest of ${g.options} ›` : "view ›"}
                      </Link>
                    </span>
                  </li>
                );
              })}
            </ul>
            <ol className="list-decimal space-y-1 pl-5 text-[12px] leading-snug">
              {idea.steps.map((s, i) => (
                <li key={i}>{s}</li>
              ))}
            </ol>
          </div>
        )}

        <div className="mt-auto pt-3">
          {added ? (
            <p className="flex items-center justify-center gap-1 rounded-lg bg-brand-soft py-2 text-xs font-extrabold text-brand-dark">
              <Icon name="check" size={13} /> Added to list
            </p>
          ) : chosen.length === 0 ? (
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="w-full rounded-lg bg-brand-soft py-2 text-center text-xs font-extrabold text-brand-dark"
            >
              {toBuy.length === 0 ? "Nothing to buy. You have it all!" : "Tick ingredients to buy ▼"}
            </button>
          ) : (
            <button
              type="button"
              disabled={adding}
              onClick={async () => {
                setAdding(true);
                try {
                  if (await onAddToCart(idea, chosen)) setAdded(true);
                } finally {
                  setAdding(false);
                }
              }}
              className="flex w-full items-center justify-center gap-1 rounded-lg bg-brand py-2 text-xs font-extrabold text-white disabled:opacity-60"
            >
              <Icon name="plus" size={13} />
              {adding
                ? "Adding…"
                : `Add ${chosen.length} item${chosen.length === 1 ? "" : "s"}${chosenCost > 0 ? ` · $${chosenCost.toFixed(2)}` : ""}`}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
