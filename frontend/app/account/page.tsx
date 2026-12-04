"use client";

import Link from "next/link";
import { useHousehold } from "@/hooks/useHousehold";
import Icon from "@/components/ui/Icon";
import FamilyCard from "@/components/account/FamilyCard";
import StoresCard from "@/components/account/StoresCard";

/**
 * My household (the round avatar in the top bar): who shares the list, and which stores.
 * No accounts: the family code links phones to one shopping list.
 */
export default function AccountPage() {
  const { household } = useHousehold();

  return (
    <div className="space-y-3 px-4 pt-4">
      <div className="flex items-center gap-3">
        <span className="grid h-12 w-12 place-items-center rounded-full bg-brand-soft text-2xl">🏠</span>
        <div>
          <h1 className="text-xl font-extrabold leading-tight">My household</h1>
          <p className="text-xs text-muted">Your family and your stores. No password needed.</p>
        </div>
      </div>

      <FamilyCard />
      <StoresCard suburb={household.suburb} />

      <Link
        href="/"
        className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-brand py-3 text-sm font-extrabold text-white shadow-brand hover:opacity-90"
      >
        <Icon name="check" size={16} /> Done
      </Link>
    </div>
  );
}
