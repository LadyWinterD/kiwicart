"use client";

import { useEffect, useState } from "react";
import { useCart } from "@/hooks/useCart";
import PriceFixModal from "./PriceFixModal";
import Icon from "@/components/ui/Icon";
import Photo, { slotFor } from "@/components/ui/Photo";
import StoreBadge from "@/components/ui/StoreBadge";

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

export default function CartChecklist() {
  const {
    items,
    optimize,
    loading,
    refresh,
    toggleCheck,
    remove,
    runOptimize,
    checkedCount,
    total,
  } = useCart();

  // Track verified price overrides locally (productId → patch)
  const [verified, setVerified] = useState<Record<number, VerifiedPatch>>({});
  const [fixModal, setFixModal] = useState<{
    productId: number;
    productName: string;
    currentPrice: number;
  } | null>(null);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const groups = groupByAisle(items);
  const savings = optimize?.savings;

  if (loading && items.length === 0) {
    return <div className="p-4 text-sm text-muted">Loading cart…</div>;
  }

  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
        <span className="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-brand-soft text-brand">
          <Icon name="fridge" size={28} />
        </span>
        <p className="text-sm font-bold">Your cart is empty</p>
        <p className="mt-1 text-xs text-muted">Add a recipe from Discover to get started.</p>
      </div>
    );
  }

  // Item count per store for the split-basket breakdown
  const storeCounts: Record<string, number> = {};
  for (const a of optimize?.split_basket?.assignments ?? []) {
    storeCounts[a.store_name] = (storeCounts[a.store_name] ?? 0) + 1;
  }

  return (
    <div className="space-y-4">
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
              ${total.toFixed(2)}
            </p>
            <p className="text-[10px] font-semibold text-muted">
              {checkedCount}/{items.length} ticked
            </p>
          </div>
        </div>

        {optimize && optimize.one_stop && optimize.split_basket ? (
          <>
            <div className="mt-3 grid grid-cols-2 gap-2">
              <div className="rounded-xl border border-line bg-[#fbfcfb] p-2.5">
                <span className="text-[10px] font-bold text-muted">One-stop cheapest</span>
                <p className="mt-1 text-lg font-extrabold tabular-nums">
                  ${optimize.one_stop.total.toFixed(2)}
                </p>
                <p className="text-[10px] text-[#89938c]">{optimize.one_stop.store_name}</p>
              </div>
              <div className="rounded-xl border-[1.5px] border-brand bg-brand-soft p-2.5">
                <span className="flex items-center gap-1 text-[10px] font-bold text-brand-dark">
                  Optimal split basket <Icon name="check" size={12} />
                </span>
                <p className="mt-1 text-lg font-extrabold tabular-nums text-brand">
                  ${optimize.split_basket.total.toFixed(2)}
                </p>
                <p className="text-[10px] font-semibold text-brand-dark">
                  {savings && savings.nzd > 0
                    ? `Save $${savings.nzd.toFixed(2)} · ${savings.flat_whites} flat white${
                        savings.flat_whites === 1 ? "" : "s"
                      } ☕`
                    : "Best price per item"}
                </p>
              </div>
            </div>

            {Object.keys(storeCounts).length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-[#edf1ee] pt-2.5">
                {Object.entries(storeCounts).map(([store, count]) => (
                  <span key={store} className="flex items-center gap-1.5 text-[11px] text-[#7e8881]">
                    <StoreBadge store={store} />
                    {count} item{count === 1 ? "" : "s"}
                  </span>
                ))}
              </div>
            )}
          </>
        ) : null}

        <button
          onClick={runOptimize}
          className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl bg-brand py-2.5 text-xs font-extrabold text-white shadow-brand transition-opacity hover:opacity-90"
        >
          <Icon name="sparkles" size={14} /> Compare Store Prices
        </button>
      </article>

      {/* Aisle groups */}
      <section>
        <div className="mb-1 flex items-end justify-between">
          <div>
            <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#879189]">
              Optimal in-store route
            </span>
            <h2 className="text-base font-extrabold">Shopping checklist</h2>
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

                    <Photo
                      slot={slotFor(item.product_id ?? item.id)}
                      className="h-14 w-14 flex-none rounded-xl"
                    />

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
                      <p className="mt-0.5 text-[11px] text-muted">{item.pack_size}</p>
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
                      {item.product_id && (
                        <button
                          onClick={() =>
                            setFixModal({
                              productId: item.product_id!,
                              productName: item.product_name,
                              currentPrice: displayPrice ?? item.pack_price,
                            })
                          }
                          className="flex items-center gap-1 rounded-md px-1.5 py-1 text-[10px] font-bold text-[#7e8881] transition-colors hover:bg-brand-soft hover:text-brand"
                          title="Fix price"
                        >
                          <Icon name="edit" size={12} /> Fix
                        </button>
                      )}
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
