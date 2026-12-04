"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Calculator } from "lucide-react";
import { apiPost, fmtNum, fmtUsd } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { Card, EmptyState, ErrorBanner, KpiCard, LoadingState, ScenarioBanner, StatusBadge } from "@/components/ui";

interface AllocatedItem {
  package_id: string;
  canonical_name: string;
  allocated_usd: number;
  modeled_loss_before_usd: number;
  modeled_loss_after_usd: number;
  loss_reduction_usd: number;
  marginal_return_per_dollar: number;
  coverage_before: number;
  coverage_after: number;
  rationale: string;
  is_hypothetical_funding: boolean;
}

interface ExcludedItem {
  package_id: string;
  canonical_name: string;
  reasons: string[];
}

interface AllocationResult {
  run_id: string;
  planning_mode: string;
  disclaimer: string;
  budget_usd: number;
  reserve_allocated_usd: number;
  total_allocated_usd: number;
  unallocated_budget_usd: number;
  total_loss_before_usd: number;
  total_loss_after_usd: number;
  total_loss_reduction_usd: number;
  recommendations: AllocatedItem[];
  excluded_candidates: ExcludedItem[];
  optimality_gap_pct: number | null;
  optimality_gap_note: string;
  fragile_under_sensitivity: boolean;
}

