"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV_TABS, Badge, isActive, GO_HOME } from "./BottomNav";
import { useNavBadges } from "@/hooks/useNavBadges";

/** Tab links shown in the header on large screens (replaces the bottom bar). */
export default function TopNav() {
  const pathname = usePathname();
  const badges = useNavBadges();
  return (
    <nav aria-label="Primary" className="hidden h-full items-center gap-1 lg:flex">
      {NAV_TABS.map((tab) => {
        const active = isActive(pathname, tab.href);
        const n = tab.badge ? badges[tab.badge] : 0;
        return (
          <Link
            key={tab.href}
            href={tab.href}
            onClick={() => tab.href === "/" && window.dispatchEvent(new Event(GO_HOME))}
            className={`relative flex h-full items-center px-5 text-sm font-bold transition-colors ${
              active ? "text-brand" : "text-[#667168] hover:text-brand"
            }`}
          >
            <span className="relative">
              {tab.label}
              {tab.badge && <Badge n={n} tone={tab.badge} />}
            </span>
            {active && <span className="absolute inset-x-5 bottom-0 h-[3px] rounded-t bg-brand" />}
          </Link>
        );
      })}
    </nav>
  );
}
