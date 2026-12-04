"use client";

import React, { useEffect, useState } from "react";
import { ExternalLink, Search } from "lucide-react";
import { apiGet, fmtNum, shortHash } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { Card, EmptyState, ErrorBanner, LoadingState, StatusBadge } from "@/components/ui";

interface GrantRow {
  grant_id: string;
  program_id: string;
  round_id: string;
  recipient_id: string;
  recipient: string;
  awarded_amount: number | null;
  paid_amount: number | null;
  currency: string;
  status: string;
  award_date: string | null;
  payout_tx_hashes: string[];
  evidence_ids: string[];
  source_url: string | null;
  source_locator: string | null;
}

interface TransferRow {
  tx_hash: string;
  chain: string;
  block_number: number | null;
  timestamp: string | null;
  from_address: string;
  to_address: string;
  amount: number;
  currency: string;
  tx_status: string;
  explorer_url: string;
  evidence_ids: string[];
}

export default function MoneyTrackerPage() {
  const { snapshotId } = useSnapshot();
  const [search, setSearch] = useState("");
  const [grants, setGrants] = useState<GrantRow[]>([]);
  const [transfers, setTransfers] = useState<TransferRow[]>([]);
  const [selectedTrace, setSelectedTrace] = useState<Record<string, unknown> | null>(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    Promise.all([
      apiGet<{ items: GrantRow[] }>("/api/v1/grants", { snapshot_id: snapshotId, search, limit: 200 }),
      apiGet<{ items: TransferRow[] }>("/api/v1/transfers", { snapshot_id: snapshotId, search }),
    ])
      .then(([g, t]) => {
        setGrants(g.items);
        setTransfers(t.items);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [snapshotId]);

  const inspectTrace = (grantId: string) => {
    setTraceLoading(true);
    apiGet<Record<string, unknown>>(`/api/v1/traces/${encodeURIComponent(grantId)}`, { snapshot_id: snapshotId })
      .then(setSelectedTrace)
      .catch((e) => setSelectedTrace({ error: e.message }))
      .finally(() => setTraceLoading(false));
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">F1 · Money Tracker</h1>
          <p className="mt-1 text-sm text-slate-400">
            Real Optimism grants, RPC-verified on-chain transfers, and grant-to-project funding traces. Awarded amounts are never treated as paid without payout tx evidence.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            load();
          }}
          className="flex items-center gap-2"
        >
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter grants, recipients, tx hash…"
              className="w-64 rounded-lg border border-slate-700 bg-slate-900 py-2 pl-9 pr-3 text-xs text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg bg-sky-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-sky-500"
          >
            Filter
          </button>
        </form>
      </div>

      {error && <ErrorBanner error={error} onRetry={load} />}
      {loading ? (
        <LoadingState />
      ) : (
        <>
          <Card
            title={`Grants Registry (${grants.length})`}
            subtitle="Click 'Trace' on any grant to inspect its recipient, wallet links, payout hashes, and evidence provenance"
          >
            {grants.length === 0 ? (
              <EmptyState message="No grants match your current filter." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                    <tr>
                      <th className="pb-2.5 pr-4">Recipient</th>
                      <th className="pb-2.5 pr-4">Round</th>
                      <th className="pb-2.5 pr-4">Awarded</th>
                      <th className="pb-2.5 pr-4">Paid (Verified)</th>
                      <th className="pb-2.5 pr-4">Status</th>
                      <th className="pb-2.5 pr-4">Source</th>
                      <th className="pb-2.5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {grants.map((g) => (
                      <tr key={g.grant_id} className="hover:bg-slate-800/35">
                        <td className="py-2.5 pr-4 font-medium text-slate-100">{g.recipient}</td>
                        <td className="py-2.5 pr-4 text-slate-400">{g.round_id}</td>
                        <td className="py-2.5 pr-4 tabular-nums text-slate-200">
                          {g.awarded_amount !== null ? `${fmtNum(g.awarded_amount, 2)} ${g.currency}` : "UNKNOWN"}
                        </td>
                        <td className="py-2.5 pr-4 tabular-nums text-slate-300">
                          {g.paid_amount !== null ? `${fmtNum(g.paid_amount, 2)} ${g.currency}` : "UNKNOWN"}
                        </td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge status={g.status} />
                        </td>
                        <td className="py-2.5 pr-4">
                          {g.source_url ? (
                            <a
                              href={g.source_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                            >
                              Source <ExternalLink className="h-3 w-3" />
                            </a>
                          ) : (
                            <span className="text-slate-500">—</span>
                          )}
                        </td>
                        <td className="py-2.5 text-right">
                          <button
                            type="button"
                            onClick={() => inspectTrace(g.grant_id)}
                            className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-sky-300 hover:border-sky-500 hover:bg-slate-700"
                          >
                            Trace
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          {(traceLoading || selectedTrace) && (
            <Card
              title="Grant-to-Project Funding Trace"
              subtitle="Live response from /api/v1/traces/{grant_id}"
              action={
                <button
                  type="button"
                  onClick={() => setSelectedTrace(null)}
                  className="text-xs text-slate-400 hover:text-slate-200"
                >
                  Close
                </button>
              }
            >
              {traceLoading ? (
                <LoadingState message="Tracing funding path…" />
              ) : (
                <pre className="max-h-80 overflow-auto rounded-lg border border-slate-800 bg-slate-950 p-4 text-[11px] text-emerald-300">
                  {JSON.stringify(selectedTrace, null, 2)}
                </pre>
              )}
            </Card>
          )}

          <Card
            title={`On-Chain Transfers (${transfers.length})`}
            subtitle="RPC-verified Optimism mainnet transfers with direct block explorer links"
          >
            {transfers.length === 0 ? (
              <EmptyState message="No on-chain transfers match your filter." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                    <tr>
                      <th className="pb-2.5 pr-4">Tx Hash</th>
                      <th className="pb-2.5 pr-4">From</th>
                      <th className="pb-2.5 pr-4">To</th>
                      <th className="pb-2.5 pr-4">Amount</th>
                      <th className="pb-2.5 pr-4">Block</th>
                      <th className="pb-2.5 pr-4">Tx Confidence</th>
                      <th className="pb-2.5 text-right">Explorer</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {transfers.map((t) => (
                      <tr key={t.tx_hash} className="hover:bg-slate-800/35">
                        <td className="py-2.5 pr-4 font-mono text-sky-300">{shortHash(t.tx_hash, 10)}</td>
                        <td className="py-2.5 pr-4 font-mono text-slate-400">{shortHash(t.from_address, 8)}</td>
                        <td className="py-2.5 pr-4 font-mono text-slate-400">{shortHash(t.to_address, 8)}</td>
                        <td className="py-2.5 pr-4 tabular-nums font-medium text-slate-100">
                          {fmtNum(t.amount, 4)} {t.currency}
                        </td>
                        <td className="py-2.5 pr-4 tabular-nums text-slate-400">{t.block_number ?? "—"}</td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge status={t.tx_status} />
                        </td>
                        <td className="py-2.5 text-right">
                          <a
                            href={t.explorer_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                          >
                            Optimism Explorer <ExternalLink className="h-3 w-3" />
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
