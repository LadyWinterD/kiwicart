"use client";

import { useState } from "react";
import StoreBadge from "@/components/ui/StoreBadge";
import type { StorePrice } from "@/components/radar/DealCard";

const CHAIN = (name: string) => {
  const n = name.toLowerCase();
  return n.includes("pak") ? "paknsave" : n.includes("wool") || n.includes("countdown") ? "woolworths" : "newworld";
};
export const branchOf = (name: string) => name.replace(/^(PAK'nSAVE|Woolworths|Countdown|New World)\s*/i, "");

function Row({ p, first, detail }: { p: StorePrice; first: boolean; detail: boolean }) {
  return (
    <li
      className={`px-1.5 py-1 ${first ? "" : "border-t border-line"} ${
        p.cheapest ? "bg-brand-soft font-extrabold text-brand-dark" : "text-ink"
      }`}
    >
      <div className="flex items-center justify-between gap-1">
        <span className="flex min-w-0 items-center gap-1">
          <StoreBadge store={p.store_name} />
          <span className="truncate text-[10px] font-semibold text-muted">
            {branchOf(p.store_name)}
            {!detail && p.distance_km != null && ` · ${p.distance_km} km`}
          </span>
        </span>
        {p.price == null ? (
          <span className="flex-none text-[10px] text-muted">not sold</span>
        ) : (
          <span className="flex-none text-right">
            {p.on_special && <span className="mr-0.5 text-accent">🏷</span>}${p.price.toFixed(2)}
            {p.cheapest && " ✓"}
          </span>
        )}
      </div>
      {detail && (p.address || p.distance_km != null) && (
        <p className="truncate text-[9px] font-medium text-muted">
          {p.distance_km != null && `${p.distance_km} km`}
          {p.address && p.distance_km != null && " · "}
          {p.address}
        </p>
      )}
    </li>
  );
}

/**
 * A product's price at every store in your area.
 * Folded: the cheapest store of each chain. "+N more stores" opens every store, with address.
 */
export default function StorePriceList({ prices, expanded = false }: { prices: StorePrice[]; expanded?: boolean }) {
  const [openState, setOpen] = useState(false);
  const open = expanded || openState;
  const sorted = [...prices].sort((a, b) => (a.price ?? 1e9) - (b.price ?? 1e9));
  const bestPerChain: StorePrice[] = [];
  const seen = new Set<string>();
  for (const p of sorted) {
    const c = CHAIN(p.store_name);
    if (!seen.has(c)) {
      seen.add(c);
      bestPerChain.push(p);
    }
  }
  const more = sorted.length - bestPerChain.length;
  const shown = open ? sorted : bestPerChain;
  if (!sorted.length) return null;
  return (
    <div className="mt-2">
      <ul className="overflow-hidden rounded-lg border border-line text-[11px] tabular-nums">
        {shown.map((p, i) => (
          <Row key={p.store_id} p={p} first={i === 0} detail={open} />
        ))}
      </ul>
      {more > 0 && !expanded && (
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          className="mt-1 text-[10px] font-extrabold text-brand"
        >
          {open ? "Show less ▲" : `+ ${more} more store${more === 1 ? "" : "s"} ›`}
        </button>
      )}
    </div>
  );
}
