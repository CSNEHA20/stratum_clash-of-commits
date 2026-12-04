"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Play } from "lucide-react";
import { apiGet, apiPost, fmtNum, fmtUsd } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { Card, ErrorBanner, KpiCard, LoadingState, ScenarioBanner, StatusBadge } from "@/components/ui";

interface Alternative {
  strategy_id: string;
  label: string;
  p10_cost_usd: number;
  median_cost_usd: number;
  p90_cost_usd: number;
  mean_cost_usd: number;
  recommended: boolean;
}

interface SensitivityItem {
  parameter: string;
  spearman_rho: number;
  impact_rank: number;
}

interface SimulationResult {
  run_id: string;
  package_id: string;
  canonical_name: string;
  scenario_label: string;
  affected_dependents_count: number;
  direct_dependents_count: number;
  transitive_dependents_count: number;
  failure_probability_horizon: number;
  baseline_expected_loss_usd: number;
  p10_loss_usd: number;
  median_loss_usd: number;
  p90_loss_usd: number;
  alternatives: Alternative[];
  sensitivity: SensitivityItem[];
  caveats: string[];
  seed: number;
}

export default function FailureSimulatorPage() {
  const { snapshotId } = useSnapshot();
  const [packages, setPackages] = useState<string[]>([]);
  const [packageId, setPackageId] = useState("package:npm:viem");
  const [horizonYears, setHorizonYears] = useState(1.0);
  const [hazardLambda, setHazardLambda] = useState(0.25);
  const [migHours, setMigHours] = useState(40);
  const [hourlyRate, setHourlyRate] = useState(95);
  const [seed, setSeed] = useState(42);
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<{ items: Array<{ package_id: string }> }>("/api/v1/packages", { snapshot_id: snapshotId })
      .then((r) => {
        const ids = r.items.map((x) => x.package_id);
        setPackages(ids);
        if (ids.length && !ids.includes(packageId)) {
          setPackageId(ids[0]);
        }
      })
      .catch(() => {});
  }, [snapshotId]);

  const runSim = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setRunning(true);
    setError(null);
    apiPost<SimulationResult>("/api/v1/simulate", {
      package_id: packageId,
      snapshot_id: snapshotId,
      horizon_years: horizonYears,
      hazard_rate_lambda: hazardLambda,
      migration_hours_low: Math.max(4, Math.round(migHours * 0.4)),
      migration_hours_expected: migHours,
      migration_hours_high: Math.round(migHours * 2.25),
      hourly_rate_usd: hourlyRate,
      monte_carlo_runs: 1500,
      seed,
    })
      .then(setResult)
      .catch((err) => setError(err.message))
      .finally(() => setRunning(false));
  };

  useEffect(() => {
    runSim();
  }, [snapshotId]);

  const chartData =
    result?.alternatives.map((a) => ({
      name: a.label,
      P10: Math.round(a.p10_cost_usd),
      Median: Math.round(a.median_cost_usd),
      P90: Math.round(a.p90_cost_usd),
    })) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">F5 · Maintainer-Loss Failure Simulator</h1>
          <p className="mt-1 text-sm text-slate-400">
            Seeded Monte Carlo scenario model comparing 4 remediation alternatives using observed blast-radius dependents and configurable engineering cost assumptions.
          </p>
        </div>
        <StatusBadge status="SCENARIO MODEL" />
      </div>

      <ScenarioBanner
        label="SCENARIO SIMULATION"
        message="All dollar outputs below are scenario estimates driven by your hazard rate, migration hours, and hourly rate inputs combined with the observed dependency blast radius."
      />

      <Card title="Scenario Configuration">
        <form onSubmit={runSim} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-7">
          <label className="text-xs text-slate-300 lg:col-span-2">
            Target Package
            <select
              value={packageId}
              onChange={(e) => setPackageId(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-2 text-xs text-white"
            >
              {(packages.length ? packages : ["package:npm:viem", "package:npm:ethers", "package:npm:wagmi"]).map((id) => (
                <option key={id} value={id}>
                  {id.replace("package:npm:", "")}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-300">
            Horizon (yrs)
            <input
              type="number"
              step="0.5"
              min="0.5"
              max="10"
              value={horizonYears}
              onChange={(e) => setHorizonYears(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Hazard λ (/yr)
            <input
              type="number"
              step="0.05"
              min="0.05"
              max="5"
              value={hazardLambda}
              onChange={(e) => setHazardLambda(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Mig. Hrs/Dep
            <input
              type="number"
              min="4"
              value={migHours}
              onChange={(e) => setMigHours(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Rate ($/hr)
            <input
              type="number"
              min="20"
              value={hourlyRate}
              onChange={(e) => setHourlyRate(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={running}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-600 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {running ? "Running…" : "Run Simulation"}
            </button>
          </div>
        </form>
      </Card>

      {error && <ErrorBanner error={error} onRetry={() => runSim()} />}
      {running && !result && <LoadingState message="Running seeded Monte Carlo simulation…" />}

      {result && (
        <>
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <KpiCard
              label="Affected Dependents"
              value={result.affected_dependents_count}
              sub={`Direct: ${result.direct_dependents_count} · Transitive: ${result.transitive_dependents_count}`}
              tone="sky"
            />
            <KpiCard
              label="Failure Prob (Horizon)"
              value={`${(result.failure_probability_horizon * 100).toFixed(1)}%`}
              sub={`Seed ${result.seed} · Run ${result.run_id}`}
              tone="amber"
            />
            <KpiCard label="Baseline Expected Loss" value={fmtUsd(result.baseline_expected_loss_usd)} sub="Mean scenario exposure" tone="rose" />
            <KpiCard
              label="P10 – P90 Loss Band"
              value={`${fmtUsd(result.p10_loss_usd)} – ${fmtUsd(result.p90_loss_usd)}`}
              sub={`Median: ${fmtUsd(result.median_loss_usd)}`}
              tone="default"
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Card title="Remediation Alternatives (P10 / Median / P90 USD)" className="lg:col-span-2">
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 16, left: 10, bottom: 24 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} />
                    <YAxis stroke="#94a3b8" fontSize={11} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="P10" fill="#10b981" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Median" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="P90" fill="#f43f5e" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="Sensitivity Analysis (Spearman ρ)" subtitle="Which scenario inputs drive cost variance most">
              <div className="space-y-3">
                {result.sensitivity.map((s) => (
                  <div key={s.parameter} className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-slate-200">{s.parameter}</span>
                      <span className="font-semibold text-sky-400">ρ = {fmtNum(s.spearman_rho, 3)}</span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                      <div
                        className="h-full bg-sky-500"
                        style={{ width: `${Math.min(100, Math.abs(s.spearman_rho) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <Card title="Alternative Strategy Comparison">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <tr>
                    <th className="pb-2.5 pr-4">Strategy</th>
                    <th className="pb-2.5 pr-4">P10 Cost</th>
                    <th className="pb-2.5 pr-4">Median Cost</th>
                    <th className="pb-2.5 pr-4">P90 Cost</th>
                    <th className="pb-2.5 pr-4">Mean Cost</th>
                    <th className="pb-2.5 text-right">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {result.alternatives.map((a) => (
                    <tr key={a.strategy_id} className="hover:bg-slate-800/35">
                      <td className="py-2.5 pr-4 font-medium text-slate-100">{a.label}</td>
                      <td className="py-2.5 pr-4 tabular-nums text-emerald-300">{fmtUsd(a.p10_cost_usd)}</td>
                      <td className="py-2.5 pr-4 tabular-nums text-sky-300">{fmtUsd(a.median_cost_usd)}</td>
                      <td className="py-2.5 pr-4 tabular-nums text-rose-300">{fmtUsd(a.p90_cost_usd)}</td>
                      <td className="py-2.5 pr-4 tabular-nums text-slate-200">{fmtUsd(a.mean_cost_usd)}</td>
                      <td className="py-2.5 text-right">
                        {a.recommended ? <StatusBadge status="LOWEST EXPECTED COST" /> : <span className="text-slate-500">—</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
