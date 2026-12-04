"use client";

import React, { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiGet, apiPost, fmtNum, fmtUsd } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { Card, ErrorBanner, LoadingState, ScenarioBanner, StatusBadge } from "@/components/ui";

interface IntervalVal {
  value_low: number | null;
  value_high: number | null;
}

interface RiskRecord {
  package_id: string;
  bus_factor_proxy: number | null;
  concentration_r: number | null;
  total_unique_dependents?: number;
  criticality?: IntervalVal;
  maintenance_requirement_usd?: IntervalVal;
  attributed_funding_usd?: IntervalVal;
  funding_coverage?: IntervalVal;
  funding_gap?: IntervalVal;
  priority_score?: IntervalVal;
  excluded_from_ranking: boolean;
  exclusion_reasons: string[];
}

export default function FundingRiskPage() {
  const { snapshotId } = useSnapshot();
  const [records, setRecords] = useState<RiskRecord[]>([]);
  const [excludedCount, setExcludedCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Configurable scenario parameters
  const [hoursLow, setHoursLow] = useState(80);
  const [hoursHigh, setHoursHigh] = useState(400);
  const [rateLow, setRateLow] = useState(75);
  const [rateHigh, setRateHigh] = useState(150);
  const [opUsdLow, setOpUsdLow] = useState<string>("");
  const [opUsdHigh, setOpUsdHigh] = useState<string>("");

  const loadDefault = () => {
    setLoading(true);
    setError(null);
    apiGet<{ records: RiskRecord[]; excluded_count: number }>("/api/v1/risk", { snapshot_id: snapshotId })
      .then((r) => {
        setRecords(r.records);
        setExcludedCount(r.excluded_count);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDefault();
  }, [snapshotId]);

  const runCustomEval = (e: React.FormEvent) => {
    e.preventDefault();
    setEvaluating(true);
    setError(null);
    apiPost<{ records: RiskRecord[]; excluded_count: number }>("/api/v1/risk/evaluate", {
      snapshot_id: snapshotId,
      hours_low: hoursLow,
      hours_high: hoursHigh,
      hourly_rate_usd_low: rateLow,
      hourly_rate_usd_high: rateHigh,
      op_usd_low: opUsdLow ? Number(opUsdLow) : null,
      op_usd_high: opUsdHigh ? Number(opUsdHigh) : null,
    })
      .then((r) => {
        setRecords(r.records);
        setExcludedCount(r.excluded_count);
      })
      .catch((err) => setError(err.message))
      .finally(() => setEvaluating(false));
  };

  const chartData = records.slice(0, 14).map((r) => ({
    name: r.package_id.replace("package:npm:", ""),
    maintMid:
      r.maintenance_requirement_usd?.value_low != null && r.maintenance_requirement_usd?.value_high != null
        ? Math.round((r.maintenance_requirement_usd.value_low + r.maintenance_requirement_usd.value_high) / 2)
        : 0,
    concentration: r.concentration_r != null ? Number((r.concentration_r * 100).toFixed(1)) : 0,
  }));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">F4 · Funding Risk &amp; Gap Detector</h1>
        <p className="mt-1 text-sm text-slate-400">
          GitHub contributor concentration (bus factor proxy B_p), maintenance requirement intervals M_p, funding coverage K_p, and explicit exclusion reasons when funding or FX is unknown.
        </p>
      </div>

      <ScenarioBanner
        label="EPISTEMIC GUARDRAIL"
        message="Packages with unverified payout amounts or unpriced OP/OPx tokens remain UNKNOWN (never $0) and are explicitly excluded from composite ranking until supported by source evidence."
      />

      <Card title="Configurable Economic Assumptions" subtitle="Re-evaluate maintenance intervals and optional user-supplied OP/USD scenario FX band">
        <form onSubmit={runCustomEval} className="grid gap-3 sm:grid-cols-3 lg:grid-cols-7">
          <label className="text-xs text-slate-300">
            Hours Low
            <input
              type="number"
              value={hoursLow}
              onChange={(e) => setHoursLow(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Hours High
            <input
              type="number"
              value={hoursHigh}
              onChange={(e) => setHoursHigh(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Rate Low ($/hr)
            <input
              type="number"
              value={rateLow}
              onChange={(e) => setRateLow(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            Rate High ($/hr)
            <input
              type="number"
              value={rateHigh}
              onChange={(e) => setRateHigh(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            OP/USD Low (opt)
            <input
              type="number"
              step="0.01"
              placeholder="None"
              value={opUsdLow}
              onChange={(e) => setOpUsdLow(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <label className="text-xs text-slate-300">
            OP/USD High (opt)
            <input
              type="number"
              step="0.01"
              placeholder="None"
              value={opUsdHigh}
              onChange={(e) => setOpUsdHigh(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
            />
          </label>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={evaluating}
              className="w-full rounded-lg bg-sky-600 px-3 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
            >
              {evaluating ? "Evaluating…" : "Recalculate"}
            </button>
          </div>
        </form>
      </Card>

      {error && <ErrorBanner error={error} onRetry={loadDefault} />}
      {loading ? (
        <LoadingState />
      ) : (
        <>
          <Card
            title="Estimated Annual Maintenance Requirement (Midpoint USD)"
            subtitle={`Snapshot: ${snapshotId} · Excluded from composite ranking: ${excludedCount} / ${records.length}`}
          >
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 16, left: 10, bottom: 28 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" stroke="#94a3b8" fontSize={10} angle={-20} textAnchor="end" />
                  <YAxis stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 12 }} />
                  <Bar dataKey="maintMid" name="Maint. Midpoint ($/yr)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <Card title={`Package Economic Risk Table (${records.length})`}>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                  <tr>
                    <th className="pb-2.5 pr-4">Package</th>
                    <th className="pb-2.5 pr-4">Bus Factor (Proxy)</th>
                    <th className="pb-2.5 pr-4">Concentration R_p</th>
                    <th className="pb-2.5 pr-4">Maint. Req (USD/yr)</th>
                    <th className="pb-2.5 pr-4">Coverage K_p</th>
                    <th className="pb-2.5 pr-4">Ranking Status</th>
                    <th className="pb-2.5">Exclusion / Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {records.map((r) => (
                    <tr key={r.package_id} className="hover:bg-slate-800/35">
                      <td className="py-2.5 pr-4 font-mono text-sky-300">{r.package_id.replace("package:npm:", "")}</td>
                      <td className="py-2.5 pr-4 tabular-nums text-slate-200">{r.bus_factor_proxy ?? "UNKNOWN"}</td>
                      <td className="py-2.5 pr-4 tabular-nums text-slate-200">
                        {r.concentration_r != null ? fmtNum(r.concentration_r, 3) : "UNKNOWN"}
                      </td>
                      <td className="py-2.5 pr-4 tabular-nums text-slate-200">
                        {r.maintenance_requirement_usd?.value_low != null
                          ? `${fmtUsd(r.maintenance_requirement_usd.value_low)} – ${fmtUsd(r.maintenance_requirement_usd.value_high)}`
                          : "UNKNOWN"}
                      </td>
                      <td className="py-2.5 pr-4 tabular-nums text-slate-300">
                        {r.funding_coverage?.value_low != null
                          ? `${fmtNum(r.funding_coverage.value_low, 2)} – ${fmtNum(r.funding_coverage.value_high, 2)}`
                          : "UNKNOWN"}
                      </td>
                      <td className="py-2.5 pr-4">
                        <StatusBadge status={r.excluded_from_ranking ? "EXCLUDED" : "ELIGIBLE"} />
                      </td>
                      <td className="py-2.5 text-[11px] text-slate-400">
                        {r.exclusion_reasons?.length ? r.exclusion_reasons.join("; ") : "Supported"}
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
