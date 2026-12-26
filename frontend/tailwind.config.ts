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
          bg: "#0B0A12",
          sidebar: "#0E0D17",
          surface: "#12111D",
          panel2: "#171624",
          elevated: "#1C1A2B",
          border: "#29263A",
          text: "#F4F2FB",
          muted: "#A09BB4",
          subtle: "#77728E",
          accent: "#8A6CFF",
          accentHover: "#6C4FF0",
          amber: "#F1C46B",
          emerald: "#42D6A0",
          danger: "#FF7589",
          sky: "#6BB5FF",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
