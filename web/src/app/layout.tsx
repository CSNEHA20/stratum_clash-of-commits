import type { Metadata } from "next";
import "./globals.css";
import { SnapshotProvider } from "@/components/SnapshotContext";
import { WalletProvider } from "@/components/WalletContext";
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
          <WalletProvider>
            <AppShell>{children}</AppShell>
          </WalletProvider>
        </SnapshotProvider>
      </body>
    </html>
  );
}
