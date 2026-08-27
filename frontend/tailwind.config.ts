import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        // Deep-space palette. `void` is the page ground, `panel` the card
        // surface, `hull` the borders between them.
        void: "#070b14",
        panel: "#0f1626",
        hull: "#1e2942",
        ink: "#e6edf7",
        muted: "#8494b0",
        accent: "#38bdf8",
        // Risk ladder. These are the only colours allowed to encode risk, so a
        // reader learns the mapping once.
        risk: {
          critical: "#f43f5e",
          high: "#fb923c",
          medium: "#facc15",
          low: "#38bdf8",
          none: "#64748b",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      keyframes: {
        "fade-in": {
          from: { opacity: "0", transform: "translateY(4px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
      animation: {
        "fade-in": "fade-in 0.25s ease-out",
      },
    },
  },
  plugins: [],
};

export default config;
