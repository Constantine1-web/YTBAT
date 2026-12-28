import type { Metadata } from "next";
import "./globals.css";
import { StudioShell } from "@/components/layout/StudioShell";

export const metadata: Metadata = {
  title: "YTBAT Studio — AI Voxel & Shorts Production",
  description: "Autonomous 9:16 voxel animation and YouTube Shorts production studio with human-supervised publishing.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="antialiased bg-studio-bg text-studio-text font-sans selection:bg-studio-accent/25 selection:text-studio-text">
        <StudioShell>{children}</StudioShell>
      </body>
    </html>
  );
}
