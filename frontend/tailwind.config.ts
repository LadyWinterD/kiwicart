import type { Config } from "tailwindcss";

// Design tokens taken from the Figma Make file "KiwiCart Grocery App".
const config: Config = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        background: "var(--background)",
        foreground: "var(--foreground)",
        brand: {
          DEFAULT: "#15803d",
          dark: "#116832",
          soft: "#ecfdf5",
        },
        accent: {
          DEFAULT: "#f97316",
          soft: "#fff7ed",
        },
        ink: "#17231b",
        muted: "#6b776f",
        line: "#e8eeea",
        canvas: "#f8faf9",
        info: {
          DEFAULT: "#2563a7",
          soft: "#eaf4ff",
        },
      },
      fontFamily: {
        sans: ["var(--font-jakarta)", "Inter", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "0 4px 12px rgba(27, 48, 34, 0.05)",
        float: "0 7px 18px rgba(31, 55, 39, 0.07)",
        brand: "0 5px 12px rgba(21, 128, 61, 0.18)",
      },
    },
  },
  plugins: [],
};
export default config;
