"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { api } from "@/lib/api";
import { getMember, setMember, MEMBER_CHANGED } from "@/lib/member";

/**
 * First visit on a phone: start a household of its own (no code to type), then show the app.
 * The join page always shows, so a phone can join a family instead.
 */
export default function FamilyGate({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const onJoin = pathname.startsWith("/join");

  useEffect(() => {
    const check = async () => {
      if (getMember()) return setReady(true);
      if (onJoin) return setReady(true);
      try {
        const r = (await api.startHousehold()) as { code: string };
        setMember({ code: r.code, name: "", id: null });
        setReady(true);
      } catch {
        setFailed(true);
      }
    };
    check();
    const again = () => setReady(!!getMember() || onJoin);
    window.addEventListener(MEMBER_CHANGED, again);
    return () => window.removeEventListener(MEMBER_CHANGED, again);
  }, [onJoin]);

  if (failed) return <p className="px-4 py-10 text-center text-sm text-muted">Couldn&apos;t reach KiwiCart. Try again soon.</p>;
  if (!ready) return null;
  return <>{children}</>;
}
