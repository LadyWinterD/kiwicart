"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import type { StorePrice } from "@/components/radar/DealCard";
import StoreBadge from "@/components/ui/StoreBadge";
import { branchOf } from "@/components/ui/StorePriceList";
import Icon from "@/components/ui/Icon";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";

interface Product {
  id: number;
  name: string;
  brand: string | null;
  pack_size: string | null;
  image_url: string | null;
  prices: StorePrice[];
  tip: string | null;
}

interface Row {
  catalog_id: number;
  store_id: number;
  store_name: string;
  name: string;
  pack_size: string | null;
  image_url: string | null;
  price: number;
  was_price: number | null;
  promo_note: string | null;
  cost_for_need?: number;
  address?: string | null;
  distance_km?: number | null;
}

/** One line: picture, name, size, store, price, + Cart. */
function ListRow({ r, need, cheapest }: { r: Row; need: string; cheapest: boolean }) {
  const [state, setState] = useState<"idle" | "adding" | "added">("idle");
  const add = async () => {
    setState("adding");
    try {
      await api.postCartAddDeal(r.catalog_id, r.store_id);
      notifyCartChanged();
      setState("added");
    } catch {
      setState("idle");
    }
  };
  return (
    <li className={`flex items-center gap-2.5 px-3 py-2.5 ${cheapest ? "bg-brand-soft" : ""}`}>
      <div className="h-12 w-12 flex-none overflow-hidden rounded-lg bg-white">
        {r.image_url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={r.image_url} alt="" loading="lazy" className="h-full w-full object-contain" />
        )}
      </div>
      <div className="min-w-0 flex-1">
        {/* the store: chain, branch, distance, address */}
        <div className="flex items-center gap-1.5">
          <StoreBadge store={r.store_name} />
          <span className="truncate text-[13px] font-extrabold">{branchOf(r.store_name) || r.store_name}</span>
          {r.distance_km != null && (
            <span className="flex-none text-[11px] font-bold tabular-nums text-muted">{r.distance_km} km</span>
          )}
        </div>
        {r.address && <p className="truncate text-[11px] text-muted">📍 {r.address}</p>}
        <p className="mt-0.5 truncate text-[11px] text-muted">
          {r.name}
          {r.pack_size && ` · ${r.pack_size}`}
        </p>
        <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
          {r.promo_note && <span className="font-bold text-accent">{r.promo_note}</span>}
          {cheapest && <span className="font-extrabold text-brand">CHEAPEST</span>}
        </div>
      </div>
      <div className="flex-none text-right tabular-nums">
        <p className="text-[14px] font-extrabold">${r.price.toFixed(2)}</p>
        {r.was_price && <s className="text-[10px] text-[#99a19c]">${r.was_price.toFixed(2)}</s>}
        {need && r.cost_for_need != null && Math.abs(r.cost_for_need - r.price) > 0.01 && (
          <p className="text-[10px] text-muted">
            ${r.cost_for_need.toFixed(2)} for {need}
          </p>
        )}
      </div>
      <button
        type="button"
        onClick={add}
        disabled={state !== "idle"}
        className="flex-none rounded-lg bg-brand px-2.5 py-2 text-[11px] font-extrabold text-white disabled:bg-brand-soft disabled:text-brand-dark"
      >
        {state === "added" ? "✓ Added" : state === "adding" ? "…" : "+ List"}
      </button>
    </li>
  );
}

function ProductView() {
  const params = useSearchParams();
  const router = useRouter();
  const q = params.get("q") ?? "";
  const need = params.get("need") ?? "";
  const id = params.get("id") ? Number(params.get("id")) : null;
  const [rows, setRows] = useState<Row[]>([]);
  const [approx, setApprox] = useState(false);
  const [product, setProduct] = useState<Product | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    if (q) {
      // From a recipe: every matching product at your stores, cheapest for the amount first
      api
        .findCatalog(q, need)
        .then((r) => {
          const d = r as { matches: Row[]; approx: boolean };
          setRows(d.matches);
          setApprox(d.approx);
        })
        .catch(() => setRows([]))
        .finally(() => setLoading(false));
    } else if (id) {
      // From a Shop card: this product at each of your stores
      api
        .getCatalogProduct(id)
        .then((p) => {
          const prod = p as Product;
          setProduct(prod);
          setRows(
            prod.prices
              .filter((x) => x.price != null && x.catalog_id)
              .map((x) => ({
                catalog_id: x.catalog_id!,
                store_id: x.store_id,
                store_name: x.store_name,
                name: x.product_name ?? prod.name,
                pack_size: x.pack_size,
                image_url: prod.image_url,
                price: x.price!,
                was_price: x.was_price,
                promo_note: x.promo_note,
                address: x.address,
                distance_km: x.distance_km,
              }))
              .sort((a, b) => a.price - b.price),
          );
        })
        .catch(() => setRows([]))
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, [q, need, id]);

  const low = rows.length ? Math.min(...rows.map((r) => r.cost_for_need ?? r.price)) : null;

  return (
    <div className="px-4 pb-6 pt-4">
      <button type="button" onClick={() => router.back()} className="mb-3 text-sm font-extrabold text-brand">
        ← Back
      </button>

      <header className="mb-3 flex items-center gap-3">
        {!q && product?.image_url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={product.image_url} alt="" className="h-16 w-16 flex-none rounded-xl border border-line bg-white object-contain" />
        )}
        <div className="min-w-0">
          <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">{q ? "For your recipe" : "Compare stores"}</p>
          <h1 className="text-lg font-extrabold capitalize leading-tight">{q || product?.name || "Product"}</h1>
          <p className="text-xs text-muted">{q ? (need ? `You need ${need}` : "") : product?.pack_size}</p>
        </div>
      </header>

      {product?.tip && !q && (
        <p className="mb-3 rounded-xl bg-info-soft px-3 py-2 text-[12px] font-bold text-info">{product.tip}</p>
      )}

      {approx && rows.length > 0 && (
        <p className="mb-2 rounded-xl bg-accent-soft px-3 py-2 text-[12px] font-bold text-accent">
          No exact match for “{q}”. These are the closest products.
        </p>
      )}

      {loading ? (
        <p className="py-10 text-center text-sm text-muted">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-line bg-white py-10 text-center text-sm text-muted">
          Not found at your stores.
        </p>
      ) : (
        <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-white shadow-card">
          {rows.map((r) => (
            <ListRow
              key={`${r.catalog_id}-${r.store_id}`}
              r={r}
              need={need}
              cheapest={low != null && (r.cost_for_need ?? r.price) === low}
            />
          ))}
        </ul>
      )}

      {rows.length > 0 && (
        <p className="mt-2 flex items-center gap-1 text-[11px] text-muted">
          <Icon name="check" size={11} /> Prices from your 3 stores, updated daily.
        </p>
      )}
    </div>
  );
}

export default function ProductPage() {
  return (
    <Suspense fallback={<p className="py-10 text-center text-sm text-muted">Loading…</p>}>
      <ProductView />
    </Suspense>
  );
}
