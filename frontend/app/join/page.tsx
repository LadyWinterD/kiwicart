"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { getMember, setMember, savedName } from "@/lib/member";

function JoinForm() {
  const params = useSearchParams();
  const router = useRouter();
  const changed = params.get("changed") === "1";
  const [code, setCode] = useState((params.get("code") ?? "").toUpperCase());
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [hasOwn, setHasOwn] = useState(false);
  useEffect(() => {
    setName(savedName());
    setHasOwn(!!getMember() && !changed);
  }, [changed]);

  const join = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = (await api.joinFamily(code.trim(), name.trim())) as { code: string; name: string; id: number | null };
      setMember({ code: r.code, name: r.name, id: r.id });
      router.push("/cart");
    } catch (err) {
      const s = String(err);
      setError(
        s.includes("429") ? "Too many wrong codes. Try again in 15 minutes."
          : s.includes("403") ? "That code is not right."
            : "Couldn't join. Try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  const startOwn = async () => {
    setBusy(true);
    try {
      const r = (await api.startHousehold()) as { code: string };
      setMember({ code: r.code, name: savedName(), id: null });
      router.push("/");
    } catch {
      setError("Couldn't start a new list. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="px-4 pt-8">
      <div className="mx-auto max-w-sm rounded-2xl border border-line bg-white p-5 shadow-card">
        <p className="text-3xl">👨‍👩‍👧</p>
        <h1 className="mt-2 text-xl font-extrabold">Join your family&apos;s list</h1>
        <p className="mt-1 text-xs text-muted">
          {changed
            ? "Your family made a new code. Enter it to see your list again."
            : "Enter the code from your family. You will share one shopping list, area and stores."}
        </p>
        {hasOwn && (
          <p className="mt-2 rounded-lg bg-accent-soft px-2.5 py-2 text-[11px] font-bold text-accent">
            This phone will leave its own list and use the family&apos;s list.
          </p>
        )}
        <form onSubmit={join} className="mt-4 space-y-2.5">
          <input
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            placeholder="Family code"
            aria-label="Family code"
            maxLength={6}
            autoCapitalize="characters"
            className="w-full rounded-xl border border-line px-3 py-2.5 text-center font-mono text-xl font-extrabold tracking-[0.25em] focus:border-brand focus:outline-none"
          />
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Your name (optional), e.g. Dad"
            aria-label="Your name"
            maxLength={30}
            className="w-full rounded-xl border border-line px-3 py-2.5 text-sm focus:border-brand focus:outline-none"
          />
          {error && <p className="text-xs font-bold text-red-600">{error}</p>}
          <button
            type="submit"
            disabled={busy || code.trim().length < 6}
            className="w-full rounded-xl bg-brand py-3 text-sm font-extrabold text-white disabled:opacity-50"
          >
            {busy ? "Joining…" : "Join"}
          </button>
        </form>
        {(changed || !hasOwn) && (
          <button
            type="button"
            onClick={startOwn}
            disabled={busy}
            className="mt-3 w-full rounded-xl border border-line py-2.5 text-sm font-extrabold text-brand"
          >
            Start my own list instead
          </button>
        )}
        {hasOwn && (
          <button type="button" onClick={() => router.back()} className="mt-3 w-full text-sm font-bold text-muted">
            Cancel
          </button>
        )}
      </div>
    </div>
  );
}

export default function JoinPage() {
  return (
    <Suspense fallback={null}>
      <JoinForm />
    </Suspense>
  );
}
