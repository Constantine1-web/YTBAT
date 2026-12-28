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
          bg: "#08090C",
          sidebar: "#0B0D12",
          surface: "#11141C",
          panel2: "#171B26",
          elevated: "#1E2331",
          border: "#232838",
          borderStrong: "#31384D",
          text: "#F7F8FA",
          muted: "#A6ADBF",
          subtle: "#70788F",
          accent: "#FF5E3A",
          accentHover: "#FF7857",
          amber: "#F7B955",
          emerald: "#2CE5A0",
          danger: "#F45B69",
          sky: "#47B5FF",
        },
      },
      fontFamily: {
        sans: ["Plus Jakarta Sans", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["Space Grotesk", "Plus Jakarta Sans", "ui-sans-serif", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        card: "12px",
        control: "8px",
      },
    },
  },
  plugins: [],
};

export default config;
