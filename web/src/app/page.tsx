"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Database, Layers, ShieldAlert } from "lucide-react";
import { apiGet, shortHash } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { Card, ErrorBanner, InfoBanner, KpiCard, LoadingState, StatusBadge } from "@/components/ui";

interface SummaryResponse {
  snapshot_id: string;
  dataset_status: string;
  as_of: string;
  method_version: string;
  reproducibility_sha256: string;
  grant_count: number;
  transfer_count: number;
  package_count: number;
  evidence_count: number;
  edge_count: number;
  conflict_count: number;
  risk_excluded_count: number;
  limitations: string[];
  dependency_mapper: {
    snapshot_id: string;
    node_count: number;
    root_context_edge_count: number;
    unique_scoped_edge_count: number;
    evidence_count: number;
    scope_disclaimer: string;
  };
}

const QUICK_LINKS = [
  { href: "/money-tracker", title: "F1 · Money Tracker", desc: "Inspect Optimism S8 grants, RPC-verified transfers, and grant-to-project traces." },
  { href: "/evidence", title: "F2 · Evidence Explorer", desc: "Verify independent transaction, ownership, and funding labels plus SHA-256 bundle hashes." },
  { href: "/dependencies", title: "F3 · Dependency Mapper", desc: "Explore the 558-node Cytoscape.js graph, criticality rankings, and occurrence-aware blast radius." },
  { href: "/funding-risk", title: "F4 · Funding Risk", desc: "Analyze GitHub maintainer concentration, maintenance requirements, and funding gaps." },
  { href: "/simulator", title: "F5 · Failure Simulator", desc: "Run seeded Monte Carlo maintainer-loss scenarios across 4 remediation alternatives." },
  { href: "/advisor", title: "F6 · Funding Advisor", desc: "Optimize constrained budgets with marginal risk reduction and committee comparisons." },
];

export default function OverviewPage() {
  const { snapshotId } = useSnapshot();
  const [data, setData] = useState<SummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    apiGet<SummaryResponse>("/api/v1/summary", { snapshot_id: snapshotId })
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [snapshotId]);

  if (loading) return <LoadingState />;
  if (error || !data) return <ErrorBanner error={error || "Failed to load summary"} onRetry={load} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-bold tracking-tight text-white">STRATUM Executive Overview</h1>
            <StatusBadge status={data.dataset_status} />
          </div>
          <p className="mt-1 text-sm text-slate-400">
            Active Snapshot: <code className="text-sky-300">{data.snapshot_id}</code> · Method{" "}
            <code className="text-slate-300">{data.method_version}</code> · Bundle SHA-256{" "}
            <code className="text-slate-300">{shortHash(data.reproducibility_sha256, 8)}</code>
          </p>
        </div>
        <Link
          href="/reports"
          className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500"
        >
          Generate Evidence Report
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>

      <InfoBanner message="reproducibility_sha256 proves bundle byte integrity since export; it does NOT prove factual accuracy. Observed facts and scenario assumptions are strictly separated." />

      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
        <KpiCard label="Real Grants" value={data.grant_count} sub="Optimism S8 / Snapshot" tone="sky" />
        <KpiCard label="Verified Transfers" value={data.transfer_count} sub="On-chain RPC checked" tone="emerald" />
        <KpiCard label="Evidence Records" value={data.evidence_count} sub="Hashed provenance" tone="default" />
        <KpiCard
          label="Dep Graph Nodes"
          value={data.dependency_mapper.node_count}
          sub={`${data.dependency_mapper.root_context_edge_count} root-context edges`}
          tone="sky"
        />
        <KpiCard
          label="Excluded from Risk Rank"
          value={`${data.risk_excluded_count}/${data.package_count}`}
          sub="Missing confirmed funding/FX"
          tone="amber"
        />
      </div>

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {QUICK_LINKS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className="group rounded-xl border border-slate-800 bg-slate-900/75 p-5 transition-colors hover:border-sky-500/50 hover:bg-slate-900"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-slate-100 group-hover:text-sky-300">{item.title}</h3>
              <ArrowRight className="h-4 w-4 text-slate-500 transition-transform group-hover:translate-x-0.5 group-hover:text-sky-400" />
            </div>
            <p className="mt-2 text-xs leading-relaxed text-slate-400">{item.desc}</p>
          </Link>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card
          title="Active Dataset Limitations & Epistemic Boundaries"
          subtitle="Recorded directly from the frozen evidence bundle — unknown values are never coerced to zero"
        >
          <ul className="space-y-2.5 text-xs text-slate-300">
            {data.limitations.map((lim, i) => (
              <li key={i} className="flex items-start gap-2">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                <span>{lim}</span>
              </li>
            ))}
          </ul>
        </Card>

        <Card
          title="Integrated Multi-Engine Architecture"
          subtitle="All four team contributions preserved with explicit snapshot scope boundaries"
        >
          <div className="space-y-3 text-xs text-slate-300">
            <div className="flex items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <Database className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
              <div>
                <div className="font-semibold text-slate-100">Evidence &amp; Attribution Engine (Member 1)</div>
                <p className="mt-0.5 text-slate-400">
                  {data.grant_count} grants, {data.transfer_count} RPC-verified transfers, {data.evidence_count}{" "}
                  evidence records, 3-dimension confidence labels.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <Layers className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              <div>
                <div className="font-semibold text-slate-100">Occurrence-Aware Dependency Mapper (Member 3)</div>
                <p className="mt-0.5 text-slate-400">
                  {data.dependency_mapper.node_count} nodes, {data.dependency_mapper.root_context_edge_count} root-context edges,{" "}
                  {data.dependency_mapper.evidence_count} evidence records. {data.dependency_mapper.scope_disclaimer}
                </p>
              </div>
            </div>
            <div className="flex items-start gap-2.5 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
              <div>
                <div className="font-semibold text-slate-100">Risk, Simulation &amp; Capital Allocation (Members 2 &amp; 4)</div>
                <p className="mt-0.5 text-slate-400">
                  Interval-based funding risk with GitHub contributor activity, seeded Monte Carlo failure simulation, and constrained greedy capital allocation.
                </p>
              </div>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
