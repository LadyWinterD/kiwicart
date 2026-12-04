"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useHousehold } from "@/hooks/useHousehold";
import { notifyCartChanged } from "@/hooks/useRecipesInCart";
import Icon from "@/components/ui/Icon";

interface Place {
  name: string;
  area: string;
  type: string;
  lat: number;
  lng: number;
}

/** Fired after the suburb (and so the stores) changed; pages reload their prices. */
export const STORES_CHANGED = "kiwicart:stores-changed";
/** Any page can fire this to open the suburb picker. */
export const OPEN_LOCATION = "kiwicart:open-location";

/** Top-bar suburb chip. Tapping it opens a search sheet with fuzzy suggestions. */
export default function LocationPicker() {
  const { household, updateHousehold } = useHousehold();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Place[]>([]);
  const [active, setActive] = useState(0);
  const [saving, setSaving] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onOpen = () => setOpen(true);
    window.addEventListener(OPEN_LOCATION, onOpen);
    return () => window.removeEventListener(OPEN_LOCATION, onOpen);
  }, []);

  useEffect(() => {
    if (open) {
      setQuery("");
      setResults([]);
      setError(null);
      setTimeout(() => inputRef.current?.focus(), 50);
    }
  }, [open]);

  // Debounced suggestions
  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setResults([]);
      return;
    }
    const t = setTimeout(() => {
      api
        .getPlaces(q)
        .then((r) => {
          setResults(r as Place[]);
          setActive(0);
        })
        .catch(() => setResults([]))
        .finally(() => setSearched(q));
    }, 150);
    return () => clearTimeout(t);
  }, [query]);

  const choose = async (p: Place) => {
    setSaving(p.name);
    setError(null);
    try {
      await api.putLocation({ name: p.name, area: p.area, lat: p.lat, lng: p.lng });
      updateHousehold({ suburb: p.name, city: p.area });
      // recipes and the list were priced at the old stores
      sessionStorage.removeItem("kiwicart_recipes_state");
      notifyCartChanged();
      window.dispatchEvent(new Event(STORES_CHANGED));
      setOpen(false);
    } catch {
      setError("Couldn't change the area. Please try again.");
    } finally {
      setSaving(null);
    }
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((i) => Math.min(i + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter" && results[active]) {
      e.preventDefault();
      choose(results[active]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const hasSuburb = !!household.suburb;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`flex max-w-[60vw] items-center gap-1.5 rounded-full px-3 py-2 text-sm font-bold transition-colors ${
          hasSuburb
            ? "bg-brand-soft text-brand-dark hover:bg-[#dcf7e8]"
            : "bg-brand text-white shadow-brand"
        }`}
        aria-label={hasSuburb ? `Suburb: ${household.suburb}. Change` : "Set your suburb"}
      >
        <Icon name="pin" size={16} />
        <span className="truncate">{hasSuburb ? household.suburb : "Set your suburb"}</span>
        <Icon name="chevron-down" size={14} />
      </button>

      {open && (
        <div className="fixed inset-0 z-40 bg-ink/40 backdrop-blur-sm" onClick={() => setOpen(false)} />
      )}

      {open && (
        <div
          role="dialog"
          aria-label="Choose your suburb"
          className="fixed inset-x-0 top-0 z-50 mx-auto max-w-md rounded-b-[24px] bg-canvas p-4 shadow-2xl lg:top-16 lg:rounded-[24px]"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-extrabold">Where do you shop?</h2>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close"
              className="grid h-9 w-9 place-items-center rounded-full border border-line bg-white text-[#78817b] hover:text-ink"
            >
              <Icon name="x" size={16} />
            </button>
          </div>
          <p className="mt-0.5 text-xs text-muted">
            We use the nearest PAK&apos;nSAVE, Woolworths and New World.
          </p>

          <div className="relative mt-3">
            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-brand">
              <Icon name="pin" size={18} />
            </span>
            <input
              ref={inputRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={onKey}
              placeholder="Type your suburb, e.g. Kilbirnie"
              role="combobox"
              aria-expanded={results.length > 0}
              aria-controls="suburb-list"
              aria-autocomplete="list"
              className="w-full rounded-xl border-2 border-brand bg-white py-3 pl-10 pr-3 text-[15px] font-semibold text-ink placeholder:font-medium placeholder:text-[#98a19b] focus:outline-none focus:ring-2 focus:ring-brand/30"
            />
          </div>

          {results.length > 0 && (
            <ul
              id="suburb-list"
              role="listbox"
              className="mt-2 max-h-[50vh] overflow-y-auto rounded-xl border border-line bg-white shadow-card"
            >
              {results.map((p, i) => (
                <li key={`${p.name}-${p.area}-${i}`} role="option" aria-selected={i === active}>
                  <button
                    type="button"
                    disabled={!!saving}
                    onMouseEnter={() => setActive(i)}
                    onClick={() => choose(p)}
                    className={`flex w-full items-center justify-between gap-2 px-3 py-3 text-left text-sm ${
                      i === active ? "bg-brand-soft text-brand-dark" : "text-ink"
                    } ${i > 0 ? "border-t border-line" : ""}`}
                  >
                    <span>
                      <b>{p.name}</b>
                      {p.area && <span className="text-muted">, {p.area}</span>}
                    </span>
                    {saving === p.name && (
                      <span className="text-xs font-bold text-brand">Finding stores…</span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}

          {query.trim().length >= 2 && searched === query.trim() && results.length === 0 && (
            <p className="mt-3 text-sm text-muted">No suburb found. Check the spelling.</p>
          )}
          {error && <p className="mt-3 text-sm font-bold text-red-600">{error}</p>}
        </div>
      )}
    </>
  );
}
