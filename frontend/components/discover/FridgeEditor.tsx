"use client";

import { useState } from "react";
import Icon from "@/components/ui/Icon";

export interface FridgeEntry {
  name: string;
  quantity?: string;
}

interface Props {
  items: FridgeEntry[];
  onChange: (items: FridgeEntry[]) => void;
}

/** Editable fridge list: the scan is only a guess, so the user can fix, add and remove. */
export default function FridgeEditor({ items, onChange }: Props) {
  const [name, setName] = useState("");
  const [qty, setQty] = useState("");
  const [editing, setEditing] = useState<number | null>(null);

  const add = (e: React.FormEvent) => {
    e.preventDefault();
    const n = name.trim();
    if (!n) return;
    onChange([...items, { name: n, quantity: qty.trim() }]);
    setName("");
    setQty("");
  };

  const update = (i: number, patch: Partial<FridgeEntry>) =>
    onChange(items.map((it, j) => (j === i ? { ...it, ...patch } : it)));

  return (
    <div className="mt-2 rounded-xl border border-line bg-canvas p-2.5">
      {items.length === 0 ? (
        <p className="text-[12px] text-muted">
          Your fridge list is empty. Add a few things below, or scan your fridge on the Fridge &amp; Cart tab.
        </p>
      ) : (
        <ul className="flex flex-wrap gap-1.5">
          {items.map((it, i) =>
            editing === i ? (
              <li key={i} className="flex items-center gap-1 rounded-full border border-brand bg-white px-2 py-1">
                <input
                  value={it.name}
                  onChange={(e) => update(i, { name: e.target.value })}
                  aria-label="Item name"
                  className="w-24 bg-transparent text-xs font-bold text-ink focus:outline-none"
                  autoFocus
                />
                <input
                  value={it.quantity ?? ""}
                  onChange={(e) => update(i, { quantity: e.target.value })}
                  placeholder="amount"
                  aria-label="Amount"
                  className="w-14 bg-transparent text-xs text-muted focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setEditing(null)}
                  aria-label="Done editing"
                  className="grid h-5 w-5 place-items-center rounded-full bg-brand text-white"
                >
                  <Icon name="check" size={11} />
                </button>
              </li>
            ) : (
              <li
                key={i}
                className="flex items-center gap-1 rounded-full border border-[#cfe8d7] bg-brand-soft py-1 pl-2.5 pr-1 text-xs font-bold text-brand-dark"
              >
                <button type="button" onClick={() => setEditing(i)} title="Tap to edit" className="text-left">
                  {it.name}
                  {it.quantity && <span className="font-medium text-[#6b9a7a]"> · {it.quantity}</span>}
                </button>
                <button
                  type="button"
                  onClick={() => onChange(items.filter((_, j) => j !== i))}
                  aria-label={`Remove ${it.name}`}
                  className="grid h-5 w-5 place-items-center rounded-full text-[#6b9a7a] hover:bg-white hover:text-red-500"
                >
                  <Icon name="x" size={11} />
                </button>
              </li>
            ),
          )}
        </ul>
      )}

      <form onSubmit={add} className="mt-2 flex gap-1.5">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Add an item, e.g. carrots"
          aria-label="New fridge item"
          className="min-w-0 flex-1 rounded-lg border border-line bg-white px-2.5 py-2 text-xs font-semibold text-ink placeholder:font-medium placeholder:text-[#98a19b] focus:border-brand focus:outline-none"
        />
        <input
          value={qty}
          onChange={(e) => setQty(e.target.value)}
          placeholder="Amount"
          aria-label="Amount"
          className="w-20 rounded-lg border border-line bg-white px-2 py-2 text-xs text-ink placeholder:text-[#98a19b] focus:border-brand focus:outline-none"
        />
        <button
          type="submit"
          className="flex items-center gap-1 rounded-lg bg-brand px-3 text-xs font-extrabold text-white"
        >
          <Icon name="plus" size={12} /> Add
        </button>
      </form>
      {items.length > 0 && <p className="mt-1.5 text-[10px] text-muted">Tap an item to fix its name or amount.</p>}
    </div>
  );
}