export default function FundingAdvisorPage() {
  const { snapshotId } = useSnapshot();
  const [budget, setBudget] = useState(500000);
  const [reserve, setReserve] = useState(35000);
  const [planningMode, setPlanningMode] = useState<"observed_only" | "hypothetical_planning">("observed_only");
  const [kappa, setKappa] = useState(1.0);
  const [lambda0, setLambda0] = useState(0.25);
  const [result, setResult] = useState<AllocationResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAlloc = (e?: React.FormEvent, modeOverride?: "observed_only" | "hypothetical_planning") => {
    if (e) e.preventDefault();
    const mode = modeOverride ?? planningMode;
    setRunning(true);
    setError(null);
    apiPost<AllocationResult>("/api/v1/allocate", {
      snapshot_id: snapshotId,
      budget_usd: budget,
      maintenance_reserve_min_usd: reserve,
      planning_mode: mode,
      default_kappa: kappa,
      default_lambda0: lambda0,
      seed: 42,
    })
      .then(setResult)
      .catch((err) => setError(err.message))
      .finally(() => setRunning(false));
  };

  useEffect(() => {
    runAlloc();
  }, [snapshotId]);

  const chartData =
    result?.recommendations.slice(0, 10).map((a) => ({
      name: a.canonical_name,
      BeforeLoss: Math.round(a.modeled_loss_before_usd),
      AfterLoss: Math.round(a.modeled_loss_after_usd),
      Allocated: Math.round(a.allocated_usd),
    })) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">F6 · Capital Allocation Advisor</h1>
          <p className="mt-1 text-sm text-slate-400">
            Constrained greedy marginal risk-reduction allocator with explicit exclusion of unsupported candidates and separate hypothetical planning mode.
          </p>
        </div>
        <StatusBadge status={planningMode === "observed_only" ? "OBSERVED ONLY" : "HYPOTHETICAL PLANNING"} />
      </div>

      <ScenarioBanner
        label={planningMode === "observed_only" ? "OBSERVED-ONLY GUARDRAIL" : "HYPOTHETICAL PLANNING MODE"}
        message={
          result?.disclaimer ||
          (planningMode === "observed_only"
            ? "In observed_only mode, packages with UNKNOWN confirmed funding or missing FX rates are strictly excluded (never coerced to $0)."
            : "Hypothetical planning mode assumes a $0 funding baseline ONLY for scenario exploration. Results are NOT observed funding facts.")
        }
      />

      <Card title="Allocation Budget & Constraints">
        <form onSubmit={(e) => runAlloc(e)} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <label className="text-xs text-slate-300">
            Budget (USD)
            <input
              type="number"
              min="10000"
              step="10000"
              value={budget}
              onChange={(e) => setBudget(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Min Reserve (USD)
            <input
              type="number"
              min="0"
              step="5000"
              value={reserve}
              onChange={(e) => setReserve(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Planning Mode
            <select
              value={planningMode}
              onChange={(e) => setPlanningMode(e.target.value as "observed_only" | "hypothetical_planning")}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
            >
              <option value="observed_only">observed_only (strict)</option>
              <option value="hypothetical_planning">hypothetical_planning</option>
            </select>
          </label>
          <label className="text-xs text-slate-300">
            Responsiveness κ
            <input
              type="number"
              step="0.1"
              min="0.1"
              max="10"
              value={kappa}
              onChange={(e) => setKappa(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Base Hazard λ₀
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="5"
              value={lambda0}
              onChange={(e) => setLambda0(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={running}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-600 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
            >
              <Calculator className="h-3.5 w-3.5" />
              {running ? "Optimizing…" : "Optimize"}
            </button>
          </div>
        </form>
      </Card>

      {error && <ErrorBanner error={error} onRetry={() => runAlloc()} />}
      {running && !result && <LoadingState message="Optimizing capital allocation…" />}

      {result && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <KpiCard
              label="Allocated / Budget"
              value={fmtUsd(result.total_allocated_usd)}
              sub={`of ${fmtUsd(result.budget_usd)} (${fmtUsd(result.unallocated_budget_usd)} unspent)`}
              tone="sky"
            />
            <KpiCard
              label="Expected Loss Reduced"
              value={fmtUsd(result.total_loss_reduction_usd)}
              sub={`From ${fmtUsd(result.total_loss_before_usd)} to ${fmtUsd(result.total_loss_after_usd)}`}
              tone="emerald"
            />
            <KpiCard
              label="Eligible / Excluded"
              value={`${result.recommendations.length} / ${result.excluded_candidates.length}`}
              sub={`Mode: ${result.planning_mode}`}
              tone={result.recommendations.length > 0 ? "emerald" : "amber"}
            />
            <KpiCard
              label="Sensitivity & Gap"
              value={result.fragile_under_sensitivity ? "FRAGILE" : "ROBUST"}
              sub={
                result.optimality_gap_pct !== null
                  ? `Exact grid gap: ${fmtNum(result.optimality_gap_pct, 2)}%`
                  : "±50% sensitivity checked"
              }
              tone={result.fragile_under_sensitivity ? "amber" : "emerald"}
            />
          </div>

          {result.recommendations.length > 0 ? (
            <>
              <Card title="Before vs After Expected Loss (Top Allocated Packages)">
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} margin={{ top: 10, right: 16, left: 10, bottom: 24 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                      <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
                      <YAxis stroke="#94a3b8" fontSize={11} />
                      <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="BeforeLoss" name="Before Loss ($)" fill="#f43f5e" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="AfterLoss" name="After Loss ($)" fill="#10b981" radius={[3, 3, 0, 0]} />
                      <Bar dataKey="Allocated" name="Allocated Grant ($)" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card title={`Recommended Allocations (${result.recommendations.length})`}>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                      <tr>
                        <th className="pb-2.5 pr-4">Package</th>
                        <th className="pb-2.5 pr-4">Recommended Grant</th>
                        <th className="pb-2.5 pr-4">Loss Reduction</th>
                        <th className="pb-2.5 pr-4">ROI ($/$)</th>
                        <th className="pb-2.5 pr-4">Coverage Before → After</th>
                        <th className="pb-2.5 text-right">Baseline</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {result.recommendations.map((a) => (
                        <tr key={a.package_id} className="hover:bg-slate-800/35">
                          <td className="py-2.5 pr-4 font-mono text-sky-300">{a.canonical_name}</td>
                          <td className="py-2.5 pr-4 tabular-nums font-semibold text-white">{fmtUsd(a.allocated_usd)}</td>
                          <td className="py-2.5 pr-4 tabular-nums text-emerald-300">{fmtUsd(a.loss_reduction_usd)}</td>
                          <td className="py-2.5 pr-4 tabular-nums text-slate-200">{fmtNum(a.marginal_return_per_dollar, 2)}x</td>
                          <td className="py-2.5 pr-4 tabular-nums text-slate-300">
                            {fmtNum(a.coverage_before, 2)} → {fmtNum(a.coverage_after, 2)}
                          </td>
                          <td className="py-2.5 text-right">
                            <StatusBadge status={a.is_hypothetical_funding ? "HYPOTHETICAL" : "OBSERVED"} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </>
          ) : (
            <Card title="No Eligible Candidates in Observed-Only Mode">
              <EmptyState message="All packages in this snapshot have UNKNOWN confirmed USD funding. Switch Planning Mode to 'hypothetical_planning' above to explore scenario allocations without fabricating observed funding." />
              <div className="mt-4 flex justify-center">
                <button
                  type="button"
                  onClick={() => {
                    setPlanningMode("hypothetical_planning");
                    runAlloc(undefined, "hypothetical_planning");
                  }}
                  className="rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-500"
                >
                  Run Hypothetical Planning Simulation
                </button>
              </div>
            </Card>
          )}

          {result.excluded_candidates.length > 0 && (
            <Card
              title={`Excluded Candidates (${result.excluded_candidates.length})`}
              subtitle="Explicitly excluded due to missing verified funding or maintenance inputs"
            >
              <div className="max-h-60 space-y-1.5 overflow-auto text-xs">
                {result.excluded_candidates.map((ex) => (
                  <div key={ex.package_id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-950/70 px-3 py-2">
                    <span className="font-mono text-slate-200">{ex.package_id}</span>
                    <span className="text-amber-300">{ex.reasons.join("; ")}</span>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
