"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useHousehold } from "@/hooks/useHousehold";
import { useDealActions } from "@/hooks/useDealActions";
import DealCard, { Deal } from "@/components/radar/DealCard";
import Icon from "@/components/ui/Icon";
import { STORES_CHANGED, OPEN_LOCATION } from "@/components/layout/LocationPicker";
import AreaBar from "@/components/layout/AreaBar";
import { GO_HOME } from "@/components/layout/BottomNav";

interface Category {
  key: string;
  label: string;
  count: number;
}

interface Store {
  id: number;
  name: string;
  store_name: string | null;
  suburb: string;
  distance_km: number | null;
}

type Result = Deal & { store_id: number };

/** Fixed emoji + soft colour per category. */
const CATEGORY_STYLE: Record<string, { emoji: string; bg: string }> = {
  "fruit-veg": { emoji: "🥦", bg: "#e9f8ee" },
  meat: { emoji: "🥩", bg: "#fdecec" },
  dairy: { emoji: "🥛", bg: "#eaf3fd" },
  bakery: { emoji: "🍞", bg: "#fdf3e4" },
  pantry: { emoji: "🥫", bg: "#f4efe6" },
  frozen: { emoji: "🧊", bg: "#e6f6fb" },
  drinks: { emoji: "🧃", bg: "#fff4d6" },
  snacks: { emoji: "🍫", bg: "#f6ebe4" },
  household: { emoji: "🧻", bg: "#efeefb" },
};

const LIFESTYLE = [
  { key: "kids", label: "👶 Kids" },
  { key: "pets", label: "🐾 Pets" },
  { key: "fitness", label: "💪 High protein" },
  { key: "plant-based", label: "🌱 Plant-based" },
  { key: "zero-cook", label: "🛋 No cooking" },
];

const SORTS = [
  { key: "saving", label: "Biggest saving" },
  { key: "price", label: "Lowest price" },
  { key: "unit", label: "Best value per kg/L" },
];

const PAGE = 24;

function Chip({ on, onClick, children }: { on: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={on}
      className={`flex-none whitespace-nowrap rounded-full border px-3 py-1.5 text-xs font-bold transition-colors ${
        on ? "border-brand bg-brand text-white" : "border-line bg-white text-[#536057] hover:border-brand/50"
      }`}
    >
      {children}
    </button>
  );
}

function updatedText(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  const mins = Math.round((Date.now() - d.getTime()) / 60000);
  if (mins < 60) return `Prices updated ${Math.max(mins, 1)} min ago`;
  const sameDay = new Date().toDateString() === d.toDateString();
  return `Prices updated ${sameDay ? "today" : d.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" })} ${d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`;
}

