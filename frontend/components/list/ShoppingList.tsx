"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { useCart, CartProduct } from "@/hooks/useCart";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";
import StoreBadge from "@/components/ui/StoreBadge";
import Icon from "@/components/ui/Icon";

const AISLE_EMOJI: [string[], string][] = [
  [["fruit", "veg"], "🥦"],
  [["meat", "poultry", "seafood", "fish"], "🥩"],
  [["deli"], "🥓"],
  [["dairy", "milk", "cheese", "egg", "fridge", "chilled", "yoghurt"], "🥛"],
  [["bakery", "bread"], "🍞"],
  [["frozen"], "🧊"],
  [["drink", "beverage"], "🧃"],
  [["snack", "treat", "confectionery", "chocolate"], "🍫"],
  [["pantry", "canned", "baking", "breakfast"], "🥫"],
  [["household", "cleaning", "laundry"], "🧻"],
  [["health", "body", "beauty"], "🧴"],
  [["pet"], "🐾"],
  [["baby", "toddler"], "🍼"],
  [["beer", "wine", "liquor"], "🍷"],
];
const aisleEmoji = (a: string) =>
  AISLE_EMOJI.find(([w]) => w.some((x) => a.toLowerCase().includes(x)))?.[1] ?? "🛒";

const money = (n: number) => `$${n.toFixed(2)}`;
const qty = (i: CartProduct) => Math.max(1, i.quantity || 1);
const lineCost = (i: CartProduct) => (i.pack_price ?? 0) * qty(i);
const chainShort = (s: string) =>
  s.toLowerCase().includes("pak") ? "PAK'nSAVE" : s.toLowerCase().includes("wool") ? "Woolworths" : "New World";

function Stepper({ value, onChange }: { value: number; onChange: (v: number) => void }) {
  return (
    <span className="flex flex-none items-center rounded-lg border border-line bg-white text-[13px] font-extrabold">
      <button
        type="button"
        onClick={(e) => { e.stopPropagation(); onChange(value - 1); }}
        aria-label="One less"
        className="grid h-7 w-7 place-items-center text-muted"
      >
        −
      </button>
      <span className="w-5 text-center tabular-nums">{value}</span>
      <button
        type="button"
        onClick={(e) => { e.stopPropagation(); onChange(value + 1); }}
        aria-label="One more"
        className="grid h-7 w-7 place-items-center text-brand"
      >
        +
      </button>
    </span>
  );
}

