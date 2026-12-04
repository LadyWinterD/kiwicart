"use client";

import { useEffect, useState } from "react";
import { useCart, Strategy } from "@/hooks/useCart";
import { api } from "@/lib/api";
import { CART_CHANGED, notifyCartChanged } from "@/hooks/useRecipesInCart";
import PriceFixModal from "./PriceFixModal";
import Icon from "@/components/ui/Icon";
import Photo, { slotFor } from "@/components/ui/Photo";
import StoreBadge from "@/components/ui/StoreBadge";
import { branchOf } from "@/components/ui/StorePriceList";

const AISLE_ORDER = ["Produce", "Meat", "Seafood", "Chilled", "Deli", "Pantry", "Pet"];

function groupByAisle(items: ReturnType<typeof useCart>["items"]) {
  const groups: Record<string, typeof items> = {};
  for (const item of items) {
    const aisle = item.aisle || "Other";
    if (!groups[aisle]) groups[aisle] = [];
    groups[aisle].push(item);
  }
  const sorted: Record<string, typeof items> = {};
  for (const a of [
    ...AISLE_ORDER,
    ...Object.keys(groups).filter((k) => !AISLE_ORDER.includes(k)),
  ]) {
    if (groups[a]) sorted[a] = groups[a];
  }
  return sorted;
}

interface VerifiedPatch {
  price: number;
  verifiedAt: string;
}

