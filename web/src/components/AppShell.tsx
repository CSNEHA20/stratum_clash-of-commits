"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Coins,
  FileCheck2,
  GitFork,
  LayoutDashboard,
  Menu,
  Scale,
  ShieldCheck,
  Wallet,
  X,
} from "lucide-react";
import { useSnapshot } from "./SnapshotContext";
import { useWallet } from "./WalletContext";
import { apiGet, shortHash } from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/money-tracker", label: "Money Tracker (F1)", icon: Coins },
  { href: "/evidence", label: "Evidence Explorer (F2)", icon: ShieldCheck },
  { href: "/dependencies", label: "Dependency Mapper (F3)", icon: GitFork },
  { href: "/funding-risk", label: "Funding Risk (F4)", icon: AlertTriangle },
  { href: "/simulator", label: "Failure Simulator (F5)", icon: Activity },
  { href: "/advisor", label: "Funding Advisor (F6)", icon: Scale },
  { href: "/reports", label: "Reports & Verifier", icon: FileCheck2 },
  { href: "/methodology", label: "Methodology & Data", icon: BookOpen },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { snapshotId, setSnapshotId } = useSnapshot();
  const { address, isSepolia, balanceEth, connecting, error: walletError, connect, disconnect, switchToSepolia } =
    useWallet();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [apiStatus, setApiStatus] = useState<"checking" | "ready" | "error">("checking");

  useEffect(() => {
    let active = true;
    apiGet<{ status: string }>("/api/v1/ready")
      .then((r) => {
        if (active) setApiStatus(r.status === "ready" ? "ready" : "error");
      })
      .catch(() => {
        if (active) setApiStatus("error");
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-[#090d16] text-slate-100 lg:flex">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 border-r border-slate-800/90 bg-[#0c1220] transition-transform lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-5">
          <Link href="/" className="flex items-center gap-2.5" onClick={() => setMobileOpen(false)}>
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-sky-500/20 font-bold text-sky-400 ring-1 ring-sky-500/40">
              S
            </div>
            <div>
              <div className="text-sm font-bold tracking-wide text-slate-100">STRATUM</div>
              <div className="text-[10px] uppercase tracking-wider text-slate-400">Economic Intelligence</div>
            </div>
          </Link>
          <button
            type="button"
            className="rounded p-1 text-slate-400 hover:bg-slate-800 lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="space-y-1 p-3" aria-label="Main navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? "bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30"
                    : "text-slate-300 hover:bg-slate-800/70 hover:text-slate-100"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="mt-auto border-t border-slate-800 p-4 text-[11px] text-slate-400">
          <div className="flex items-center gap-2">
            <span
              className={`h-2 w-2 rounded-full ${
                apiStatus === "ready"
                  ? "bg-emerald-400"
                  : apiStatus === "error"
                  ? "bg-rose-400"
                  : "bg-amber-400"
              }`}
            />
            <span>
              API:{" "}
              {apiStatus === "ready"
                ? "Live Backend Connected"
                : apiStatus === "error"
                ? "Backend Unreachable"
                : "Connecting…"}
            </span>
          </div>
          <p className="mt-2 leading-relaxed text-slate-500">
            Observed facts and scenario assumptions are strictly separated. Unknown funding is never treated as $0.
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-800 bg-[#090d16]/90 px-4 backdrop-blur lg:px-8">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded-lg border border-slate-800 p-2 text-slate-300 hover:bg-slate-800 lg:hidden"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="text-xs text-slate-400">
              <span className="font-semibold text-slate-200">PS-BLK-03</span> · Transaction Archaeology &amp; OSS Risk
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <label htmlFor="snapshot-select" className="hidden text-xs font-medium text-slate-400 sm:inline">
              Snapshot:
            </label>
            <select
              id="snapshot-select"
              value={snapshotId}
              onChange={(e) => setSnapshotId(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              <option value="real-v2">real-v2 (Real Optimism S8 + GitHub)</option>
              <option value="demo-v1">demo-v1 (Synthetic Demo Fixture)</option>
            </select>

            {address ? (
              <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900/90 px-2.5 py-1 text-xs">
                {isSepolia ? (
                  <span className="rounded bg-emerald-950 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-300 ring-1 ring-emerald-700/60">
                    Sepolia
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={switchToSepolia}
                    className="rounded bg-amber-950 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300 ring-1 ring-amber-600/70 hover:bg-amber-900"
                  >
                    Switch to Sepolia
                  </button>
                )}
                <span className="font-mono text-sky-300">{shortHash(address, 6)}</span>
                {balanceEth !== null && (
                  <span className="hidden text-slate-300 md:inline">{balanceEth} ETH</span>
                )}
                <button
                  type="button"
                  onClick={disconnect}
                  className="rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-slate-400 hover:border-rose-500 hover:text-rose-300"
                >
                  Disconnect
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={connect}
                disabled={connecting}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
              >
                <Wallet className="h-3.5 w-3.5" />
                {connecting ? "Connecting…" : "Connect Wallet"}
              </button>
            )}
          </div>
        </header>

        {walletError && (
          <div className="border-b border-amber-800/70 bg-amber-950/50 px-4 py-2 text-xs text-amber-200 lg:px-8">
            MetaMask: {walletError}
          </div>
        )}

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
