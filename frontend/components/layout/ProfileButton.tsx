"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import Icon from "@/components/ui/Icon";
import { getMember, MEMBER_CHANGED } from "@/lib/member";

/** Round avatar in the top bar: your initial once you joined the family, else a person icon. */
export default function ProfileButton() {
  const [name, setName] = useState<string | null>(null);
  useEffect(() => {
    const load = () => setName(getMember()?.name ?? null);
    load();
    window.addEventListener(MEMBER_CHANGED, load);
    return () => window.removeEventListener(MEMBER_CHANGED, load);
  }, []);
  return (
    <Link
      href="/account"
      aria-label={name ? `Profile: ${name}` : "Profile"}
      className="grid h-10 w-10 flex-none place-items-center rounded-full border border-line bg-brand-soft text-[15px] font-extrabold text-brand hover:border-brand/50"
    >
      {name ? name.charAt(0).toUpperCase() : <Icon name="user" size={20} />}
    </Link>
  );
}
