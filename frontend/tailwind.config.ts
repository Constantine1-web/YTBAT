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
        studio: {
          stage: "#09090B",
          bg: "#0E0E10",
          sidebar: "#111114",
          surface: "#141417",
          panel2: "#1B1B20",
          elevated: "#23232A",
          border: "#242429",
          borderStrong: "#34343D",
          text: "#F5F5F7",
          muted: "#A1A1AA",
          subtle: "#71717A",
          accent: "#F5F5F7",
          accentHover: "#FFFFFF",
          amber: "#F59E0B",
          emerald: "#2CE5A0",
          danger: "#EF4444",
          sky: "#60A5FA",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["var(--font-inter)", "Inter", "ui-sans-serif", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        card: "8px",
        control: "6px",
      },
    },
  },
  plugins: [],
};

export default config;