export default function ShopPage() {
  const { household, loaded } = useHousehold();
  const { isHearted, toggleHeart, addToCart: addDeal } = useDealActions();
  const [stores, setStores] = useState<Store[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);

  // Specials + one-off filters (nothing saved, no login)
  const [cats, setCats] = useState<string[]>([]);
  const [tags, setTags] = useState<string[]>([]);
  const [storeId, setStoreId] = useState<number | null>(null);
  const [sort, setSort] = useState("saving");
  const [deals, setDeals] = useState<Deal[]>([]);
  const [total, setTotal] = useState(0);
  const [nextOffset, setNextOffset] = useState<number | null>(null); // where "load more" carries on
  const [updated, setUpdated] = useState<string | null>(null);
  const [loadingDeals, setLoadingDeals] = useState(true);

  // Search
  const [query, setQuery] = useState("");
  const [searchedFor, setSearchedFor] = useState<string | null>(null);
  const [results, setResults] = useState<Result[]>([]);
  const [searching, setSearching] = useState(false);
  const [searchCat, setSearchCat] = useState<string | null>(null);
  const [searchCounts, setSearchCounts] = useState<Record<string, number>>({});
  const [searchTotal, setSearchTotal] = useState(0);

  const loadTop = useCallback(() => {
    api.getStores().then((s) => setStores(s as Store[])).catch(() => {});
    api.getCategories().then((c) => setCategories(c as Category[])).catch(() => {});
  }, []);

  useEffect(() => {
    if (loaded) setTags(household.lifestyle_tags ?? []);
  }, [loaded]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadDeals = useCallback(
    async (offset: number) => {
      setLoadingDeals(true);
      try {
        const r = (await api.browseSpecials({ categories: cats, tags, store_id: storeId, sort, limit: PAGE, offset })) as {
          items: Deal[];
          total: number;
          next_offset: number | null;
          updated_at: string | null;
        };
        setDeals((prev) => (offset === 0 ? r.items : [...prev, ...r.items]));
        setTotal(r.total);
        setNextOffset(r.next_offset ?? null);
        setUpdated(r.updated_at);
      } catch {
        if (offset === 0) setDeals([]);
      } finally {
        setLoadingDeals(false);
      }
    },
    [cats, tags, storeId, sort],
  );

  useEffect(() => {
    loadTop();
    const onStores = () => {
      loadTop();
      loadDeals(0);
    };
    window.addEventListener(STORES_CHANGED, onStores);
    return () => window.removeEventListener(STORES_CHANGED, onStores);
  }, [loadTop, loadDeals]);

  useEffect(() => {
    loadDeals(0);
  }, [loadDeals]);

  const toggle = (list: string[], set: (v: string[]) => void, key: string) =>
    set(list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);

  // Search (optionally inside one category); counts say how many results each category has
  const runSearch = async (q: string, cat: string | null) => {
    setSearchedFor(q);
    setSearchCat(cat);
    setSearching(true);
    try {
      const r = (await api.searchCatalog(q, cat ?? "")) as {
        items: Result[];
        counts: Record<string, number>;
        total: number;
      };
      setResults(r.items);
      setSearchCounts(r.counts ?? {});
      setSearchTotal(r.total ?? r.items.length);
    } catch {
      setResults([]);
      setSearchCounts({});
      setSearchTotal(0);
    } finally {
      setSearching(false);
    }
  };

  const search = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = query.trim();
    if (q.length < 2) return;
    await runSearch(q, null);
  };

  // Home: back to the start (no search, no filters, top of the page)
  useEffect(() => {
    const home = () => {
      setSearchedFor(null);
      setSearchCat(null);
      setQuery("");
      setCats([]);
      window.scrollTo({ top: 0, behavior: "smooth" });
    };
    window.addEventListener(GO_HOME, home);
    return () => window.removeEventListener(GO_HOME, home);
  }, []);

  const filterCount = tags.length + (storeId ? 1 : 0) + (sort !== "saving" ? 1 : 0);
  const catLabel = cats.length === 1 ? categories.find((c) => c.key === cats[0])?.label : null;

  return (
    <div className="px-4 pt-4">
      {loaded && !household.suburb && (
        <button
          type="button"
          onClick={() => window.dispatchEvent(new Event(OPEN_LOCATION))}
          className="mb-3 flex w-full items-center gap-2 rounded-2xl border border-[#cfeedd] bg-brand-soft p-3 text-left text-sm font-bold text-brand-dark"
        >
          <Icon name="pin" size={18} /> Set your suburb to see prices at your nearest stores
        </button>
      )}

      {/* Search */}
      <form onSubmit={search} role="search">
        <label className="relative block">
          <span className="sr-only">Search products</span>
          <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-brand">
            <Icon name="search" size={20} />
          </span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="What do you need? e.g. milk, chicken"
            enterKeyHint="search"
            className="w-full rounded-2xl border-2 border-brand bg-white py-3.5 pl-11 pr-24 text-[15px] font-semibold text-ink shadow-card placeholder:font-medium placeholder:text-[#98a19b] focus:outline-none focus:ring-2 focus:ring-brand/30"
          />
          <button type="submit" className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded-xl bg-brand px-4 py-2 text-sm font-extrabold text-white">
            Search
          </button>
        </label>
      </form>

      <AreaBar stores={stores} />

      {/* Categories: always shown. While searching, the numbers are that search's results
          in each category, and a tap shows only that category's results. */}
      <section className="mt-4">
        <h2 className="mb-2 text-base font-extrabold">
          {searchedFor ? `“${searchedFor}” by category` : "Shop by category"}
        </h2>
        <div className="grid grid-cols-3 gap-2 lg:grid-cols-5">
          {categories.map((c) => {
            const n = searchedFor ? searchCounts[c.key] ?? 0 : c.count;
            const on = searchedFor ? searchCat === c.key : cats.includes(c.key);
            const empty = !!searchedFor && !searching && n === 0;
            const style = CATEGORY_STYLE[c.key] ?? { emoji: "🛒", bg: "#ecfdf5" };
            return (
              <button
                key={c.key}
                type="button"
                disabled={empty}
                onClick={() => {
                  if (searchedFor) runSearch(searchedFor, searchCat === c.key ? null : c.key);
                  else toggle(cats, setCats, c.key);
                }}
                aria-pressed={on}
                style={{ backgroundColor: style.bg }}
                className={`flex flex-col items-center justify-center gap-1 rounded-2xl border-2 px-1 py-3 text-center text-ink transition active:scale-95 disabled:opacity-40 ${
                  on ? "border-brand shadow-brand" : "border-transparent hover:border-brand/40"
                }`}
              >
                <span aria-hidden="true" className="text-[34px] leading-none">{style.emoji}</span>
                <span className="text-[12px] font-bold leading-tight">{c.label}</span>
                {searchedFor ? (
                  <span className="text-[10px] text-muted">{searching ? "…" : `${n} item${n === 1 ? "" : "s"}`}</span>
                ) : (
                  n > 0 && <span className="text-[10px] text-muted">{n.toLocaleString()} deals</span>
                )}
              </button>
            );
          })}
        </div>

        {/* Filters for the specials, right under the categories (always visible) */}
        {!searchedFor && (
          <div className="mt-2.5 space-y-2">
            <div className="no-scrollbar -mx-1 flex items-center gap-1.5 overflow-x-auto px-1 pb-0.5">
              {/* Sort is the order of the list, not a filter: one is always used */}
              <label className="flex flex-none items-center gap-1 rounded-full border border-line bg-white py-0.5 pl-3 pr-1 text-xs font-bold text-muted">
                Sort
                <select
                  value={sort}
                  onChange={(e) => setSort(e.target.value)}
                  aria-label="Sort specials"
                  className="rounded-full bg-transparent py-1 pr-1 text-xs font-extrabold text-ink focus:outline-none"
                >
                  {SORTS.map((s) => (
                    <option key={s.key} value={s.key}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </label>
              <select
                value={storeId ?? ""}
                onChange={(e) => setStoreId(e.target.value ? Number(e.target.value) : null)}
                aria-label="Store"
                className={`flex-none rounded-full border px-3 py-1.5 text-xs font-bold ${
                  storeId ? "border-brand bg-brand text-white" : "border-line bg-white text-[#536057]"
                }`}
              >
                <option value="">All stores</option>
                {stores.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.store_name ?? `${s.name} ${s.suburb}`}
                    {s.distance_km != null ? ` · ${s.distance_km} km` : ""}
                  </option>
                ))}
              </select>
            </div>
            <div className="no-scrollbar -mx-1 flex items-center gap-1.5 overflow-x-auto px-1 pb-0.5">
              {LIFESTYLE.map((l) => (
                <Chip key={l.key} on={tags.includes(l.key)} onClick={() => toggle(tags, setTags, l.key)}>
                  {l.label}
                </Chip>
              ))}
              {(filterCount > 0 || cats.length > 0) && (
                <button
                  type="button"
                  onClick={() => { setTags([]); setCats([]); setStoreId(null); setSort("saving"); }}
                  className="flex-none px-1 text-[11px] font-extrabold text-brand"
                >
                  Clear all
                </button>
              )}
            </div>
          </div>
        )}
      </section>

      {searchedFor ? (
        /* Search results */
        <section className="mt-5">
          <div className="mb-2 flex items-center justify-between">
            <div>
              <h2 className="text-base font-extrabold">
                Results for “{searchedFor}”
                {searchCat && ` in ${categories.find((c) => c.key === searchCat)?.label ?? searchCat}`}
              </h2>
              {!searching && (
                <p className="text-[11px] text-muted">
                  {searchCat ? `${searchCounts[searchCat] ?? results.length} items` : `${searchTotal} items`}
                  {searchCat && (
                    <button type="button" onClick={() => runSearch(searchedFor, null)} className="ml-2 font-bold text-brand">
                      Show all
                    </button>
                  )}
                </p>
              )}
            </div>
          </div>
          {searching ? (
            <p className="py-6 text-center text-sm text-muted">Checking prices at your stores…</p>
          ) : results.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted">Nothing found. Try another word.</p>
          ) : (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 sm:gap-3 lg:grid-cols-3">
              {results.map((r) => (
                <DealCard
                  key={`s-${r.id}`}
                  deal={r}
                  hearted={isHearted(r)}
                  onHeart={toggleHeart}
                  onAddToCart={addDeal}
                />
              ))}
            </div>
          )}
        </section>
      ) : (
        <>
          {/* This week's specials */}
          <section className="mt-5">
            <div className="flex items-end justify-between">
              <div>
                <h2 className="text-base font-extrabold">
                  {catLabel ? `${catLabel} on special` : cats.length > 1 ? "Specials in your categories" : "This week’s specials"}
                </h2>
                <p className="text-[11px] text-muted">
                  {loadingDeals && deals.length === 0 ? "Loading…" : `${total.toLocaleString()} specials`}
                  {updated && ` · ${updatedText(updated)}`}
                </p>
              </div>
            </div>

            <div className="mt-3">
              {!loadingDeals && deals.length === 0 && (
                <div className="rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
                  <p className="text-sm font-bold">No specials match</p>
                  <p className="mt-1 text-xs text-muted">Try fewer filters.</p>
                </div>
              )}
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 sm:gap-3 lg:grid-cols-3">
                {deals.map((d) => (
                  <DealCard
                    key={`${d.store_id}-${d.id}`}
                    deal={d}
                    hearted={isHearted(d)}
                    onHeart={toggleHeart}
                    onAddToCart={addDeal}
                  />
                ))}
              </div>
              {nextOffset != null && (
                <button
                  type="button"
                  onClick={() => loadDeals(nextOffset)}
                  disabled={loadingDeals}
                  className="mt-3 w-full rounded-xl border-2 border-brand bg-white py-2.5 text-sm font-extrabold text-brand disabled:opacity-60"
                >
                  {loadingDeals ? "Loading…" : `Show more (${(total - deals.length).toLocaleString()} left)`}
                </button>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
