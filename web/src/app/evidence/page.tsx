"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Search, ShieldCheck } from "lucide-react";
import { apiGet, apiPost, shortHash } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { Card, EmptyState, ErrorBanner, InfoBanner, LoadingState, StatusBadge, VerifiedBanner } from "@/components/ui";

interface EvidenceItem {
  evidence_id: string;
  source_type: string;
  source_url: string;
  retrieved_at: string;
  raw_file_path: string;
  sha256: string;
  record_locator: string;
  notes?: string;
}

interface BundleVerifyResponse {
  snapshot_id: string;
  reproducibility_sha256: string;
  integrity_valid: boolean;
  verified_raw_files: number;
  integrity_notice: string;
}

export default function EvidenceExplorerPage() {
  const { snapshotId } = useSnapshot();
  const [search, setSearch] = useState("");
  const [sourceType, setSourceType] = useState("");
  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [total, setTotal] = useState(0);
  const [conflicts, setConflicts] = useState<unknown[]>([]);
  const [detail, setDetail] = useState<Record<string, unknown> | null>(null);
  const [verifyRes, setVerifyRes] = useState<BundleVerifyResponse | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    apiGet<{ total: number; items: EvidenceItem[]; conflicts: unknown[] }>("/api/v1/evidence", {
      snapshot_id: snapshotId,
      search,
      source_type: sourceType,
      limit: 120,
    })
      .then((r) => {
        setItems(r.items);
        setTotal(r.total);
        setConflicts(r.conflicts || []);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    setVerifyRes(null);
    setDetail(null);
    load();
  }, [snapshotId]);

  const verifyBundle = () => {
    setVerifying(true);
    apiPost<BundleVerifyResponse>("/api/v1/evidence/verify-bundle", undefined, { snapshot_id: snapshotId })
      .then(setVerifyRes)
      .catch((e) => setError(e.message))
      .finally(() => setVerifying(false));
  };

  const inspectEvidence = (evidenceId: string) => {
    apiGet<Record<string, unknown>>(`/api/v1/evidence/${encodeURIComponent(evidenceId)}`, { snapshot_id: snapshotId })
      .then(setDetail)
      .catch((e) => setDetail({ error: e.message }));
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">F2 · Evidence Verification</h1>
          <p className="mt-1 text-sm text-slate-400">
            Independent transaction, ownership, and funding confidence labels with hashed raw artifacts and bundle integrity verification.
          </p>
        </div>
        <button
          type="button"
          onClick={verifyBundle}
          disabled={verifying}
          className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          <ShieldCheck className="h-4 w-4" />
          {verifying ? "Verifying SHA-256…" : "Verify Snapshot Integrity"}
        </button>
      </div>

      <InfoBanner message="STRATUM separates 3 independent verification dimensions: (1) Transaction Confidence (on-chain RPC confirmation), (2) Ownership Confidence (wallet-to-project binding), and (3) Funding Attribution Confidence (grant-to-package accounting). SHA-256 hashes prove byte integrity since capture, NEVER factual accuracy." />

      {verifyRes && (
        <VerifiedBanner
          message={`Bundle ${verifyRes.snapshot_id} integrity ${verifyRes.integrity_valid ? "PASSED" : "FAILED"} · Reproducibility SHA-256: ${verifyRes.reproducibility_sha256} · Verified raw files: ${verifyRes.verified_raw_files}. ${verifyRes.integrity_notice}`}
        />
      )}

      <Card title="Filter Evidence Index" subtitle={`Showing ${items.length} of ${total} evidence records in ${snapshotId}`}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            load();
          }}
          className="mb-4 flex flex-wrap items-center gap-3"
        >
          <div className="relative flex-1 min-w-[220px]">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search evidence_id, source URL, locator…"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 py-2 pl-9 pr-3 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <select
            value={sourceType}
            onChange={(e) => setSourceType(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
          >
            <option value="">All Source Types</option>
            <option value="grant_api">grant_api</option>
            <option value="rpc_tx">rpc_tx</option>
            <option value="npm_registry">npm_registry</option>
            <option value="github_api">github_api</option>
            <option value="deps_dev">deps_dev</option>
            <option value="sepolia_testnet_demo">sepolia_testnet_demo (TESTNET_DEMO)</option>
          </select>
          <button
            type="submit"
            className="rounded-lg bg-sky-600 px-4 py-2 text-xs font-medium text-white hover:bg-sky-500"
          >
            Apply
          </button>
        </form>

        {error && <ErrorBanner error={error} onRetry={load} />}
        {loading ? (
          <LoadingState />
        ) : items.length === 0 ? (
          <EmptyState message="No evidence records match your filter." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                <tr>
                  <th className="pb-2.5 pr-4">Evidence ID</th>
                  <th className="pb-2.5 pr-4">Source Type</th>
                  <th className="pb-2.5 pr-4">Locator</th>
                  <th className="pb-2.5 pr-4">SHA-256</th>
                  <th className="pb-2.5 pr-4">Source</th>
                  <th className="pb-2.5 text-right">Inspect</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {items.map((ev) => (
                  <tr key={ev.evidence_id} className="hover:bg-slate-800/35">
                    <td className="py-2.5 pr-4 font-mono text-sky-300">{ev.evidence_id}</td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge status={ev.source_type} />
                    </td>
                    <td className="py-2.5 pr-4 text-slate-300">{ev.record_locator}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-400">{shortHash(ev.sha256, 8)}</td>
                    <td className="py-2.5 pr-4">
                      {ev.source_url ? (
                        <a
                          href={ev.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                        >
                          Link <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => inspectEvidence(ev.evidence_id)}
                        className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-sky-300 hover:border-sky-500"
                      >
                        Inspect Raw
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {detail && (
        <Card
          title="Evidence Record Detail & Disk Hash Check"
          action={
            <button type="button" onClick={() => setDetail(null)} className="text-xs text-slate-400 hover:text-white">
              Close
            </button>
          }
        >
          <pre className="max-h-80 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-4 text-[11px] text-sky-300">
            {JSON.stringify(detail, null, 2)}
          </pre>
        </Card>
      )}

      <Card title={`Recorded Evidence Conflicts (${conflicts.length})`} subtitle="Contradictory source claims are preserved openly, never silently merged">
        {conflicts.length === 0 ? (
          <div className="flex items-center gap-2 text-xs text-emerald-300">
            <CheckCircle2 className="h-4 w-4" />
            <span>No unresolved evidence conflicts in {snapshotId}.</span>
          </div>
        ) : (
          <pre className="max-h-60 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs text-amber-300">
            {JSON.stringify(conflicts, null, 2)}
          </pre>
        )}
      </Card>
    </div>
  );
}
