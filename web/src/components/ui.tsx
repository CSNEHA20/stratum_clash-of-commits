"use client";

import React from "react";
import { AlertTriangle, CheckCircle2, HelpCircle, Info, Loader2, ShieldAlert } from "lucide-react";

export function Card({
  title,
  subtitle,
  action,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-xl border border-slate-800 bg-slate-900/75 p-5 shadow-sm ${className}`}>
      {(title || action) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-base font-semibold text-slate-100">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-slate-400">{subtitle}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

export function KpiCard({
  label,
  value,
  sub,
  tone = "default",
}: {
  label: string;
  value: string | number;
  sub?: string;
  tone?: "default" | "emerald" | "amber" | "rose" | "sky";
}) {
  const toneColor: Record<string, string> = {
    default: "text-slate-100",
    emerald: "text-emerald-400",
    amber: "text-amber-400",
    rose: "text-rose-400",
    sky: "text-sky-400",
  };
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/75 p-4">
      <div className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</div>
      <div className={`mt-1.5 text-2xl font-bold tabular-nums ${toneColor[tone]}`}>{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}
    </div>
  );
}

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const s = (status || "UNKNOWN").toUpperCase();
  let cls = "bg-slate-800 text-slate-300 border-slate-700";
  if (s.includes("VERIFIED") && !s.includes("UNVERIFIED")) {
    cls = "bg-emerald-950/80 text-emerald-300 border-emerald-800";
  } else if (s.includes("CONFIRMED") || s.includes("ELIGIBLE") || s.includes("REAL_DATA") || s.includes("PASS")) {
    cls = "bg-emerald-950/80 text-emerald-300 border-emerald-800";
  } else if (s.includes("AWARDED") || s.includes("INFERRED") || s.includes("PARTIAL") || s.includes("DEMO") || s.includes("SCENARIO") || s.includes("HYPOTHETICAL")) {
    cls = "bg-amber-950/80 text-amber-300 border-amber-800";
  } else if (s.includes("CONFLICT") || s.includes("EXCLUDED") || s.includes("FAIL") || s.includes("HIGH")) {
    cls = "bg-rose-950/80 text-rose-300 border-rose-800";
  } else if (s.includes("UNKNOWN") || s.includes("UNVERIFIED") || s.includes("INSUFFICIENT")) {
    cls = "bg-slate-800 text-slate-300 border-slate-700";
  }
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-medium ${cls}`}>
      {s}
    </span>
  );
}

export function LoadingState({ message = "Loading live data from STRATUM API…" }: { message?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 rounded-xl border border-slate-800 bg-slate-900/50 p-10 text-sm text-slate-400">
      <Loader2 className="h-4 w-4 animate-spin text-sky-400" />
      <span>{message}</span>
    </div>
  );
}

export function ErrorBanner({ error, onRetry }: { error: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-rose-800/80 bg-rose-950/40 p-4 text-sm text-rose-200">
      <div className="flex items-center gap-2.5">
        <ShieldAlert className="h-5 w-5 shrink-0 text-rose-400" />
        <span>{error}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="rounded-lg border border-rose-700 bg-rose-900/50 px-3 py-1.5 text-xs font-medium text-rose-100 hover:bg-rose-900"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function ScenarioBanner({
  label = "SCENARIO MODEL",
  message,
}: {
  label?: string;
  message: string;
}) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-amber-800/80 bg-amber-950/35 p-3.5 text-xs text-amber-200">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
      <div>
        <span className="mr-2 rounded bg-amber-900/80 px-1.5 py-0.5 font-semibold text-amber-200">{label}</span>
        <span>{message}</span>
      </div>
    </div>
  );
}

export function InfoBanner({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-sky-900/80 bg-sky-950/30 p-3.5 text-xs text-sky-200">
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ message }: { message: string }) {
  return (
    <div className="flex items-center justify-center gap-2 rounded-xl border border-dashed border-slate-800 p-8 text-sm text-slate-400">
      <HelpCircle className="h-4 w-4" />
      <span>{message}</span>
    </div>
  );
}

export function VerifiedBanner({ message }: { message: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-emerald-800/80 bg-emerald-950/35 p-3.5 text-xs text-emerald-200">
      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
      <span>{message}</span>
    </div>
  );
}
