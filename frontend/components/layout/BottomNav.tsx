"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import Icon, { IconName } from "@/components/ui/Icon";
import { useNavBadges } from "@/hooks/useNavBadges";

/** Tapping Home while already on the home page: clear the search and filters, back to the top. */
export const GO_HOME = "kiwicart:go-home";

export const NAV_TABS: { href: string; label: string; icon: IconName; badge?: "cart" | "radar" }[] = [
  { href: "/", label: "Home", icon: "home" },
  { href: "/discover", label: "Recipes", icon: "sparkles" },
  { href: "/cart", label: "Shopping list", icon: "cart", badge: "cart" },
  { href: "/radar", label: "Favourites", icon: "heart", badge: "radar" },
];

export function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

export function Badge({ n, tone }: { n: number; tone: "cart" | "radar" }) {
  if (!n) return null;
  return (
    <span
      className={`absolute -right-1.5 -top-1 grid h-[18px] min-w-[18px] place-items-center rounded-full px-1 text-[10px] font-extrabold leading-none text-white ${
        tone === "radar" ? "bg-red-500" : "bg-brand"
      }`}
    >
      {n > 99 ? "99+" : n}
    </span>
  );
}

/** Floating bottom tab bar (mobile). Hidden on large screens, where TopNav is used. */
export default function BottomNav() {
  const pathname = usePathname();
  const badges = useNavBadges();

  return (
    <nav
      aria-label="Primary"
      className="fixed inset-x-2 bottom-2 z-30 mx-auto grid max-w-md grid-cols-4 rounded-[22px_22px_32px_32px] border border-line/90 bg-white/90 px-2 pb-1.5 pt-1.5 shadow-[0_-7px_22px_rgba(25,49,33,0.08)] backdrop-blur-md lg:hidden"
    >
      {NAV_TABS.map((tab) => {
        const active = isActive(pathname, tab.href);
        const n = tab.badge ? badges[tab.badge] : 0;
        return (
          <Link
            key={tab.href}
            href={tab.href}
            onClick={() => tab.href === "/" && window.dispatchEvent(new Event(GO_HOME))}
            aria-label={n ? `${tab.label}, ${n}` : tab.label}
            className={`flex flex-col items-center justify-center gap-0.5 whitespace-nowrap py-1 text-[11px] font-bold transition-colors ${
              active ? "text-brand" : "text-[#8a958d] hover:text-brand"
            }`}
          >
            <span className={`relative grid h-7 w-10 place-items-center rounded-xl ${active ? "bg-[#e7f6eb]" : ""}`}>
              <Icon name={tab.icon} size={21} />
              {tab.badge && <Badge n={n} tone={tab.badge} />}
            </span>
            {tab.label}
          </Link>
        );
      })}
    </nav>
  );
}
