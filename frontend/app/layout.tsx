import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";
import "./globals.css";
import BottomNav from "@/components/layout/BottomNav";
import TopNav from "@/components/layout/TopNav";
import LocationPicker from "@/components/layout/LocationPicker";
import ProfileButton from "@/components/layout/ProfileButton";
import FamilyGate from "@/components/layout/FamilyGate";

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
          <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-2 border-b border-line/90 bg-white/90 px-4 backdrop-blur-md">
            <LocationPicker />
            <TopNav />
            <ProfileButton />
          </header>

          {/* Page content */}
          <main className="flex-1 pb-28 lg:pb-10">
            <FamilyGate>{children}</FamilyGate>
          </main>

          {/* Bottom navigation (mobile) */}
          <BottomNav />
        </div>
      </body>
    </html>
  );
}
