import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          primary: "var(--color-navy-primary)",
          hover: "var(--color-navy-hover)",
        },
        canvas: "var(--color-bg-canvas)",
        surface: "var(--color-bg-surface)",
        "border-subtle": "var(--color-border-subtle)",
        teal: {
          primary: "var(--color-teal-primary)",
          soft: "var(--color-teal-soft)",
        },
        amber: {
          warning: "var(--color-amber-warning)",
          soft: "var(--color-amber-soft)",
        },
        red: {
          alert: "var(--color-red-alert)",
          soft: "var(--color-red-soft)",
        },
        ink: {
          primary: "var(--text-primary)",
          secondary: "var(--text-secondary)",
          muted: "var(--text-muted)",
        },
      },
      fontFamily: {
        sans: [
          "var(--font-inter)",
          "var(--font-ibm-plex-sans-thai)",
          "system-ui",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};

export default config;
