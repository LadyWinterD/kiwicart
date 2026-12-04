"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useCart, CartProduct } from "@/hooks/useCart";
import StoreBadge from "@/components/ui/StoreBadge";
import Icon from "@/components/ui/Icon";

/** Aisle headings: the shop's own category, with an emoji for quick scanning. */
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

function aisleEmoji(aisle: string) {
  const a = aisle.toLowerCase();
  return AISLE_EMOJI.find(([words]) => words.some((w) => a.includes(w)))?.[1] ?? "🛒";
}

const money = (n: number) => `$${n.toFixed(2)}`;
const lineCost = (i: CartProduct) => (i.pack_price ?? 0) * Math.max(1, i.quantity || 1);

interface Props {
  onEdit: () => void;
}

/** The cart as a list to shop from: by store, then aisle; big ticks; total at the bottom. */
export default function ShoppingList({ onEdit }: Props) {
  const { items, refresh, toggleCheck, runOptimize, optimize, loading } = useCart();
  const [awake, setAwake] = useState<"on" | "off" | "unsupported">("off");
  const [shared, setShared] = useState<string | null>(null);
  const lock = useRef<WakeLockSentinel | null>(null);

  useEffect(() => {
    refresh();
    runOptimize().catch(() => {});
  }, [refresh, runOptimize]);

  // 🔆 Keep the screen on while the list is open (released when you leave)
  useEffect(() => {
    if (typeof navigator === "undefined" || !("wakeLock" in navigator)) {
      setAwake("unsupported");
      return;
    }
    let cancelled = false;
    const acquire = async () => {
      try {
        lock.current = await navigator.wakeLock.request("screen");
        if (!cancelled) setAwake("on");
        lock.current.addEventListener("release", () => !cancelled && setAwake("off"));
      } catch {
        if (!cancelled) setAwake("off");
      }
    };
    // the browser drops the lock when the app goes to the background; take it again on return
    const onVisible = () => {
      if (document.visibilityState === "visible" && (!lock.current || lock.current.released)) acquire();
    };
    acquire();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      cancelled = true;
      document.removeEventListener("visibilitychange", onVisible);
      lock.current?.release().catch(() => {});
      lock.current = null;
    };
  }, []);

  // store -> aisle -> items (ticked items sink to the bottom of their store)
  const groups = useMemo(() => {
    const byStore = new Map<string, CartProduct[]>();
    for (const i of items) {
      const s = i.store_name ? `${i.store_name}${i.suburb ? ` ${i.suburb}` : ""}` : "Any store";
      if (!byStore.has(s)) byStore.set(s, []);
      byStore.get(s)!.push(i);
    }
    return Array.from(byStore.entries()).map(([store, list]) => {
      const todo = list.filter((i) => !i.checked);
      const done = list.filter((i) => i.checked);
      const aisles = new Map<string, CartProduct[]>();
      for (const i of todo) {
        const a = i.aisle || i.category || "Other";
        if (!aisles.has(a)) aisles.set(a, []);
        aisles.get(a)!.push(i);
      }
      return {
        store,
        aisles: Array.from(aisles.entries()).sort(([a], [b]) => a.localeCompare(b)),
        done,
        left: todo.length,
        total: list.reduce((s, i) => s + lineCost(i), 0),
      };
    });
  }, [items]);

  const total = items.reduce((s, i) => s + lineCost(i), 0);
  const doneCount = items.filter((i) => i.checked).length;
  const leftCost = items.filter((i) => !i.checked).reduce((s, i) => s + lineCost(i), 0);
  const allDone = items.length > 0 && doneCount === items.length;
  // saving vs the dearest single store, for the "all done" message
  const dearest = Math.max(0, ...(optimize?.stores ?? []).map((s) => s.total_if_chosen ?? s.total));
  const saved = dearest > total ? dearest - total : 0;

  const share = async () => {
    const lines: string[] = ["🛒 Shopping list"];
    for (const g of groups) {
      lines.push("", `${g.store} (${money(g.total)})`);
      for (const [, list] of g.aisles) {
        for (const i of list) lines.push(`☐ ${i.product_name}${i.pack_size ? ` ${i.pack_size}` : ""}${i.quantity > 1 ? ` ×${i.quantity}` : ""} - ${money(lineCost(i))}`);
      }
      for (const i of g.done) lines.push(`☑ ${i.product_name}`);
    }
    lines.push("", `Total ${money(total)}`);
    const text = lines.join("\n");
    try {
      if (navigator.share) {
        await navigator.share({ title: "Shopping list", text });
        setShared("Shared");
      } else {
        await navigator.clipboard.writeText(text);
        setShared("Copied. Paste it into a message.");
      }
    } catch {
      /* closed the share sheet */
    }
    setTimeout(() => setShared(null), 3000);
  };

  if (loading && items.length === 0) return <p className="py-10 text-center text-sm text-muted">Loading your list…</p>;

  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
        <p className="text-sm font-bold">Your list is empty</p>
        <p className="mt-1 text-xs text-muted">Add specials or recipe ingredients to your cart first.</p>
        <button type="button" onClick={onEdit} className="mt-3 rounded-xl bg-brand px-4 py-2 text-sm font-extrabold text-white">
          Back to cart
        </button>
      </div>
    );
  }

  return (
    <div className="pb-24">
      <header className="mb-3 flex items-center justify-between gap-2">
        <div>
          <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">In the store</p>
          <h1 className="text-xl font-extrabold leading-tight">Shopping list</h1>
          {awake === "on" && <p className="text-[11px] text-muted">🔆 Screen stays on while this list is open</p>}
        </div>
        <div className="flex gap-1.5">
          <button
            type="button"
            onClick={share}
            className="flex items-center gap-1 rounded-full border border-line bg-white px-3 py-2 text-xs font-extrabold text-brand"
          >
            📤 Share
          </button>
          <button
            type="button"
            onClick={onEdit}
            className="flex items-center gap-1 rounded-full border border-line bg-white px-3 py-2 text-xs font-extrabold text-brand"
          >
            <Icon name="edit" size={13} /> Edit
          </button>
        </div>
      </header>
      {shared && <p className="mb-2 rounded-lg bg-brand-soft px-3 py-2 text-xs font-bold text-brand-dark">✓ {shared}</p>}

      {allDone && (
        <div className="mb-3 rounded-2xl bg-brand p-4 text-white shadow-brand">
          <p className="text-lg font-extrabold">🎉 All done!</p>
          <p className="text-sm">
            You spent {money(total)}
            {saved > 0.009 && `, ${money(saved)} less than the dearest store`}.
          </p>
        </div>
      )}

      <div className="space-y-4">
        {groups.map((g) => (
          <section key={g.store}>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <StoreBadge store={g.store} />
                <span className="text-[12px] font-bold text-muted">{g.store.replace(/^(PAK'nSAVE|Woolworths|New World)\s*/i, "")}</span>
              </span>
              <span className="text-[11px] font-bold text-muted">
                {g.left ? `${g.left} left` : "done ✓"} · {money(g.total)}
              </span>
            </div>

            {g.aisles.map(([aisle, list]) => (
              <div key={aisle} className="mb-2">
                <p className="mb-1 ml-0.5 text-[10px] font-extrabold uppercase tracking-[0.1em] text-[#919b94]">
                  {aisleEmoji(aisle)} {aisle}
                </p>
                <ul className="space-y-1.5">
                  {list.map((i) => (
                    <li key={i.id}>
                      <button
                        type="button"
                        onClick={() => toggleCheck(i.id)}
                        aria-pressed={false}
                        className="flex w-full items-center gap-3 rounded-2xl border border-line bg-white p-3 text-left active:scale-[0.99]"
                      >
                        <span className="grid h-7 w-7 flex-none place-items-center rounded-lg border-2 border-brand bg-white" />
                        {i.image_url && (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={i.image_url} alt="" loading="lazy" className="h-10 w-10 flex-none rounded-lg object-contain" />
                        )}
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-[14px] font-bold">{i.product_name}</span>
                          <span className="block text-[11px] text-muted">
                            {[i.pack_size, i.quantity > 1 ? `×${i.quantity}` : null, i.promo_note].filter(Boolean).join(" · ")}
                          </span>
                        </span>
                        <span className="flex-none text-[14px] font-extrabold tabular-nums">{money(lineCost(i))}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}

            {g.done.length > 0 && (
              <ul className="mt-1 space-y-1">
                {g.done.map((i) => (
                  <li key={i.id}>
                    <button
                      type="button"
                      onClick={() => toggleCheck(i.id)}
                      aria-pressed
                      className="flex w-full items-center gap-3 rounded-xl px-3 py-1.5 text-left text-[#9aa39d]"
                    >
                      <span className="grid h-6 w-6 flex-none place-items-center rounded-md bg-brand text-white">
                        <Icon name="check" size={14} />
                      </span>
                      <s className="min-w-0 flex-1 truncate text-[13px]">{i.product_name}</s>
                      <s className="text-[12px] tabular-nums">{money(lineCost(i))}</s>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        ))}
      </div>

      {/* Progress bar, stays above the tab bar */}
      <div className="fixed inset-x-2 bottom-[86px] z-20 mx-auto max-w-md lg:bottom-4 lg:max-w-3xl">
        <div className="overflow-hidden rounded-2xl bg-brand text-white shadow-brand">
          <div className="h-1.5 bg-white/25">
            <div className="h-1.5 bg-white transition-all" style={{ width: `${(doneCount / items.length) * 100}%` }} />
          </div>
          <div className="flex items-center justify-between px-4 py-2.5 text-sm font-extrabold">
            <span>
              {doneCount}/{items.length} in the trolley
            </span>
            <span className="tabular-nums">
              {allDone ? `Total ${money(total)}` : `${money(leftCost)} to go · ${money(total)}`}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
