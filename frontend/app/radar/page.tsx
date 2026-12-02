"use client";

import { useState, useEffect, useCallback } from "react";
import DealCard, { Deal } from "@/components/radar/DealCard";
import FavoritesWatchlist from "@/components/radar/FavoritesWatchlist";
import Icon from "@/components/ui/Icon";
import { api } from "@/lib/api";

type Tab = "deals" | "favorites";

interface DigestItem {
  name: string;
  store_name: string;
  pack_price: number;
  discount_pct: number;
}

interface AlertResult {
  simulated: boolean;
  sent: boolean;
  provider: string;
  matches: DigestItem[];
  matches_count: number;
  reason?: string;
  preview?: string;
}

export default function RadarPage() {
  const [tab, setTab] = useState<Tab>("deals");
  const [deals, setDeals] = useState<Deal[]>([]);
  const [digest, setDigest] = useState<DigestItem[]>([]);
  const [hearted, setHearted] = useState<Set<string>>(new Set());
  const [scanning, setScanning] = useState(false);
  const [scanResult, setScanResult] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [simulatingAlert, setSimulatingAlert] = useState(false);
  const [alertToast, setAlertToast] = useState<AlertResult | null>(null);

  const loadDeals = useCallback(async () => {
    setLoading(true);
    try {
      const [dealsData, digestData] = await Promise.all([
        api.getSpecials() as Promise<Deal[]>,
        api.getSpecialsDigest() as Promise<DigestItem[]>,
      ]);
      setDeals(dealsData);
      setDigest(digestData);
    } catch {
      // backend not running
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDeals();
  }, [loadDeals]);

  const runLiveScan = async () => {
    setScanning(true);
    setScanResult(null);
    try {
      const result = await api.postSpecialsScan() as { message: string; chains_live: number };
      setScanResult(result.message ?? "Scan complete");
      await loadDeals();
    } catch {
      setScanResult("Scan failed — check backend connection");
    } finally {
      setScanning(false);
    }
  };

  const toggleHeart = async (deal: Deal) => {
    const key = `item-${deal.id}`;
    if (hearted.has(key)) {
      setHearted((prev) => { const n = new Set(prev); n.delete(key); return n; });
      // Find and delete from API
      try {
        const favs = await api.getFavorites() as { id: number; name: string }[];
        const fav = favs.find((f) => f.name === deal.name);
        if (fav) await api.deleteFavorite(fav.id);
      } catch { /* silent */ }
    } else {
      setHearted((prev) => new Set(prev).add(key));
      await api.postFavorite({ type: "item", ref_id: deal.id, name: deal.name }).catch(() => {});
    }
  };

  const simulateAlert = async () => {
    setSimulatingAlert(true);
    try {
      const res = await fetch("/api/favorites/alert/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      const data: AlertResult = await res.json();
      setAlertToast(data);
      setTimeout(() => setAlertToast(null), 8000);
    } catch {
      /* silent */
    } finally {
      setSimulatingAlert(false);
    }
  };

  return (
    <div className="px-4 pb-4 pt-4">
      {/* Alert simulate toast */}
      {alertToast && (
        <div className="pointer-events-none fixed inset-x-0 top-20 z-50 flex justify-center px-4">
          <div className="pointer-events-auto w-full max-w-sm rounded-2xl bg-accent px-4 py-3 text-sm font-bold text-white shadow-xl">
            <div className="mb-1 flex items-center justify-between">
              <span>📬 Deal Alert Simulated!</span>
              <button
                onClick={() => setAlertToast(null)}
                aria-label="Dismiss"
                className="ml-3 text-white/70 hover:text-white"
              >
                ×
              </button>
            </div>
            <p className="text-xs font-medium text-orange-50">
              {alertToast.sent
                ? `✓ Email sent via ${alertToast.provider} to demo@kiwicart.app`
                : `In-app only (add RESEND_API_KEY to send real email)`}
            </p>
            <p className="mt-0.5 text-xs font-medium text-orange-50">
              {alertToast.matches_count} deal{alertToast.matches_count !== 1 ? "s" : ""} matched your watchlist
            </p>
          </div>
        </div>
      )}

      {/* Header */}
      <header className="flex items-center justify-between">
        <div>
          <p className="text-[11px] font-extrabold uppercase tracking-wide text-brand">
            Wellington · live specials
          </p>
          <h1 className="text-xl font-extrabold leading-tight">Daily Deal Radar</h1>
        </div>
        <span className="grid h-10 w-10 place-items-center rounded-full border border-[#fed7aa] bg-accent-soft text-accent">
          <Icon name="radar" size={20} />
        </span>
      </header>

      {/* Live scan */}
      <button
        onClick={runLiveScan}
        disabled={scanning}
        className="mt-3 flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-brand text-xs font-extrabold text-white shadow-brand transition-opacity hover:opacity-90 disabled:opacity-60"
      >
        {scanning ? (
          <>
            <span className="animate-spin">⏳</span> Scanning 3 stores…
          </>
        ) : (
          <>
            ⚡ Run Live Deal Scan
          </>
        )}
      </button>

      {scanResult && (
        <p className="mt-2 rounded-lg bg-brand-soft px-3 py-2 text-xs font-bold text-brand-dark">
          ✓ {scanResult}
        </p>
      )}

      {/* Digest banner */}
      {digest.length > 0 && !scanning && (
        <article className="mt-3 rounded-2xl border border-[#ffdfc5] border-l-4 border-l-accent bg-accent-soft p-3">
          <span className="text-[10px] font-extrabold uppercase tracking-wider text-accent">
            Daily deal digest · top {digest.length}
          </span>
          <div className="no-scrollbar -mx-1 mt-2 flex gap-2 overflow-x-auto px-1 pb-0.5">
            {digest.map((d, i) => (
              <div
                key={i}
                className="flex-none rounded-xl border border-[#ffdfc5] bg-white px-3 py-2 text-xs"
              >
                <p className="max-w-[140px] truncate font-bold">{d.name}</p>
                <p className="mt-0.5 font-extrabold text-accent">-{d.discount_pct}%</p>
              </div>
            ))}
          </div>
        </article>
      )}

      {/* Sub-tabs */}
      <div
        role="tablist"
        className="mt-4 grid grid-cols-2 gap-1 rounded-2xl border border-line bg-white p-1 shadow-card"
      >
        <button
          role="tab"
          aria-selected={tab === "deals"}
          onClick={() => setTab("deals")}
          className={`rounded-xl py-2.5 text-xs font-extrabold transition-colors ${
            tab === "deals" ? "bg-brand text-white shadow-brand" : "text-[#667168] hover:text-brand"
          }`}
        >
          🏷 Today&apos;s Deals {deals.length > 0 && `(${deals.length})`}
        </button>
        <button
          role="tab"
          aria-selected={tab === "favorites"}
          onClick={() => setTab("favorites")}
          className={`rounded-xl py-2.5 text-xs font-extrabold transition-colors ${
            tab === "favorites" ? "bg-brand text-white shadow-brand" : "text-[#667168] hover:text-brand"
          }`}
        >
          ❤ My Watchlist
        </button>
      </div>

      {/* Deals tab */}
      {tab === "deals" && (
        <div className="mt-4">
          {loading && <p className="py-8 text-center text-sm text-muted">Loading deals…</p>}
          {!loading && deals.length === 0 && (
            <div className="rounded-2xl border border-dashed border-[#cfe8d7] bg-white px-4 py-10 text-center">
              <span className="mx-auto mb-3 grid h-14 w-14 place-items-center rounded-2xl bg-brand-soft text-brand">
                <Icon name="radar" size={28} />
              </span>
              <p className="text-sm font-bold">No deals yet</p>
              <p className="mt-1 text-xs text-muted">
                Tap ⚡ Run Live Deal Scan to fetch today&apos;s specials.
              </p>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            {deals.map((deal) => (
              <DealCard
                key={deal.id}
                deal={deal}
                hearted={hearted.has(`item-${deal.id}`)}
                onHeart={toggleHeart}
              />
            ))}
          </div>
        </div>
      )}

      {/* Favorites tab */}
      {tab === "favorites" && (
        <div className="mt-4">
          <FavoritesWatchlist
            onSimulateAlert={simulateAlert}
            simulatingAlert={simulatingAlert}
          />
        </div>
      )}
    </div>
  );
}