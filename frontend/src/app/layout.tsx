import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import "./globals.css";
import { StudioShell } from "@/components/layout/StudioShell";

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "YTBAT Studio — AI Video Production Operating System",
  description: "Autonomous YouTube Shorts and multi-format AI production studio with human-supervised publishing.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`dark ${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="antialiased bg-studio-bg text-studio-text font-sans selection:bg-studio-accent/25 selection:text-studio-text">
        <StudioShell>{children}</StudioShell>
      </body>
    </html>
  );
}