export default function CartChecklist({ onStartShopping }: { onStartShopping?: () => void } = {}) {
  const {
    items,
    optimize,
    loading,
    refresh,
    toggleCheck,
    remove,
    runOptimize,
    applyStrategy,
    moveLine,
    checkedCount,
    total,
  } = useCart();
  const [comparing, setComparing] = useState(false);
  const [applying, setApplying] = useState<string | null>(null);
  const [allStores, setAllStores] = useState(false);
  const [moving, setMoving] = useState<number | null>(null);

  const compareByLine = Object.fromEntries((optimize?.compare ?? []).map((r) => [r.line_id, r]));

  const move = async (itemId: number, storeId: number) => {
    setMoving(itemId);
    try {
      await moveLine(itemId, storeId);
    } finally {
      setMoving(null);
    }
  };

  // Compare as soon as the cart loads or changes (adds / removes)
  const lineKey = items.map((i) => i.id).join(",");
  useEffect(() => {
    if (!lineKey) return;
    setComparing(true);
    runOptimize().catch(() => {}).finally(() => setComparing(false));
  }, [lineKey, runOptimize]);

  const choose = async (s: Strategy) => {
    setApplying(s);
    try {
      await applyStrategy(s);
    } finally {
      setApplying(null);
    }
  };

  // Buy the whole cart at one store: every line switches to that store's price
  const chooseStore = async (storeId: number) => {
    setApplying(`store-${storeId}`);
    try {
      await applyStrategy("store", storeId);
    } finally {
      setApplying(null);
    }
  };

  // Track verified price overrides locally (productId → patch)
  const [verified, setVerified] = useState<Record<number, VerifiedPatch>>({});
  const [fixModal, setFixModal] = useState<{
    productId: number;
    productName: string;
    currentPrice: number;
  } | null>(null);

  useEffect(() => {
    refresh();
    // "Buy again" on a past trip (or a + List elsewhere) changes the list
    window.addEventListener(CART_CHANGED, refresh);
    return () => window.removeEventListener(CART_CHANGED, refresh);
  }, [refresh]);

  // Everything ticked: after a moment, fold the list into a dated trip
  const allDone = items.length > 0 && items.every((i) => i.checked);
  const [folding, setFolding] = useState(false);
  useEffect(() => {
    if (!allDone) return;
    setFolding(true);
    const t = setTimeout(async () => {
      try {
        await api.finishTrip();
      } catch { /* backend down: keep the list */ }
      await refresh();
      setFolding(false);
      notifyCartChanged();
    }, 1500);
    return () => {
      clearTimeout(t);
      setFolding(false);
    };
  }, [allDone, refresh]);

  const groups = groupByAisle(items);
  const savings = optimize?.savings;

  if (loading && items.length === 0) {
    return <div className="p-4 text-sm text-muted">Loading list…</div>;
  }

  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
        <span className="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-brand-soft text-brand">
          <Icon name="fridge" size={28} />
        </span>
        <p className="text-sm font-bold">Your shopping list is empty</p>
        <p className="mt-1 text-xs text-muted">Tap + List on a special in Shop, or add a recipe&apos;s ingredients.</p>
      </div>
    );
  }

  // Item count + cost per store for the split-basket breakdown
  const splitStores: Record<string, { count: number; total: number }> = {};
  for (const a of optimize?.split_basket?.assignments ?? []) {
    const s = (splitStores[a.store_name] ??= { count: 0, total: 0 });
    s.count += 1;
    s.total += a.price;
  }
  const active = optimize?.current?.strategy;
  const oneStop = optimize?.one_stop;
  const split = optimize?.split_basket;

  return (
    <div className="space-y-4">
      {folding && (
        <p className="animate-pulse rounded-2xl bg-brand px-4 py-3 text-center text-sm font-extrabold text-white shadow-brand">
          🎉 All done! Saving this trip…
        </p>
      )}
      {/* Smart price comparison */}
      <article className="rounded-2xl border border-line bg-white p-3.5 shadow-card">
        <div className="flex items-center justify-between">
          <div>
            <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#89938c]">
              Smart price comparison
            </span>
            <h2 className="mt-0.5 text-[15px] font-extrabold">
              Your {items.length}-item basket
            </h2>
          </div>
          <div className="text-right">
            <p className="text-lg font-extrabold tabular-nums text-brand-dark">
              ${(optimize?.current?.total ?? total).toFixed(2)}
            </p>
            <p className="text-[10px] font-semibold text-muted">
              {checkedCount}/{items.length} ticked
            </p>
          </div>
        </div>

        <p className="mt-3 text-[11px] font-bold text-muted">Where are you shopping? Tap a store.</p>

        {oneStop && split && optimize ? (
          <div className="mt-1.5 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {/* One button per store: the whole cart at that store's prices (cheapest first) */}
            {[...optimize.stores]
              .sort((a, b) => (a.total_if_chosen ?? a.total) - (b.total_if_chosen ?? b.total))
              .filter((s, i) => allStores || i < 3 || optimize.current?.store_id === s.store_id)
              .map((s) => {
              const on = optimize.current?.store_id === s.store_id;
              const all = s.missing.length === 0;
              const pay = s.total_if_chosen ?? s.total;
              const cheapestStore = optimize.stores.every((x) => (x.total_if_chosen ?? x.total) >= pay);
              return (
                <button
                  key={s.store_id}
                  type="button"
                  onClick={() => chooseStore(s.store_id)}
                  disabled={!!applying}
                  aria-pressed={on}
                  className={`rounded-xl border-2 p-2.5 text-left transition ${
                    on ? "border-brand bg-brand-soft" : "border-line bg-white hover:border-brand/50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <StoreBadge store={s.store_name} />
                    {on && <Icon name="check" size={13} className="text-brand" />}
                  </div>
                  <p className="mt-1 truncate text-[10px] text-muted">{branchOf(s.store_name)}</p>
                  <p className="mt-0.5 text-lg font-extrabold tabular-nums">${pay.toFixed(2)}</p>
                  <p className={`text-[10px] font-bold ${all ? "text-muted" : "text-accent"}`}>
                    {applying === `store-${s.store_id}`
                      ? "Switching…"
                      : !all
                      ? `${s.missing.length} item${s.missing.length === 1 ? "" : "s"} from another store`
                      : cheapestStore
                      ? "Cheapest single store"
                      : "Has everything"}
                  </p>
                </button>
              );
            })}

            {/* Cheapest mix of stores */}
            <button
              type="button"
              onClick={() => choose("split")}
              disabled={!!applying}
              aria-pressed={active === "split" && optimize.current?.store_id == null}
              className={`rounded-xl border-2 p-2.5 text-left transition ${
                active === "split" && optimize.current?.store_id == null
                  ? "border-brand bg-brand-soft"
                  : "border-line bg-white hover:border-brand/50"
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span className="text-[11px] font-extrabold">💰 Cheapest mix</span>
                {active === "split" && optimize.current?.store_id == null && (
                  <Icon name="check" size={13} className="text-brand" />
                )}
              </div>
              <p className="mt-1 truncate text-[10px] text-muted">
                {split.store_count} store{split.store_count === 1 ? "" : "s"}
              </p>
              <p className="mt-0.5 text-lg font-extrabold tabular-nums text-brand">${split.total.toFixed(2)}</p>
              <p className="text-[10px] font-bold text-brand-dark">
                {applying === "split" ? "Switching…" : savings && savings.nzd > 0 ? `Save $${savings.nzd.toFixed(2)}` : "Best price each"}
              </p>
            </button>
            {optimize.stores.length > 3 && (
              <button
                type="button"
                onClick={() => setAllStores((v) => !v)}
                className="col-span-2 text-left text-xs font-extrabold text-brand sm:col-span-4"
              >
                {allStores ? "Fewer stores ▲" : `More stores (${optimize.stores.length - 3}) ▼`}
              </button>
            )}
          </div>
        ) : (
          <p className="mt-2 text-center text-xs text-muted">
            {comparing ? "Comparing prices at your stores…" : "No prices to compare yet."}
          </p>
        )}

        {active === "custom" && (
          <p className="mt-2 text-[11px] text-muted">Your list is a mix right now. Tap an option to sort it.</p>
        )}
      </article>

      {/* Aisle groups */}
      <section>
        <div className="mb-1 flex items-end justify-between">
          <div>
            <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#879189]">
              Tap a store under an item to buy it there
            </span>
            <h2 className="text-base font-extrabold">Your items</h2>
          </div>
          <b className="text-xs text-brand">
            {checkedCount} / {items.length}
          </b>
        </div>

        {Object.entries(groups).map(([aisle, aisleItems]) => (
          <div key={aisle}>
            <p className="mb-1.5 ml-0.5 mt-3 text-[10px] font-extrabold uppercase tracking-[0.12em] text-[#919b94]">
              {aisle}
            </p>
            <div className="space-y-2">
              {aisleItems.map((item) => {
                const patch = item.product_id ? verified[item.product_id] : undefined;
                const displayPrice = patch?.price ?? item.pack_price;
                return (
                  <div
                    key={item.id}
                    className={`relative flex items-center gap-2.5 rounded-2xl border border-line bg-white p-2.5 transition-opacity ${
                      item.checked ? "opacity-60" : ""
                    }`}
                  >
                    {/* Checkbox */}
                    <button
                      onClick={() => toggleCheck(item.id)}
                      aria-label={`Check off ${item.product_name}`}
                      aria-pressed={item.checked}
                      className={`grid h-6 w-6 flex-none place-items-center rounded-md border-[1.5px] transition-colors ${
                        item.checked
                          ? "border-brand bg-brand text-white"
                          : "border-[#99b7a2] bg-white"
                      }`}
                    >
                      {item.checked && <Icon name="check" size={14} />}
                    </button>

                    {item.image_url ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={item.image_url}
                        alt=""
                        loading="lazy"
                        className="h-14 w-14 flex-none rounded-xl bg-white object-contain"
                      />
                    ) : (
                      <Photo slot={slotFor(item.product_id ?? item.id)} className="h-14 w-14 flex-none rounded-xl" />
                    )}

                    {/* Product info */}
                    <div className="min-w-0 flex-1">
                      <p
                        className={`line-clamp-2 pr-14 text-[13px] font-bold leading-snug ${
                          item.checked ? "line-through" : ""
                        }`}
                      >
                        {item.product_name}
                      </p>
                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        <strong className="text-xs tabular-nums text-brand-dark">
                          ${displayPrice?.toFixed(2)}
                        </strong>
                        {item.store_name && <StoreBadge store={item.store_name} />}
                        {item.is_special && item.discount_pct ? (
                          <span className="rounded-md bg-accent px-1.5 py-1 text-[10px] font-extrabold leading-none text-white">
                            -{item.discount_pct}%
                          </span>
                        ) : null}
                        {item.is_freezable && (
                          <span className="text-[10px] font-semibold text-info">🧊 freezable</span>
                        )}
                      </div>
                      <p className="mt-0.5 text-[11px] text-muted">
                        {[item.pack_size, item.promo_note].filter(Boolean).join(" · ")}
                        {item.added_by && (
                          <span className="ml-1 font-bold text-brand">· added by {item.added_by}</span>
                        )}
                      </p>

                      {/* The same item at each of your stores; tap one to buy it there */}
                      {(() => {
                        const row = compareByLine[item.id];
                        if (!row || !optimize?.stores) return null;
                        return (
                          <div className="mt-1.5 flex flex-wrap gap-1">
                            {/* the 3 cheapest stores for this item, plus the one it is at now */}
                            {optimize.stores
                              .filter((s) => row.options[String(s.store_id)])
                              .sort((a, b) => row.options[String(a.store_id)].price - row.options[String(b.store_id)].price)
                              .filter((s, i) => i < 3 || row.current_store_id === s.store_id)
                              .map((s) => {
                              const opt = row.options[String(s.store_id)];
                              const here = row.current_store_id === s.store_id;
                              const best = row.cheapest_store_id === s.store_id;
                              return (
                                <button
                                  key={s.store_id}
                                  type="button"
                                  disabled={here || moving === item.id}
                                  onClick={() => move(item.id, s.store_id)}
                                  title={`${opt.product_name}${opt.pack_size ? ` · ${opt.pack_size}` : ""}`}
                                  className={`flex items-center gap-1 rounded-lg border px-1.5 py-1 text-[11px] font-bold tabular-nums transition ${
                                    here ? "border-brand bg-brand-soft" : "border-line bg-white hover:border-brand/50"
                                  } ${best ? "text-brand-dark" : "text-ink"}`}
                                >
                                  <StoreBadge store={s.store_name} />
                                  <span className="text-[10px] font-semibold text-muted">{branchOf(s.store_name)}</span>
                                  ${opt.price.toFixed(2)}
                                  {best && <span className="text-[9px] font-extrabold text-brand">CHEAPEST</span>}
                                  {here && <Icon name="check" size={11} />}
                                </button>
                              );
                            })}
                          </div>
                        );
                      })()}
                      {patch && (
                        <span className="mt-1 flex w-max items-center gap-1 rounded-md bg-brand-soft px-1.5 py-1 text-[10px] font-bold text-brand">
                          Verified by neighbor <Icon name="check" size={10} />
                          <span className="font-medium text-[#7e8881]">
                            {new Date(patch.verifiedAt).toLocaleTimeString([], {
                              hour: "2-digit",
                              minute: "2-digit",
                            })}
                          </span>
                        </span>
                      )}
                    </div>

                    {/* Actions */}
                    <div className="absolute right-2 top-2 flex items-center gap-1">
                      <button
                        onClick={() => remove(item.id)}
                        aria-label={`Remove ${item.product_name}`}
                        className="grid h-6 w-6 place-items-center rounded-md text-lg leading-none text-[#c3cbc6] transition-colors hover:text-red-500"
                      >
                        ×
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </section>

      {/* Turn the cart into a shopping list (sits above the tab bar) */}
      {onStartShopping && (
        <>
          <div className="h-16" aria-hidden="true" />
          <div className="fixed inset-x-2 bottom-[86px] z-20 mx-auto max-w-md lg:bottom-4 lg:max-w-3xl">
            <button
              type="button"
              onClick={onStartShopping}
              className="flex w-full items-center justify-between rounded-2xl bg-brand px-4 py-3 text-white shadow-brand"
            >
              <span className="text-[15px] font-extrabold">🛒 Start shopping</span>
              <span className="text-sm font-bold tabular-nums">
                {items.length} item{items.length === 1 ? "" : "s"} · ${(optimize?.current?.total ?? total).toFixed(2)} →
              </span>
            </button>
          </div>
        </>
      )}

      {/* Price Fix Modal */}
      {fixModal && (
        <PriceFixModal
          productId={fixModal.productId}
          productName={fixModal.productName}
          currentPrice={fixModal.currentPrice}
          onClose={() => setFixModal(null)}
          onVerified={(price, verifiedAt) => {
            setVerified((prev) => ({
              ...prev,
              [fixModal.productId]: { price, verifiedAt },
            }));
            setFixModal(null);
          }}
        />
      )}
    </div>
  );
}