/** The shopping list: add, choose a store, tick things off. One page. */
export default function ShoppingList() {
  const { items, optimize, loading, refresh, toggleCheck, remove, runOptimize, applyStrategy, moveLine, setQuantity } =
    useCart();
  const [adding, setAdding] = useState(false);
  const [newItem, setNewItem] = useState("");
  const [toast, setToast] = useState<string | null>(null);
  const [switching, setSwitching] = useState<string | null>(null);
  const [sheet, setSheet] = useState<number | null>(null); // cart line id shown in the bottom sheet
  const [awake, setAwake] = useState(false);
  const lock = useRef<WakeLockSentinel | null>(null);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // prices at every store, whenever the list changes
  const key = items.map((i) => `${i.id}:${i.quantity}:${i.store_id}`).join(",");
  useEffect(() => {
    if (items.length) runOptimize().catch(() => {});
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  // 🔆 keep the screen on while the list is open
  useEffect(() => {
    if (typeof navigator === "undefined" || !("wakeLock" in navigator)) return;
    let gone = false;
    const take = async () => {
      try {
        lock.current = await navigator.wakeLock.request("screen");
        if (!gone) setAwake(true);
        lock.current.addEventListener("release", () => !gone && setAwake(false));
      } catch { /* not allowed */ }
    };
    const back = () => {
      if (document.visibilityState === "visible" && (!lock.current || lock.current.released)) take();
    };
    take();
    document.addEventListener("visibilitychange", back);
    return () => {
      gone = true;
      document.removeEventListener("visibilitychange", back);
      lock.current?.release().catch(() => {});
    };
  }, []);

  const flash = (t: string) => {
    setToast(t);
    setTimeout(() => setToast(null), 3500);
  };

  const currentStore = optimize?.current?.store_id ?? null;
  const isMix = !currentStore && optimize?.current?.strategy === "split";

  // ＋ Add item: the cheapest good match, at the chosen store if one is chosen
  const addItem = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = newItem.trim();
    if (q.length < 2) return;
    setAdding(true);
    try {
      const r = (await api.findCatalog(q, "")) as {
        matches: { catalog_id: number; store_id: number; store_name: string; name: string; pack_size: string | null; price: number }[];
      };
      const m = r.matches.find((x) => currentStore && x.store_id === currentStore) ?? r.matches[0];
      if (!m) {
        flash(`Couldn't find "${q}" at your stores.`);
        return;
      }
      await api.postCartAddDeal(m.catalog_id, m.store_id);
      notifyCartChanged();
      await refresh();
      setNewItem("");
      flash(`Added ${m.name}${m.pack_size ? ` ${m.pack_size}` : ""} · ${chainShort(m.store_name)} ${money(m.price)}`);
    } catch {
      flash("Couldn't add that. Is the backend running?");
    } finally {
      setAdding(false);
    }
  };

  const pickStore = async (storeId: number | "mix") => {
    setSwitching(String(storeId));
    try {
      if (storeId === "mix") await applyStrategy("split");
      else await applyStrategy("store", storeId);
    } finally {
      setSwitching(null);
    }
  };

  // store -> aisle -> items; ticked items sink to the bottom
  const groups = useMemo(() => {
    const byStore = new Map<string, CartProduct[]>();
    for (const i of items) {
      const s = currentStore ? "_one" : i.store_name ? `${i.store_name} ${i.suburb ?? ""}`.trim() : "Any store";
      if (!byStore.has(s)) byStore.set(s, []);
      byStore.get(s)!.push(i);
    }
    return Array.from(byStore.entries()).map(([store, list]) => {
      const aisles = new Map<string, CartProduct[]>();
      for (const i of list.filter((x) => !x.checked)) {
        const a = i.aisle || i.category || "Other";
        if (!aisles.has(a)) aisles.set(a, []);
        aisles.get(a)!.push(i);
      }
      return {
        store,
        aisles: Array.from(aisles.entries()).sort(([a], [b]) => a.localeCompare(b)),
        done: list.filter((x) => x.checked),
        left: list.filter((x) => !x.checked).length,
        total: list.reduce((s, i) => s + lineCost(i), 0),
      };
    });
  }, [items, currentStore]);

  const total = items.reduce((s, i) => s + lineCost(i), 0);
  const done = items.filter((i) => i.checked).length;
  const leftCost = items.filter((i) => !i.checked).reduce((s, i) => s + lineCost(i), 0);
  const compareByLine = Object.fromEntries((optimize?.compare ?? []).map((r) => [r.line_id, r]));
  const sheetItem = items.find((i) => i.id === sheet) ?? null;

  const share = async () => {
    const lines = ["🛒 Shopping list"];
    for (const g of groups) {
      lines.push("", `${g.store === "_one" ? items[0]?.store_name ?? "" : g.store} (${money(g.total)})`);
      for (const [, list] of g.aisles)
        for (const i of list)
          lines.push(`☐ ${i.product_name}${i.pack_size ? ` ${i.pack_size}` : ""}${qty(i) > 1 ? ` ×${qty(i)}` : ""} - ${money(lineCost(i))}`);
      for (const i of g.done) lines.push(`☑ ${i.product_name}`);
    }
    lines.push("", `Total ${money(total)}`);
    const text = lines.join("\n");
    try {
      if (navigator.share) await navigator.share({ title: "Shopping list", text });
      else {
        await navigator.clipboard.writeText(text);
        flash("List copied. Paste it into a message.");
      }
    } catch { /* closed */ }
  };

  return (
    <div className="pb-28">
      <header className="mb-3 flex items-end justify-between gap-2">
        <div>
          <h1 className="text-xl font-extrabold leading-tight">Shopping list</h1>
          <p className="text-[11px] text-muted">
            {items.length ? `${items.length} item${items.length === 1 ? "" : "s"}` : "Nothing yet"}
            {awake && " · 🔆 screen stays on"}
          </p>
        </div>
        {items.length > 0 && (
          <button
            type="button"
            onClick={share}
            className="rounded-full border border-line bg-white px-3 py-2 text-xs font-extrabold text-brand"
          >
            📤 Share
          </button>
        )}
      </header>

      {/* ＋ Add item */}
      <form onSubmit={addItem} className="relative">
        <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-brand">
          <Icon name="plus" size={18} />
        </span>
        <input
          value={newItem}
          onChange={(e) => setNewItem(e.target.value)}
          placeholder="Add item, e.g. milk"
          enterKeyHint="done"
          aria-label="Add an item"
          className="w-full rounded-2xl border-2 border-brand bg-white py-3 pl-10 pr-20 text-[15px] font-semibold text-ink placeholder:font-medium placeholder:text-[#98a19b] focus:outline-none"
        />
        <button
          type="submit"
          disabled={adding || newItem.trim().length < 2}
          className="absolute right-1.5 top-1/2 -translate-y-1/2 rounded-xl bg-brand px-3.5 py-2 text-sm font-extrabold text-white disabled:opacity-50"
        >
          {adding ? "…" : "Add"}
        </button>
      </form>
      {toast && <p className="mt-2 rounded-lg bg-brand-soft px-3 py-2 text-xs font-bold text-brand-dark">{toast}</p>}

      {/* Where you shop: whole list at each store */}
      {items.length > 0 && optimize?.stores && optimize.stores.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 text-[11px] font-bold text-muted">Where are you shopping?</p>
          <div className="grid grid-cols-4 gap-1.5">
            {optimize.stores.map((s) => {
              const on = currentStore === s.store_id;
              const pay = s.total_if_chosen ?? s.total;
              return (
                <button
                  key={s.store_id}
                  type="button"
                  disabled={!!switching}
                  onClick={() => pickStore(s.store_id)}
                  aria-pressed={on}
                  className={`rounded-xl border-2 px-1 py-1.5 text-center ${on ? "border-brand bg-brand-soft" : "border-line bg-white"}`}
                >
                  <span className="block truncate text-[10px] font-extrabold">{chainShort(s.store_name)}</span>
                  <span className="block text-[13px] font-extrabold tabular-nums">
                    {switching === String(s.store_id) ? "…" : money(pay)}
                  </span>
                </button>
              );
            })}
            <button
              type="button"
              disabled={!!switching}
              onClick={() => pickStore("mix")}
              aria-pressed={isMix}
              className={`rounded-xl border-2 px-1 py-1.5 text-center ${isMix ? "border-brand bg-brand-soft" : "border-line bg-white"}`}
            >
              <span className="block text-[10px] font-extrabold">💰 Cheapest</span>
              <span className="block text-[13px] font-extrabold tabular-nums text-brand">
                {switching === "mix" ? "…" : optimize.split_basket ? money(optimize.split_basket.total) : "-"}
              </span>
            </button>
          </div>
        </div>
      )}

      {/* The list */}
      {loading && items.length === 0 ? (
        <p className="py-10 text-center text-sm text-muted">Loading…</p>
      ) : items.length === 0 ? (
        <div className="mt-4 rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
          <p className="text-sm font-bold">Your list is empty</p>
          <p className="mt-1 text-xs text-muted">Type above, or tap + List on a special or a recipe.</p>
          <Link href="/" className="mt-3 inline-block rounded-xl bg-brand px-4 py-2 text-sm font-extrabold text-white">
            Browse specials
          </Link>
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          {groups.map((g) => (
            <section key={g.store}>
              {g.store !== "_one" && (
                <div className="mb-1.5 flex items-center justify-between">
                  <span className="flex items-center gap-1.5">
                    <StoreBadge store={g.store} />
                    <span className="text-[12px] font-bold text-muted">{g.store.replace(/^(PAK'nSAVE|Woolworths|New World)\s*/i, "")}</span>
                  </span>
                  <span className="text-[11px] font-bold text-muted">
                    {g.left ? `${g.left} left` : "done ✓"} · {money(g.total)}
                  </span>
                </div>
              )}
              {g.aisles.map(([aisle, list]) => (
                <div key={aisle} className="mb-2">
                  <p className="mb-1 ml-0.5 text-[10px] font-extrabold uppercase tracking-[0.1em] text-[#919b94]">
                    {aisleEmoji(aisle)} {aisle}
                  </p>
                  <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-white">
                    {list.map((i) => (
                      <li key={i.id} className="flex items-center gap-2.5 px-3 py-2.5">
                        <button
                          type="button"
                          onClick={() => toggleCheck(i.id)}
                          aria-label={`Tick off ${i.product_name}`}
                          className="grid h-7 w-7 flex-none place-items-center rounded-lg border-2 border-brand bg-white"
                        />
                        <button type="button" onClick={() => setSheet(i.id)} className="flex min-w-0 flex-1 items-center gap-2.5 text-left">
                          {i.image_url && (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img src={i.image_url} alt="" loading="lazy" className="h-10 w-10 flex-none rounded-lg object-contain" />
                          )}
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-[14px] font-bold">{i.product_name}</span>
                            <span className="block truncate text-[11px] text-muted">
                              {[i.pack_size, i.promo_note].filter(Boolean).join(" · ")}
                            </span>
                          </span>
                        </button>
                        <Stepper value={qty(i)} onChange={(v) => setQuantity(i.id, v)} />
                        <span className="w-14 flex-none text-right text-[14px] font-extrabold tabular-nums">{money(lineCost(i))}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
              {g.done.length > 0 && (
                <ul className="space-y-0.5">
                  {g.done.map((i) => (
                    <li key={i.id}>
                      <button
                        type="button"
                        onClick={() => toggleCheck(i.id)}
                        className="flex w-full items-center gap-2.5 rounded-xl px-3 py-1.5 text-left text-[#9aa39d]"
                      >
                        <span className="grid h-6 w-6 flex-none place-items-center rounded-md bg-brand text-white">
                          <Icon name="check" size={14} />
                        </span>
                        <s className="min-w-0 flex-1 truncate text-[13px]">
                          {i.product_name}
                          {qty(i) > 1 && ` ×${qty(i)}`}
                        </s>
                        <s className="text-[12px] tabular-nums">{money(lineCost(i))}</s>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ))}
        </div>
      )}

      {/* Progress + total, above the tab bar */}
      {items.length > 0 && (
        <div className="fixed inset-x-2 bottom-[86px] z-20 mx-auto max-w-md lg:bottom-4 lg:max-w-3xl">
          <div className="overflow-hidden rounded-2xl bg-brand text-white shadow-brand">
            <div className="h-1.5 bg-white/25">
              <div className="h-1.5 bg-white transition-all" style={{ width: `${(done / items.length) * 100}%` }} />
            </div>
            <div className="flex items-center justify-between px-4 py-2.5 text-sm font-extrabold">
              <span>{done === items.length ? "🎉 All done!" : `${done}/${items.length} in the trolley`}</span>
              <span className="tabular-nums">
                {done && done < items.length ? `${money(leftCost)} to go · ` : ""}
                {money(total)}
              </span>
            </div>
          </div>
        </div>
      )}

      {/* Bottom sheet: one item */}
      {sheetItem && (
        <>
          <div className="fixed inset-0 z-40 bg-ink/40" onClick={() => setSheet(null)} />
          <div
            role="dialog"
            aria-label={sheetItem.product_name}
            className="fixed inset-x-0 bottom-0 z-50 mx-auto max-w-md rounded-t-[24px] bg-white p-4 pb-6 shadow-2xl"
          >
            <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-[#d5ddd8]" />
            <div className="flex items-center gap-3">
              {sheetItem.image_url && (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={sheetItem.image_url} alt="" className="h-14 w-14 rounded-xl border border-line object-contain" />
              )}
              <div className="min-w-0 flex-1">
                <p className="truncate text-[15px] font-extrabold">{sheetItem.product_name}</p>
                <p className="text-xs text-muted">{sheetItem.pack_size}</p>
              </div>
              <Stepper value={qty(sheetItem)} onChange={(v) => { setQuantity(sheetItem.id, v); if (v <= 0) setSheet(null); }} />
            </div>

            {(() => {
              const row = compareByLine[sheetItem.id];
              if (!row || !optimize?.stores) return null;
              return (
                <ul className="mt-3 divide-y divide-line overflow-hidden rounded-xl border border-line">
                  {optimize.stores.map((s) => {
                    const opt = row.options[String(s.store_id)];
                    const here = row.current_store_id === s.store_id;
                    const best = row.cheapest_store_id === s.store_id;
                    return (
                      <li key={s.store_id}>
                        <button
                          type="button"
                          disabled={!opt || here}
                          onClick={() => moveLine(sheetItem.id, s.store_id)}
                          className={`flex w-full items-center gap-2 px-3 py-2.5 text-left ${here ? "bg-brand-soft" : ""}`}
                        >
                          <StoreBadge store={s.store_name} />
                          <span className="min-w-0 flex-1 truncate text-[11px] text-muted">
                            {opt ? `${opt.product_name}${opt.pack_size ? ` · ${opt.pack_size}` : ""}` : "Not sold here"}
                          </span>
                          {opt && (
                            <span className={`text-[14px] font-extrabold tabular-nums ${best ? "text-brand-dark" : ""}`}>
                              {money(opt.price)}
                            </span>
                          )}
                          {here ? <Icon name="check" size={14} className="text-brand" /> : best && <span className="text-[9px] font-extrabold text-brand">CHEAPEST</span>}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              );
            })()}

            <div className="mt-3 grid grid-cols-2 gap-2">
              <Link
                href={`/product?q=${encodeURIComponent(sheetItem.product_name)}`}
                className="rounded-xl border border-line py-2.5 text-center text-sm font-extrabold text-brand"
              >
                🔄 Swap product
              </Link>
              <button
                type="button"
                onClick={() => { remove(sheetItem.id); setSheet(null); }}
                className="rounded-xl border border-red-200 py-2.5 text-sm font-extrabold text-red-600"
              >
                🗑 Remove
              </button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
