import type { Metadata } from "next";
import "./globals.css";
import { SnapshotProvider } from "@/components/SnapshotContext";
import { AppShell } from "@/components/AppShell";

export const metadata: Metadata = {
  title: "STRATUM — Open-Source Economic Intelligence",
  description:
    "Evidence-backed grant archaeology, occurrence-aware dependency mapping, maintainer-loss simulation, and capital allocation.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased">
        <SnapshotProvider>
          <AppShell>{children}</AppShell>
        </SnapshotProvider>
      </body>
    </html>
  );
}
