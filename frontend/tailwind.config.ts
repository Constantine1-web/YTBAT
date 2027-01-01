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
          stage: "#0B0C10",
          bg: "#0B0C10",
          sidebar: "#13151B",
          surface: "#13151B",
          panel2: "#1B1E27",
          elevated: "#222633",
          border: "#232631",
          borderStrong: "#323746",
          text: "#F4F4F6",
          muted: "#A6AAB8",
          subtle: "#73788A",
          accent: "#7C6AE6",
          accentHover: "#8F7FF0",
          ivory: "#F4F4F6",
          amber: "#EBB866",
          emerald: "#4DD4A2",
          danger: "#E87A88",
          sky: "#76B9F5",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["Inter", "ui-sans-serif", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      borderRadius: {
        card: "10px",
        control: "8px",
      },
    },
  },
  plugins: [],
};

export default config;
