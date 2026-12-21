import type { Metadata } from "next";
import "./globals.css";
import { StudioShell } from "@/components/layout/StudioShell";

export const metadata: Metadata = {
  title: "YouTube Automation Studio",
  description: "Autonomous YouTube Shorts production platform with supervised publishing.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased">
        <StudioShell>{children}</StudioShell>
      </body>
    </html>
  );
}
