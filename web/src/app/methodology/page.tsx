"use client";

import React, { useEffect, useState } from "react";
import { apiGet, shortHash } from "@/lib/api";
import { Card, ErrorBanner, InfoBanner, LoadingState, StatusBadge } from "@/components/ui";

interface SnapshotRow {
  snapshot_id: string;
  dataset_status: string;
  generated_at: string;
  reproducibility_sha256: string;
}

interface SnapshotsResponse {
  snapshots: SnapshotRow[];
  active_default: string;
  dependency_mapper_snapshot: Record<string, unknown>;
}

export default function MethodologyPage() {
  const [data, setData] = useState<SnapshotsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<SnapshotsResponse>("/api/v1/snapshots")
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState />;
  if (error || !data) return <ErrorBanner error={error || "Failed to load snapshots"} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Data Sources, Snapshots &amp; Methodology</h1>
        <p className="mt-1 text-sm text-slate-400">
          Transparent provenance, snapshot scope boundaries, epistemic rules, and mathematical specifications powering STRATUM.
        </p>
      </div>

      <InfoBanner message="STRATUM strictly separates observed facts from scenario assumptions. Unknown funding is represented as null (UNKNOWN), never coerced to $0. Sampled dependency graph counts are never conflated with global registry dependent counts." />

      <Card title="Registered Evidence Snapshots">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 pr-4">Snapshot ID</th>
                <th className="pb-2.5 pr-4">Status</th>
                <th className="pb-2.5 pr-4">Generated At</th>
                <th className="pb-2.5">Reproducibility SHA-256</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {data.snapshots.map((s) => (
                <tr key={s.snapshot_id} className="hover:bg-slate-800/35">
                  <td className="py-2.5 pr-4 font-mono text-sky-300">{s.snapshot_id}</td>
                  <td className="py-2.5 pr-4">
                    <StatusBadge status={s.dataset_status} />
                  </td>
                  <td className="py-2.5 pr-4 text-slate-300">{s.generated_at}</td>
                  <td className="py-2.5 font-mono text-slate-400">{shortHash(s.reproducibility_sha256, 12)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Occurrence-Aware Dependency Mapper Snapshot (Member 3)">
        <pre className="max-h-72 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-4 text-xs text-sky-300">
          {JSON.stringify(data.dependency_mapper_snapshot, null, 2)}
        </pre>
      </Card>

      <Card title="Mathematical & Verification Methodology">
        <div className="grid gap-4 text-xs text-slate-300 md:grid-cols-2">
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
            <h3 className="font-semibold text-white">1. Independent Verification Labels (F2)</h3>
            <p className="mt-1.5 leading-relaxed text-slate-400">
              Transaction confirmation, wallet ownership attribution, and grant-to-package funding attribution are tracked independently. A verified on-chain transfer does not imply verified ownership or verified project attribution.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
            <h3 className="font-semibold text-white">2. Maintainer Concentration &amp; Funding Gap (F4)</h3>
            <p className="mt-1.5 leading-relaxed text-slate-400">
              Bus factor proxy B_p is the minimum number of GitHub contributors accounting for ≥50% of observed contributions, with concentration R_p = 1 / B_p. Maintenance requirement M_p is computed as an interval from configurable hours and rates. Coverage K_p = A_p / M_p is computed only when confirmed USD funding A_p exists.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
            <h3 className="font-semibold text-white">3. Seeded Monte Carlo Simulation (F5)</h3>
            <p className="mt-1.5 leading-relaxed text-slate-400">
              Samples migration hours and failure occurrence over horizon T with hazard rate λ, reporting P10, Median, and P90 across 4 remediation strategies plus Spearman rank-correlation sensitivity.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-4">
            <h3 className="font-semibold text-white">4. Constrained Capital Allocation (F6)</h3>
            <p className="mt-1.5 leading-relaxed text-slate-400">
              Uses hazard decay λ_i(x) = λ_0 · exp(-κ · (A_i + x) / M_i) and greedy marginal expected-loss reduction per dollar, with exact discrete-grid optimality comparison on small instances and ±50% sensitivity checks.
            </p>
          </div>
        </div>
      </Card>
    </div>
  );
}
