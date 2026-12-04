"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useHousehold } from "@/hooks/useHousehold";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";
import IdeaCard, { Idea, IdeaIngredient, slug } from "@/components/discover/IdeaCard";
import Icon from "@/components/ui/Icon";

const CUISINES: { key: string; emoji: string }[] = [
  { key: "Asian", emoji: "🍜" },
  { key: "Italian", emoji: "🍝" },
  { key: "Indian", emoji: "🥘" },
  { key: "Mexican", emoji: "🌮" },
  { key: "Kiwi classics", emoji: "🥧" },
  { key: "Salads & light", emoji: "🥗" },
];

const EFFORTS: { key: string; label: string }[] = [
  { key: "quick", label: "⚡ Quick (20 min)" },
  { key: "easy", label: "👌 Easy" },
  { key: "one-pot", label: "🍳 One pot" },
];

const DIETS: { key: string; label: string }[] = [
  { key: "vegetarian", label: "🌱 Vegetarian" },
  { key: "high-protein", label: "💪 High-protein" },
];
// kept on this phone: a family's diet does not change from visit to visit
const DIET_KEY = "kiwicart_diet";

const STATE_KEY = "kiwicart_recipes_state";
const BUDGET_MIN = 5;
const BUDGET_MAX = 60;

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={on}
      className={`whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-bold transition-colors ${
        on ? "border-brand bg-brand text-white" : "border-line bg-white text-[#536057] hover:border-brand/50"
      }`}
    >
      {children}
    </button>
  );
}

