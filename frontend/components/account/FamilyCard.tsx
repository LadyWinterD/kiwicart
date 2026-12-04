"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { getMember, setMember, Member } from "@/lib/member";

interface Family {
  code: string;
  members: { id: number; name: string }[];
  is_owner: boolean;
}

/** Family: share this household's list with the family code, or join another family. */
export default function FamilyCard() {
  const [family, setFamily] = useState<Family | null>(null);
  const [me, setMe] = useState<Member | null>(null);
  const [name, setName] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(() => {
    api.getFamily().then((f) => setFamily(f as Family)).catch(() => {});
  }, []);
  useEffect(() => {
    setMe(getMember());
    load();
  }, [load]);

  const saveName = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!me || !name.trim()) return;
    try {
      const r = (await api.setMyName(name.trim())) as { id: number; name: string };
      const m = { ...me, name: r.name, id: r.id };
      setMember(m);
      setMe(m);
      setName("");
      load();
    } catch {
      setMsg("Couldn't save. Try again.");
    }
  };

  const invite = async () => {
    if (!family) return;
    const link = `${window.location.origin}/join?code=${family.code}`;
    const text = `Join our KiwiCart shopping list. Code: ${family.code}`;
    try {
      if (navigator.share) await navigator.share({ title: "KiwiCart", text, url: link });
      else {
        await navigator.clipboard.writeText(`${text}\n${link}`);
        setMsg("Invite copied. Paste it into a message.");
      }
    } catch { /* closed */ }
  };

  const remove = async (id: number) => {
    await api.removeFamilyMember(id).catch(() => {});
    if (me?.id === id) {
      const m = { ...me, name: "", id: null };
      setMember(m);
      setMe(m);
    }
    load();
  };

  const newCode = async () => {
    try {
      const r = (await api.newFamilyCode()) as { code: string };
      // this phone keeps working with the new code; the others must join again
      const m = getMember();
      if (m) {
        setMember({ ...m, code: r.code });
        setMe({ ...m, code: r.code });
      }
    } catch { /* backend down */ }
    load();
    setMsg("New code made. Other phones must enter the new code.");
  };

  return (
    <section className="rounded-2xl border border-line bg-white p-4 shadow-card">
      <h2 className="text-[15px] font-extrabold">Family</h2>
      <p className="mb-3 text-xs text-muted">Share the code to use one shopping list, area and stores together.</p>

      {me?.name ? (
        <p className="mb-3 flex items-center gap-2 text-sm">
          <span className="grid h-8 w-8 place-items-center rounded-full bg-brand text-sm font-extrabold text-white">
            {me.name.charAt(0).toUpperCase()}
          </span>
          This phone is <b>{me.name}</b>
        </p>
      ) : (
        <form onSubmit={saveName} className="mb-3 flex gap-2">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Your name (optional), e.g. Mum"
            aria-label="Your name"
            maxLength={30}
            className="min-w-0 flex-1 rounded-xl border border-line px-3 py-2 text-sm focus:border-brand focus:outline-none"
          />
          <button
            type="submit"
            disabled={!name.trim()}
            className="rounded-xl bg-brand px-4 py-2 text-sm font-extrabold text-white disabled:opacity-50"
          >
            Save
          </button>
        </form>
      )}

      {family && (
        <>
          <div className="flex items-center justify-between gap-2 rounded-xl bg-brand-soft px-3 py-2.5">
            <div>
              <p className="text-[10px] font-extrabold uppercase tracking-wider text-brand">Family code</p>
              <p className="font-mono text-2xl font-extrabold tracking-[0.2em] text-brand-dark">{family.code}</p>
            </div>
            <button
              type="button"
              onClick={invite}
              className="rounded-xl bg-brand px-3.5 py-2 text-sm font-extrabold text-white"
            >
              📤 Invite
            </button>
          </div>

          {family.members.length > 0 && (
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {family.members.map((m) => (
                <li key={m.id} className="flex items-center gap-1 rounded-full border border-line py-1 pl-1 pr-2 text-xs font-bold">
                  <span className="grid h-6 w-6 place-items-center rounded-full bg-brand-soft text-[11px] text-brand">
                    {m.name.charAt(0).toUpperCase()}
                  </span>
                  {m.name}
                  <button
                    type="button"
                    onClick={() => remove(m.id)}
                    aria-label={`Remove ${m.name}`}
                    className="ml-0.5 text-[#c3cbc6] hover:text-red-500"
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}

          <div className="mt-3 flex items-center justify-between text-[11px] font-bold">
            <Link href="/join" className="text-brand underline">
              Join another family
            </Link>
            <button type="button" onClick={newCode} className="text-muted underline">
              Make a new code
            </button>
          </div>
        </>
      )}
      {msg && <p className="mt-2 text-xs font-bold text-brand-dark">{msg}</p>}
    </section>
  );
}
