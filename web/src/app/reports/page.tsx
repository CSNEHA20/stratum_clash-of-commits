"use client";

import React, { useEffect, useState } from "react";
import { Download, FileCheck2, FileText, ShieldCheck } from "lucide-react";
import { API_BASE, apiGet, apiPost, shortHash } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { Card, ErrorBanner, InfoBanner, LoadingState, StatusBadge, VerifiedBanner } from "@/components/ui";

interface SavedReportSummary {
  report_id: string;
  target_id: string;
  snapshot_id: string;
  generated_at: string;
  sha256: string;
}

interface VerifyResult {
  integrity_valid: boolean;
  recomputed_sha256: string;
  recorded_sha256: string | null;
  expected_sha256: string | null;
  integrity_disclaimer: string;
}

export default function ReportsPage() {
  const { snapshotId } = useSnapshot();
  const [packages, setPackages] = useState<string[]>([]);
  const [targetId, setTargetId] = useState("package:npm:viem");
  const [includeSim, setIncludeSim] = useState(true);
  const [includeAlloc, setIncludeAlloc] = useState(true);
  const [reports, setReports] = useState<SavedReportSummary[]>([]);
  const [latestReport, setLatestReport] = useState<Record<string, unknown> | null>(null);
  const [verifyReportId, setVerifyReportId] = useState("");
  const [expectedHash, setExpectedHash] = useState("");
  const [verifyOut, setVerifyOut] = useState<VerifyResult | null>(null);
  const [generating, setGenerating] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = () => {
    apiGet<{ items: SavedReportSummary[] }>("/api/v1/reports")
      .then((r) => setReports(r.items))
      .catch((e) => setError(e.message));
  };

  useEffect(() => {
    loadReports();
    apiGet<{ items: Array<{ package_id: string }> }>("/api/v1/packages", { snapshot_id: snapshotId })
      .then((r) => {
        const ids = r.items.map((x) => x.package_id);
        setPackages(ids);
        if (ids.length && !ids.includes(targetId)) setTargetId(ids[0]);
      })
      .catch(() => {});
  }, [snapshotId]);

  const generateReport = (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    setError(null);
    apiPost<Record<string, unknown>>("/api/v1/reports", {
      target_id: targetId,
      snapshot_id: snapshotId,
      include_simulation: includeSim,
      include_allocation: includeAlloc,
      allocation_planning_mode: "hypothetical_planning",
    })
      .then((rep) => {
        setLatestReport(rep);
        if (typeof rep.report_id === "string") setVerifyReportId(rep.report_id);
        if (typeof rep.content_sha256 === "string") setExpectedHash(rep.content_sha256);
        loadReports();
      })
      .catch((err) => setError(err.message))
      .finally(() => setGenerating(false));
  };

  const verifyFingerprint = (e?: React.FormEvent, idOverride?: string, hashOverride?: string) => {
    if (e) e.preventDefault();
    const rid = idOverride ?? verifyReportId;
    if (!rid) return;
    setVerifying(true);
    setError(null);
    apiPost<VerifyResult>("/api/v1/reports/verify", {
      report_id: rid,
      expected_sha256: (hashOverride ?? expectedHash).trim() || null,
    })
      .then(setVerifyOut)
      .catch((err) => setError(err.message))
      .finally(() => setVerifying(false));
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Evidence-Backed Reports &amp; Integrity Verifier</h1>
        <p className="mt-1 text-sm text-slate-400">
          Generate downloadable HTML, PDF, and JSON intelligence dossiers persisted in the database, with independent SHA-256 fingerprint verification.
        </p>
      </div>

      <InfoBanner message="Important: A valid SHA-256 fingerprint proves only that the report content has NOT been modified since publication. It does NOT independently prove the factual accuracy of underlying claims." />

      {error && <ErrorBanner error={error} />}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Generate New Intelligence Report" subtitle={`Snapshot: ${snapshotId}`}>
          <form onSubmit={generateReport} className="space-y-4">
            <label className="block text-xs text-slate-300">
              Target Package
              <select
                value={targetId}
                onChange={(e) => setTargetId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
              >
                {(packages.length ? packages : ["package:npm:viem", "package:npm:ethers"]).map((id) => (
                  <option key={id} value={id}>
                    {id}
                  </option>
                ))}
              </select>
            </label>

            <div className="flex flex-wrap gap-4 text-xs text-slate-300">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={includeSim} onChange={(e) => setIncludeSim(e.target.checked)} />
                Include F5 Failure Simulation
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={includeAlloc} onChange={(e) => setIncludeAlloc(e.target.checked)} />
                Include F6 Capital Allocation
              </label>
            </div>

            <button
              type="submit"
              disabled={generating}
              className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
            >
              <FileText className="h-4 w-4" />
              {generating ? "Generating Report…" : "Generate & Persist Report"}
            </button>
          </form>

          {latestReport && (
            <div className="mt-4 rounded-lg border border-emerald-800/70 bg-emerald-950/30 p-3.5 text-xs">
              <div className="font-semibold text-emerald-300">Report Generated: {String(latestReport.report_id)}</div>
              <div className="mt-1 font-mono text-[11px] text-slate-300">
                SHA-256: {String(latestReport.content_sha256)}
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                <a
                  href={`${API_BASE}/api/v1/reports/${encodeURIComponent(String(latestReport.report_id))}?format=html`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-sky-300 hover:border-sky-500"
                >
                  <Download className="h-3 w-3" /> Open HTML
                </a>
                <a
                  href={`${API_BASE}/api/v1/reports/${encodeURIComponent(String(latestReport.report_id))}?format=pdf`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-emerald-300 hover:border-emerald-500"
                >
                  <Download className="h-3 w-3" /> Download PDF
                </a>
                <a
                  href={`${API_BASE}/api/v1/reports/${encodeURIComponent(String(latestReport.report_id))}?format=json`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-slate-300 hover:border-slate-500"
                >
                  <Download className="h-3 w-3" /> JSON
                </a>
              </div>
            </div>
          )}
        </Card>

        <Card title="Report SHA-256 Fingerprint Verifier" subtitle="Recompute canonical SHA-256 and detect any post-publication tampering">
          <form onSubmit={(e) => verifyFingerprint(e)} className="space-y-3">
            <label className="block text-xs text-slate-300">
              Report ID
              <input
                type="text"
                value={verifyReportId}
                onChange={(e) => setVerifyReportId(e.target.value)}
                placeholder="rep-..."
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
              />
            </label>
            <label className="block text-xs text-slate-300">
              Expected SHA-256 (optional override)
              <input
                type="text"
                value={expectedHash}
                onChange={(e) => setExpectedHash(e.target.value)}
                placeholder="64-character hex digest"
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
              />
            </label>
            <button
              type="submit"
              disabled={verifying || !verifyReportId}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              <ShieldCheck className="h-4 w-4" />
              {verifying ? "Verifying…" : "Verify Fingerprint"}
            </button>
          </form>

          {verifyOut && (
            <div className="mt-4">
              {verifyOut.integrity_valid ? (
                <VerifiedBanner
                  message={`INTEGRITY VALID · Recomputed SHA-256: ${verifyOut.recomputed_sha256}. ${verifyOut.integrity_disclaimer}`}
                />
              ) : (
                <ErrorBanner
                  error={`INTEGRITY MISMATCH · Recomputed: ${verifyOut.recomputed_sha256} vs Expected: ${verifyOut.expected_sha256 || verifyOut.recorded_sha256}`}
                />
              )}
            </div>
          )}
        </Card>
      </div>

      <Card title={`Persisted Reports Archive (${reports.length})`}>
        {generating && reports.length === 0 ? (
          <LoadingState />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 pr-4">Report ID</th>
                  <th className="pb-2.5 pr-4">Target</th>
                  <th className="pb-2.5 pr-4">Snapshot</th>
                  <th className="pb-2.5 pr-4">SHA-256</th>
                  <th className="pb-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {reports.map((r) => (
                  <tr key={r.report_id} className="hover:bg-slate-800/35">
                    <td className="py-2.5 pr-4 font-mono text-sky-300">{r.report_id}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-200">{r.target_id}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge status={r.snapshot_id} />
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-slate-400">{shortHash(r.sha256, 10)}</td>
                    <td className="py-2.5 text-right space-x-2">
                      <a
                        href={`${API_BASE}/api/v1/reports/${encodeURIComponent(r.report_id)}?format=html`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-sky-400 hover:underline"
                      >
                        HTML
                      </a>
                      <a
                        href={`${API_BASE}/api/v1/reports/${encodeURIComponent(r.report_id)}?format=pdf`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-emerald-400 hover:underline"
                      >
                        PDF
                      </a>
                      <button
                        type="button"
                        onClick={() => {
                          setVerifyReportId(r.report_id);
                          setExpectedHash(r.sha256);
                          verifyFingerprint(undefined, r.report_id, r.sha256);
                        }}
                        className="inline-flex items-center gap-1 rounded border border-slate-700 bg-slate-800 px-2 py-0.5 text-[11px] text-slate-200 hover:border-emerald-500"
                      >
                        <FileCheck2 className="h-3 w-3" /> Verify
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
