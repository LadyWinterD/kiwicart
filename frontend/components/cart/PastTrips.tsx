"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { CART_CHANGED, notifyCartChanged } from "@/hooks/useRecipesInCart";
import StoreBadge from "@/components/ui/StoreBadge";
import Icon from "@/components/ui/Icon";

interface TripItem {
  id: number;
  name: string;
  pack_size: string | null;
  price: number | null;
  quantity: number;
  image_url: string | null;
  store_name: string | null;
}

interface Trip {
  id: number;
  done_at: string; // UTC, "YYYY-MM-DD HH:MM:SS"
  total: number;
  items: TripItem[];
}

const when = (s: string) =>
  new Date(s.replace(" ", "T") + "Z").toLocaleDateString("en-NZ", { weekday: "short", day: "numeric", month: "short" });

function TripCard({ t }: { t: Trip }) {
  const [open, setOpen] = useState(false);
  const [state, setState] = useState<"idle" | "adding" | "added">("idle");
  const again = async () => {
    setState("adding");
    try {
      await api.buyTripAgain(t.id);
      notifyCartChanged();
      setState("added");
    } catch {
      setState("idle");
    }
  };
  return (
    <li className="overflow-hidden rounded-2xl border border-line bg-white">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-3.5 py-3 text-left"
      >
        <span className="grid h-9 w-9 flex-none place-items-center rounded-xl bg-brand-soft text-brand">
          <Icon name="check" size={18} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-[14px] font-extrabold">{when(t.done_at)}</span>
          <span className="block text-[11px] text-muted">
            {t.items.length} item{t.items.length === 1 ? "" : "s"} · ${t.total.toFixed(2)}
          </span>
        </span>
        <span className={`text-muted transition-transform ${open ? "rotate-180" : ""}`}>
          <Icon name="chevron-down" size={18} />
        </span>
      </button>
      {open && (
        <div className="border-t border-line px-3.5 pb-3 pt-2">
          <ul className="space-y-1.5">
            {t.items.map((i) => (
              <li key={i.id} className="flex items-center gap-2.5 text-[12px]">
                <span className="h-8 w-8 flex-none overflow-hidden rounded-md bg-white">
                  {i.image_url && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={i.image_url} alt="" loading="lazy" className="h-full w-full object-contain" />
                  )}
                </span>
                <span className="min-w-0 flex-1 truncate">
                  {i.name}
                  {i.quantity > 1 && <b> ×{i.quantity}</b>}
                </span>
                {i.store_name && <StoreBadge store={i.store_name} />}
                <span className="w-12 text-right font-bold tabular-nums">
                  {i.price != null ? `$${(i.price * i.quantity).toFixed(2)}` : ""}
                </span>
              </li>
            ))}
          </ul>
          <button
            type="button"
            onClick={again}
            disabled={state !== "idle"}
            className="mt-3 w-full rounded-xl bg-brand py-2.5 text-sm font-extrabold text-white disabled:bg-brand-soft disabled:text-brand-dark"
          >
            {state === "added" ? "✓ Added to your list" : state === "adding" ? "Adding…" : "🔁 Buy again"}
          </button>
        </div>
      )}
    </li>
  );
}

/** Finished shopping lists, folded by date. Open one to buy it all again. */
export default function PastTrips() {
  const [trips, setTrips] = useState<Trip[]>([]);
  const load = useCallback(() => {
    api.getTrips().then((t) => setTrips(t as Trip[])).catch(() => {});
  }, []);
  useEffect(() => {
    load();
    window.addEventListener(CART_CHANGED, load);
    return () => window.removeEventListener(CART_CHANGED, load);
  }, [load]);

  if (!trips.length) return null;
  return (
    <section className="mt-6">
      <h2 className="mb-2 text-base font-extrabold">Past shopping</h2>
      <ul className="space-y-2">
        {trips.map((t) => (
          <TripCard key={t.id} t={t} />
        ))}
      </ul>
    </section>
  );
}
