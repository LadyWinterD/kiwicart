"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Icon, { IconName } from "@/components/ui/Icon";

export const NAV_TABS: { href: string; label: string; icon: IconName }[] = [
  { href: "/discover", label: "Discover", icon: "search" },
  { href: "/fridge", label: "Fridge & Cart", icon: "fridge" },
  { href: "/radar", label: "Deal Radar", icon: "radar" },
];

/** Floating bottom tab bar (mobile). Hidden on large screens, where TopNav is used. */
export default function BottomNav() {
  const pathname = usePathname();

  return (
    <nav
      aria-label="Primary"
      className="fixed inset-x-2 bottom-2 z-30 mx-auto grid max-w-md grid-cols-3 rounded-[22px_22px_32px_32px] border border-line/90 bg-white/90 px-2 pb-1.5 pt-1.5 shadow-[0_-7px_22px_rgba(25,49,33,0.08)] backdrop-blur-md lg:hidden"
    >
      {NAV_TABS.map((tab) => {
        const active = pathname.startsWith(tab.href);
        return (
          <Link
            key={tab.href}
            href={tab.href}
            className={`flex flex-col items-center justify-center gap-0.5 py-1 text-[11px] font-bold transition-colors ${
              active ? "text-brand" : "text-[#8a958d] hover:text-brand"
            }`}
          >
            <span
              className={`grid h-7 w-10 place-items-center rounded-xl ${
                active ? "bg-[#e7f6eb]" : ""
              }`}
            >
              <Icon name={tab.icon} size={21} />
            </span>
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
