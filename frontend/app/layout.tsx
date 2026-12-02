import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import BottomNav from "@/components/layout/BottomNav";
import TopNav from "@/components/layout/TopNav";
import ProfileDrawer from "@/components/layout/ProfileDrawer";

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-jakarta",
});

export const metadata: Metadata = {
  title: "KiwiCart AI",
  description: "Smart NZ Grocery Deal Radar & Fridge-to-Cart Optimizer",
  manifest: "/manifest.json",
  appleWebApp: {
    capable: true,
    statusBarStyle: "default",
    title: "KiwiCart AI",
  },
};

export const viewport: Viewport = {
  themeColor: "#15803d",
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <head>
        <link rel="apple-touch-icon" href="/icons/icon-192.png" />
        <meta name="apple-mobile-web-app-capable" content="yes" />
      </head>
      <body className={`${jakarta.variable} font-sans bg-canvas text-ink min-h-screen`}>
        <div className="relative mx-auto flex min-h-screen max-w-md flex-col bg-canvas lg:max-w-3xl">
          {/* Top bar */}
          <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-line/90 bg-white/90 px-4 backdrop-blur-md">
            <div className="flex items-center gap-2.5">
              <span className="grid h-9 w-9 place-items-center rounded-[11px] bg-brand text-lg font-extrabold text-white shadow-[0_6px_14px_rgba(21,128,61,0.2)]">
                K
              </span>
              <div className="flex flex-col leading-tight">
                <span className="text-[15px] font-extrabold tracking-tight">KiwiCart AI</span>
                <span className="text-[10px] font-semibold text-[#8a948d]">
                  Shop fresh. Spend less.
                </span>
              </div>
            </div>
            <TopNav />
            <ProfileDrawer />
          </header>

          {/* Page content */}
          <main className="flex-1 pb-28 lg:pb-10">{children}</main>

          {/* Bottom navigation (mobile) */}
          <BottomNav />
        </div>
      </body>
    </html>
  );
}
