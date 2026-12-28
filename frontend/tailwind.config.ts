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
          bg: "#0D0E13",
          sidebar: "#101118",
          surface: "#151720",
          panel2: "#1D202B",
          elevated: "#252735",
          border: "#262936",
          borderStrong: "#343849",
          text: "#F3F1F8",
          muted: "#AAA8B8",
          subtle: "#77788B",
          accent: "#9B83FF",
          accentHover: "#7560D8",
          amber: "#F0BD70",
          emerald: "#65D9AF",
          danger: "#F17E8F",
          sky: "#76B9F5",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "sans-serif"],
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