export default function RecipesPage() {
  const { household } = useHousehold();
  const [query, setQuery] = useState("");
  const [cuisines, setCuisines] = useState<string[]>([]);
  const [efforts, setEfforts] = useState<string[]>([]);
  const [diet, setDiet] = useState<string[]>([]);
  const [budget, setBudget] = useState(20);
  const [noBudget, setNoBudget] = useState(false);
  const [ideas, setIdeas] = useState<Idea[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const pendingScroll = useRef(0);
  const pendingAnchor = useRef<string | null>(null);
  const [openCards, setOpenCards] = useState<string[]>([]); // recipe names whose ingredients are open
  const [specialsOnly, setSpecialsOnly] = useState(false); // the switch
  const [onSpecials, setOnSpecials] = useState(false); // the recipes on screen came with the switch on
  const [shown, setShown] = useState<string[]>([]); // library recipes already seen ("show me different")
  const [libTotal, setLibTotal] = useState(0);
  const [picks, setPicks] = useState<Record<string, string[]>>({}); // ticked ingredients per recipe

  // Coming back from a product page: show the same ideas again, no new AI call.
  // `ready` is state (not a ref), so nothing is saved until the restored values are on screen;
  // otherwise the first save would overwrite the stored ideas with the empty start values.
  useEffect(() => {
    try {
      const s = JSON.parse(sessionStorage.getItem(STATE_KEY) || "null");
      if (s) {
        setQuery(s.query ?? "");
        setCuisines(s.cuisines ?? []);
        setEfforts(s.efforts ?? []);
        setBudget(s.budget ?? 20);
        setNoBudget(!!s.noBudget);
        setIdeas(s.ideas ?? []);
        setOpenCards(s.openCards ?? []);
        setPicks(s.picks ?? {});
        setOnSpecials(!!s.onSpecials);
        setSpecialsOnly(!!s.specialsOnly);
        // dishes the old AI button made up: start fresh from the library
        if (s.fromAI) sessionStorage.removeItem(STATE_KEY);
        setShown(s.shown ?? []);
        setLibTotal(s.libTotal ?? 0);
        pendingScroll.current = s.scrollY ?? 0;
        pendingAnchor.current = s.returnTo ?? null;
      }
    } catch { /* nothing saved */ }
    try {
      setDiet(JSON.parse(localStorage.getItem(DIET_KEY) || "[]"));
    } catch { /* none */ }
    setReady(true);
    firstVisit.current = !sessionStorage.getItem(STATE_KEY);
  }, []);

  // First visit: show recipes right away (the library answers in a blink)
  const firstVisit = useRef(false);
  useEffect(() => {
    if (ready && firstVisit.current) {
      firstVisit.current = false;
      getLibrary();
    }
  }, [ready]); // eslint-disable-line react-hooks/exhaustive-deps

  // Put the page back where it was: at the ingredient you tapped, else the old scroll position
  useEffect(() => {
    if (!ready) return;
    const anchor = pendingAnchor.current;
    const y = pendingScroll.current;
    if (!anchor && !y) return;
    pendingAnchor.current = null;
    pendingScroll.current = 0;
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        const el = anchor ? document.getElementById(anchor) : null;
        if (el) el.scrollIntoView({ block: "center" });
        else if (y) window.scrollTo({ top: y });
      }),
    );
  }, [ready, ideas]);

  const returnTo = useRef<string | null>(null);

  useEffect(() => {
    if (!ready) return;
    const save = () =>
      sessionStorage.setItem(
        STATE_KEY,
        JSON.stringify({
          query, cuisines, efforts, budget, noBudget, ideas, openCards, picks,
          onSpecials, specialsOnly, shown, libTotal, scrollY: window.scrollY, returnTo: returnTo.current,
        }),
      );
    save();
    // remember the scroll position as you go (the page is gone by the time you leave it)
    let t: ReturnType<typeof setTimeout> | undefined;
    const onScroll = () => {
      clearTimeout(t);
      t = setTimeout(save, 150);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      clearTimeout(t);
      window.removeEventListener("scroll", onScroll);
    };
  }, [ready, query, cuisines, efforts, budget, noBudget, ideas, openCards, picks, onSpecials, specialsOnly, shown, libTotal]);

  // Tapping an ingredient: remember it, so Back lands on that line of that recipe
  const openIngredient = (idea: Idea, ingredient: string) => {
    returnTo.current = `ing-${slug(idea.name)}-${slug(ingredient)}`;
    if (!openCards.includes(idea.name)) setOpenCards((o) => [...o, idea.name]);
    try {
      const s = JSON.parse(sessionStorage.getItem(STATE_KEY) || "{}");
      sessionStorage.setItem(STATE_KEY, JSON.stringify({ ...s, returnTo: returnTo.current, scrollY: window.scrollY }));
    } catch { /* ignore */ }
  };

  const toggle = (list: string[], set: (v: string[]) => void, key: string) =>
    set(list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);

  // From the 100-recipe library: instant, priced with today's prices.
  // specials: only dishes using things on special (the switch above Find recipes).
  const getLibrary = async (more = false) => {
    const specials = more ? onSpecials : specialsOnly;
    setLoading(true);
    setError(null);
    try {
      const res = (await api.postRecipeLibrary({
        query,
        cuisines,
        efforts,
        diet,
        budget: noBudget ? null : budget,
        use_fridge: false,
        exclude: more ? [...shown, ...ideas.map((i) => i.name)] : [],
        limit: 6,
        specials_only: specials,
      })) as { recipes: Idea[]; total: number };
      if (res.recipes.length === 0) {
        setError(
          more
            ? "That's every recipe that fits."
            : specials
              ? "No dishes use this week's specials with these choices. Try fewer filters."
              : "No recipes fit. Try fewer filters or a bigger budget.",
        );
        return;
      }
      setShown(more ? [...shown, ...ideas.map((i) => i.name)] : []);
      setIdeas(res.recipes);
      setLibTotal(res.total);
      setOnSpecials(specials);
      setOpenCards([]);
      setPicks({});
      window.scrollTo({ top: 0 });
    } catch {
      setError("Couldn't load recipes. Is the backend running?");
    } finally {
      setLoading(false);
    }
  };

  // Add exactly the products shown on the card; only unmatched ones are looked up by name
  const addToCart = async (_idea: Idea, picked: IdeaIngredient[]) => {
    const exact = picked.filter((g) => g.catalog_id && g.store_id);
    const byName = picked.filter((g) => !(g.catalog_id && g.store_id)).map((g) => ({ name: g.name, quantity: g.quantity }));
    try {
      for (const g of exact) await api.postCartAddDeal(g.catalog_id!, g.store_id!);
      if (byName.length) await api.postCartAddItems(byName);
      notifyCartChanged();
      return true;
    } catch {
      setError("Couldn't add to cart.");
      return false;
    }
  };

  const people = household.servings || 2;

  return (
    <div className="space-y-4 px-4 pb-4 pt-4">
      <header>
        <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">Recipes</p>
        <h1 className="text-xl font-extrabold leading-tight">What shall we cook?</h1>
        <p className="mt-0.5 text-xs text-muted">
          Priced at your stores for {people} {people === 1 ? "person" : "people"}.
        </p>
      </header>

      <section className="space-y-3 rounded-2xl border border-line bg-white p-3.5 shadow-card">
        {/* Free text */}
        <label className="relative block">
          <span className="sr-only">What do you feel like?</span>
          <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-brand">
            <Icon name="search" size={18} />
          </span>
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && !loading && getLibrary()}
            placeholder="Optional: chicken, something warm, no dairy…"
            className="w-full rounded-xl border-2 border-brand bg-white py-2.5 pl-10 pr-3 text-sm font-semibold text-ink placeholder:font-medium placeholder:text-[#98a19b] focus:outline-none"
          />
        </label>

        {/* Cuisine */}
        <div>
          <p className="mb-1.5 text-[12px] font-extrabold">Cuisine</p>
          <div className="flex flex-wrap gap-1.5">
            {CUISINES.map((c) => (
              <Chip key={c.key} on={cuisines.includes(c.key)} onClick={() => toggle(cuisines, setCuisines, c.key)}>
                {c.emoji} {c.key}
              </Chip>
            ))}
          </div>
        </div>

        {/* Diet */}
        <div>
          <p className="mb-1.5 text-[12px] font-extrabold">Diet</p>
          <div className="flex flex-wrap gap-1.5">
            {DIETS.map((d) => (
              <Chip
                key={d.key}
                on={diet.includes(d.key)}
                onClick={() => {
                  const next = diet.includes(d.key) ? diet.filter((k) => k !== d.key) : [...diet, d.key];
                  setDiet(next);
                  localStorage.setItem(DIET_KEY, JSON.stringify(next));
                }}
              >
                {d.label}
              </Chip>
            ))}
          </div>
        </div>

        {/* Effort */}
        <div>
          <p className="mb-1.5 text-[12px] font-extrabold">How much effort?</p>
          <div className="flex flex-wrap gap-1.5">
            {EFFORTS.map((e) => (
              <Chip key={e.key} on={efforts.includes(e.key)} onClick={() => toggle(efforts, setEfforts, e.key)}>
                {e.label}
              </Chip>
            ))}
          </div>
        </div>

        {/* Budget */}
        <div>
          <div className="flex items-center justify-between">
            <p className="text-[12px] font-extrabold">Total budget for the meal</p>
            <span className={`text-lg font-extrabold tabular-nums ${noBudget ? "text-muted" : "text-brand"}`}>
              {noBudget ? "Any" : `$${budget}`}
            </span>
          </div>
          <input
            type="range"
            min={BUDGET_MIN}
            max={BUDGET_MAX}
            step={1}
            value={budget}
            disabled={noBudget}
            onChange={(e) => setBudget(Number(e.target.value))}
            aria-label="Total budget for the meal in dollars"
            className="mt-1 w-full accent-brand disabled:opacity-40"
          />
          <div className="flex justify-between text-[10px] text-muted">
            <span>${BUDGET_MIN}</span>
            <label className="flex items-center gap-1">
              <input type="checkbox" checked={noBudget} onChange={(e) => setNoBudget(e.target.checked)} className="accent-brand" />
              No limit
            </label>
            <span>${BUDGET_MAX}</span>
          </div>
        </div>

        {/* Specials switch */}
        <div className="flex items-center justify-between gap-3 border-t border-line pt-3">
          <span className="text-[13px] font-bold">🏷 Only dishes with special prices</span>
          <button
            type="button"
            role="switch"
            aria-checked={specialsOnly}
            aria-label="Only dishes with special prices"
            onClick={() => setSpecialsOnly((v) => !v)}
            className={`relative inline-flex h-6 w-11 flex-none items-center rounded-full transition-colors ${
              specialsOnly ? "bg-brand" : "bg-gray-300"
            }`}
          >
            <span
              className={`inline-block h-[18px] w-[18px] rounded-full bg-white shadow transition-transform ${
                specialsOnly ? "translate-x-[23px]" : "translate-x-[3px]"
              }`}
            />
          </button>
        </div>

        <button
          type="button"
          onClick={() => getLibrary()}
          disabled={loading}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand py-3 text-sm font-extrabold text-white shadow-brand disabled:opacity-60"
        >
          <Icon name="search" size={17} />
          {loading ? "Finding recipes…" : "Find recipes"}
        </button>
        {error && <p className="text-center text-xs font-semibold text-red-600">{error}</p>}
      </section>

      {ideas.length > 0 && (
        <section>
          <div className="mb-2 flex items-baseline justify-between">
            <h2 className="text-base font-extrabold">{onSpecials ? "🏷 Dishes with special prices" : "Recipes for you"}</h2>
            {libTotal > 0 && (
              <span className="text-[11px] text-muted">
                {Math.min(shown.length + ideas.length, libTotal)} of {libTotal} that fit
              </span>
            )}
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {ideas.map((i) => (
              <IdeaCard
                key={`${i.name}-${i.id}`}
                idea={i}
                onAddToCart={addToCart}
                open={openCards.includes(i.name)}
                onOpenChange={(o) =>
                  setOpenCards((cur) => (o ? Array.from(new Set([...cur, i.name])) : cur.filter((n) => n !== i.name)))
                }
                picked={picks[i.name]}
                onPickedChange={(names) => setPicks((p) => ({ ...p, [i.name]: names }))}
                onOpenIngredient={(ing) => openIngredient(i, ing)}
              />
            ))}
          </div>
          <button
            type="button"
            onClick={() => getLibrary(true)}
            disabled={loading}
            className="mt-3 w-full rounded-xl border-2 border-brand bg-white py-2.5 text-sm font-extrabold text-brand disabled:opacity-60"
          >
            {loading ? "Loading…" : "↻ Show me different dishes"}
          </button>
        </section>
      )}
    </div>
  );
}
