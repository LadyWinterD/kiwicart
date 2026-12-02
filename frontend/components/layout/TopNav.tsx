"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV_TABS } from "./BottomNav";

/** Tab links shown in the header on large screens (replaces the bottom bar). */
export default function TopNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Primary" className="hidden h-full items-center gap-1 lg:flex">
      {NAV_TABS.map((tab) => {
        const active = pathname.startsWith(tab.href);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            className={`relative flex h-full items-center px-5 text-sm font-bold transition-colors ${
              active ? "text-brand" : "text-[#667168] hover:text-brand"
            }`}
          >
            {tab.label}
            {active && (
              <span className="absolute inset-x-5 bottom-0 h-[3px] rounded-t bg-brand" />
            )}
          </Link>
        );
      })}
    </nav>
  );
}
