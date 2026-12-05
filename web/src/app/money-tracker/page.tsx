"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, Search, Send, ShieldCheck, Wallet } from "lucide-react";
import { apiGet, apiPost, fmtNum, shortHash } from "@/lib/api";
import { useSnapshot } from "@/components/SnapshotContext";
import { SEPOLIA_EXPLORER_TX, useWallet } from "@/components/WalletContext";
import { Card, EmptyState, ErrorBanner, LoadingState, ScenarioBanner, StatusBadge, VerifiedBanner } from "@/components/ui";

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

interface SepoliaTransfer {
  chain_tx_id: string;
  evidence_id: string;
  tx_hash: string;
  chain_id: number;
  label: string;
  tx_status: string;
  from_address: string;
  to_address: string | null;
  value_wei: string;
  value_eth: string;
  block_number: number | null;
  block_timestamp: string | null;
  confirmations: number;
  gas_used: number;
  gas_fee_wei: string;
  gas_fee_eth: string;
  project_id: string | null;
  project_name: string | null;
  source_flow: string;
  explorer_url: string;
  rpc_endpoint: string;
  evidence_sha256: string;
  verified_at: string;
  disclaimer: string;
}

type TabKey = "historical" | "live_funding" | "verify_tx";

export default function MoneyTrackerPage() {
  const { snapshotId } = useSnapshot();
  const { address, isSepolia, balanceEth, connect, switchToSepolia, sendSepoliaEth } = useWallet();

  const [activeTab, setActiveTab] = useState<TabKey>("historical");
  const [search, setSearch] = useState("");
  const [grants, setGrants] = useState<GrantRow[]>([]);
  const [transfers, setTransfers] = useState<TransferRow[]>([]);
  const [projects, setProjects] = useState<Array<{ id: string; name: string }>>([]);
  const [sepoliaTransfers, setSepoliaTransfers] = useState<SepoliaTransfer[]>([]);
  const [selectedTrace, setSelectedTrace] = useState<Record<string, unknown> | null>(null);
  const [traceLoading, setTraceLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Live Funding (Sepolia TESTNET_DEMO) state
  const [selectedProjectId, setSelectedProjectId] = useState("");
  const [recipientAddr, setRecipientAddr] = useState("");
  const [ethAmount, setEthAmount] = useState("0.01");
  const [txStage, setTxStage] = useState<"idle" | "pending" | "verifying" | "confirmed" | "rejected" | "failed">("idle");
  const [txMessage, setTxMessage] = useState<string | null>(null);
  const [txHashOut, setTxHashOut] = useState<string | null>(null);
  const [liveVerified, setLiveVerified] = useState<SepoliaTransfer | null>(null);

  // Verify Transaction state
  const [verifyHashInput, setVerifyHashInput] = useState("");
  const [verifyProjectId, setVerifyProjectId] = useState("");
  const [verifyingRpc, setVerifyingRpc] = useState(false);
  const [verifyErr, setVerifyErr] = useState<string | null>(null);
  const [verifiedTx, setVerifiedTx] = useState<SepoliaTransfer | null>(null);

  const loadSepoliaTransfers = () => {
    apiGet<{ items: SepoliaTransfer[] }>("/api/v1/sepolia/transfers")
      .then((r) => setSepoliaTransfers(r.items))
      .catch(() => {});
  };

  const load = () => {
    setLoading(true);
    setError(null);
    Promise.all([
      apiGet<{ items: GrantRow[] }>("/api/v1/grants", { snapshot_id: snapshotId, search, limit: 200 }),
      apiGet<{ items: TransferRow[] }>("/api/v1/transfers", { snapshot_id: snapshotId, search }),
      apiGet<{ items: Array<{ id: string; canonical_name?: string; name?: string }> }>("/api/v1/projects", {
        snapshot_id: snapshotId,
      }),
    ])
      .then(([g, t, p]) => {
        setGrants(g.items);
        setTransfers(t.items);
        const mapped = p.items.map((x) => ({ id: x.id, name: x.canonical_name || x.name || x.id }));
        setProjects(mapped);
        if (mapped.length && !selectedProjectId) {
          setSelectedProjectId(mapped[0].id);
        }
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
    loadSepoliaTransfers();
  }, [snapshotId]);

  const inspectTrace = (grantId: string) => {
    setTraceLoading(true);
    apiGet<Record<string, unknown>>(`/api/v1/traces/${encodeURIComponent(grantId)}`, { snapshot_id: snapshotId })
      .then(setSelectedTrace)
      .catch((e) => setSelectedTrace({ error: e.message }))
      .finally(() => setTraceLoading(false));
  };

  const handleLiveSend = async (e: React.FormEvent) => {
    e.preventDefault();
    setTxStage("idle");
    setTxMessage(null);
    setTxHashOut(null);
    setLiveVerified(null);

    const proj = projects.find((p) => p.id === selectedProjectId);
    const outcome = await sendSepoliaEth(recipientAddr, ethAmount, (pendingHash) => {
      setTxStage("pending");
      setTxHashOut(pendingHash);
      setTxMessage("Transaction broadcast to Ethereum Sepolia. Waiting for block confirmation…");
    });

    if (outcome.status === "rejected") {
      setTxStage("rejected");
      setTxMessage(outcome.error || "Transaction rejected in MetaMask.");
      return;
    }
    if (outcome.status === "failed" || !outcome.txHash) {
      setTxStage("failed");
      setTxMessage(outcome.error || "Transaction failed.");
      return;
    }

    setTxHashOut(outcome.txHash);
    setTxStage("verifying");
    setTxMessage("Confirmed in MetaMask. Running independent Ethereum Sepolia JSON-RPC verification…");

    try {
      const verified = await apiPost<SepoliaTransfer>("/api/v1/sepolia/verify", {
        tx_hash: outcome.txHash,
        project_id: proj?.id || null,
        project_name: proj?.name || null,
        source_flow: "live_funding",
      });
      setLiveVerified(verified);
      setTxStage("confirmed");
      setTxMessage("Independently verified via Sepolia JSON-RPC and persisted as TESTNET_DEMO.");
      loadSepoliaTransfers();
    } catch (err: unknown) {
      setTxStage("failed");
      setTxMessage(`Sent on-chain (${outcome.txHash}), but backend RPC verification failed: ${(err as Error).message}`);
    }
  };

  const handleVerifyTx = async (e: React.FormEvent) => {
    e.preventDefault();
    setVerifyingRpc(true);
    setVerifyErr(null);
    setVerifiedTx(null);
    const proj = projects.find((p) => p.id === verifyProjectId);
    try {
      const res = await apiPost<SepoliaTransfer>("/api/v1/sepolia/verify", {
        tx_hash: verifyHashInput.trim(),
        project_id: proj?.id || null,
        project_name: proj?.name || null,
        source_flow: "verify_transaction",
      });
      setVerifiedTx(res);
      loadSepoliaTransfers();
    } catch (err: unknown) {
      setVerifyErr((err as Error).message);
    } finally {
      setVerifyingRpc(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">F1 · Money Tracker</h1>
          <p className="mt-1 text-sm text-slate-400">
            Historical Optimism grants &amp; transfers plus live Ethereum Sepolia (Chain ID 11155111) demonstration funding &amp; independent RPC verification.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5 rounded-xl border border-slate-800 bg-slate-900/90 p-1 text-xs">
          <button
            type="button"
            onClick={() => setActiveTab("historical")}
            className={`rounded-lg px-3 py-1.5 font-medium transition-colors ${
              activeTab === "historical" ? "bg-sky-600 text-white" : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            Historical Grants &amp; Transfers
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("live_funding")}
            className={`rounded-lg px-3 py-1.5 font-medium transition-colors ${
              activeTab === "live_funding" ? "bg-sky-600 text-white" : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            Live Funding (Sepolia)
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("verify_tx")}
            className={`rounded-lg px-3 py-1.5 font-medium transition-colors ${
              activeTab === "verify_tx" ? "bg-sky-600 text-white" : "text-slate-300 hover:bg-slate-800"
            }`}
          >
            Verify Transaction
          </button>
        </div>
      </div>

      {activeTab === "historical" && (
        <>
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
        </>
      )}

      {activeTab === "live_funding" && (
        <div className="space-y-6">
          <ScenarioBanner
            label="TESTNET_DEMO ONLY"
            message="Live transfers are restricted exclusively to Ethereum Sepolia Testnet (Chain ID 11155111) using MetaMask approval. Testnet transfers use zero-value Sepolia ETH, are NEVER treated as real project funding or verified recipient ownership, and remain strictly excluded from historical Optimism funding, USD coverage, and observed funding rankings."
          />

          <Card
            title="Execute Live Sepolia Testnet Transfer"
            subtitle="Every transfer requires explicit MetaMask authorization. STRATUM never requests private keys or recovery phrases."
            action={
              !address ? (
                <button
                  type="button"
                  onClick={connect}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500"
                >
                  <Wallet className="h-3.5 w-3.5" /> Connect MetaMask
                </button>
              ) : !isSepolia ? (
                <button
                  type="button"
                  onClick={switchToSepolia}
                  className="rounded-lg bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-amber-500"
                >
                  Switch MetaMask to Sepolia
                </button>
              ) : (
                <StatusBadge status={`SEPOLIA READY · ${balanceEth ?? "0"} ETH`} />
              )
            }
          >
            <form onSubmit={handleLiveSend} className="grid gap-4 md:grid-cols-2">
              <label className="text-xs text-slate-300">
                Software Project (Demonstration Context)
                <select
                  value={selectedProjectId}
                  onChange={(e) => setSelectedProjectId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.id})
                    </option>
                  ))}
                </select>
              </label>

              <label className="text-xs text-slate-300">
                Test ETH Amount (SepoliaETH)
                <input
                  type="number"
                  step="0.0001"
                  min="0.0001"
                  value={ethAmount}
                  onChange={(e) => setEthAmount(e.target.value)}
                  required
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                />
              </label>

              <label className="text-xs text-slate-300 md:col-span-2">
                Demonstration Recipient Wallet Address (0x…)
                <input
                  type="text"
                  value={recipientAddr}
                  onChange={(e) => setRecipientAddr(e.target.value)}
                  placeholder="0xda6bae2826d7ad412b8d73ffd44084f463701cea"
                  required
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                />
              </label>

              <div className="flex flex-wrap items-center justify-between gap-3 md:col-span-2">
                <div className="text-[11px] text-slate-400">
                  Network locked to <strong>Ethereum Sepolia (11155111)</strong> · Backend independently verifies via JSON-RPC after confirmation.
                </div>
                <button
                  type="submit"
                  disabled={!address || txStage === "pending" || txStage === "verifying"}
                  className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  <Send className="h-3.5 w-3.5" />
                  {txStage === "pending"
                    ? "Waiting for Sepolia Confirmation…"
                    : txStage === "verifying"
                    ? "Verifying on Backend RPC…"
                    : "Review & Authorize in MetaMask"}
                </button>
              </div>
            </form>

            {txStage !== "idle" && (
              <div className="mt-4 space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-slate-200">Transaction Status:</span>
                    <StatusBadge status={txStage.toUpperCase()} />
                    <StatusBadge status="TESTNET_DEMO" />
                  </div>
                  {txHashOut && (
                    <a
                      href={`${SEPOLIA_EXPLORER_TX}${txHashOut}`}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                    >
                      View on Sepolia Etherscan <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
                {txMessage && <p className="text-slate-300">{txMessage}</p>}
                {txHashOut && <p className="font-mono text-[11px] text-sky-300">Tx Hash: {txHashOut}</p>}
                {liveVerified && (
                  <p className="font-mono text-[11px] text-emerald-300">
                    RPC Verified: Block {liveVerified.block_number} · {liveVerified.value_eth} SepoliaETH ({liveVerified.value_wei} wei) · SHA-256 {shortHash(liveVerified.evidence_sha256, 10)}
                  </p>
                )}
              </div>
            )}
          </Card>

          <Card
            title={`Persisted Sepolia Testnet Transfers (${sepoliaTransfers.length})`}
            subtitle="Strictly labelled TESTNET_DEMO — independently verified via Ethereum Sepolia JSON-RPC"
          >
            {sepoliaTransfers.length === 0 ? (
              <EmptyState message="No Sepolia testnet transfers verified yet. Send one above or verify an existing hash in the Verify Transaction tab." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
                    <tr>
                      <th className="pb-2.5 pr-4">Label</th>
                      <th className="pb-2.5 pr-4">Tx Hash</th>
                      <th className="pb-2.5 pr-4">Project</th>
                      <th className="pb-2.5 pr-4">Amount</th>
                      <th className="pb-2.5 pr-4">Block</th>
                      <th className="pb-2.5 pr-4">Status</th>
                      <th className="pb-2.5 text-right">Explorer</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {sepoliaTransfers.map((st) => (
                      <tr key={st.chain_tx_id} className="hover:bg-slate-800/35">
                        <td className="py-2.5 pr-4">
                          <StatusBadge status={st.label} />
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-sky-300">{shortHash(st.tx_hash, 10)}</td>
                        <td className="py-2.5 pr-4 text-slate-300">{st.project_name || "Unassigned"}</td>
                        <td className="py-2.5 pr-4 tabular-nums font-medium text-white">{st.value_eth} SepoliaETH</td>
                        <td className="py-2.5 pr-4 tabular-nums text-slate-400">{st.block_number ?? "—"}</td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge status={st.tx_status} />
                        </td>
                        <td className="py-2.5 text-right">
                          <a
                            href={st.explorer_url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-sky-400 hover:underline"
                          >
                            Sepolia Etherscan <ExternalLink className="h-3 w-3" />
                          </a>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {activeTab === "verify_tx" && (
        <div className="space-y-6">
          <ScenarioBanner
            label="INDEPENDENT JSON-RPC VERIFICATION"
            message="Backend verifies chain ID (11155111), receipt status, sender, recipient, exact wei amount, block number/timestamp, gas fees, and confirmations directly against Ethereum Sepolia JSON-RPC. Frontend details are never trusted."
          />

          <Card title="Verify Existing Sepolia Transaction Hash">
            <form onSubmit={handleVerifyTx} className="grid gap-4 md:grid-cols-3">
              <label className="text-xs text-slate-300 md:col-span-2">
                Ethereum Sepolia Transaction Hash (0x…)
                <input
                  type="text"
                  value={verifyHashInput}
                  onChange={(e) => setVerifyHashInput(e.target.value)}
                  placeholder="0x00245136a21b68267ffecb93cccf3138367b1c77b9eea8e92709b4ca88623d1d"
                  required
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                />
              </label>

              <label className="text-xs text-slate-300">
                Associate Project (Optional)
                <select
                  value={verifyProjectId}
                  onChange={(e) => setVerifyProjectId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                >
                  <option value="">None (Standalone Verification)</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>

              <div className="md:col-span-3 flex items-center justify-end">
                <button
                  type="submit"
                  disabled={verifyingRpc || !verifyHashInput.trim()}
                  className="inline-flex items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-50"
                >
                  <ShieldCheck className="h-4 w-4" />
                  {verifyingRpc ? "Querying Sepolia RPC…" : "Verify via Sepolia RPC"}
                </button>
              </div>
            </form>
          </Card>

          {verifyErr && <ErrorBanner error={verifyErr} />}

          {verifiedTx && (
            <Card
              title="Verified Ethereum Sepolia Transaction Record"
              subtitle={`Chain-Aware ID: ${verifiedTx.chain_tx_id}`}
              action={
                <a
                  href={verifiedTx.explorer_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs text-sky-300 hover:border-sky-500"
                >
                  Sepolia Etherscan <ExternalLink className="h-3.5 w-3.5" />
                </a>
              }
            >
              <VerifiedBanner
                message={`${verifiedTx.tx_status} on Ethereum Sepolia (Chain ID ${verifiedTx.chain_id}) · ${verifiedTx.value_eth} SepoliaETH (${verifiedTx.value_wei} wei) · Block ${verifiedTx.block_number} (${verifiedTx.confirmations} confirmations). Persisted as TESTNET_DEMO.`}
              />
              <div className="mt-4 grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <div className="text-slate-400">Sender (from)</div>
                  <div className="mt-1 break-all font-mono text-slate-100">{verifiedTx.from_address}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <div className="text-slate-400">Recipient (to)</div>
                  <div className="mt-1 break-all font-mono text-slate-100">{verifiedTx.to_address || "Contract Creation"}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <div className="text-slate-400">Exact Amount</div>
                  <div className="mt-1 font-semibold text-emerald-300">{verifiedTx.value_eth} SepoliaETH</div>
                  <div className="font-mono text-[11px] text-slate-400">{verifiedTx.value_wei} wei</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <div className="text-slate-400">Block &amp; Timestamp</div>
                  <div className="mt-1 font-semibold text-slate-100">Block #{verifiedTx.block_number}</div>
                  <div className="text-[11px] text-slate-400">{verifiedTx.block_timestamp || "—"}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <div className="text-slate-400">Gas Fee &amp; Confirmations</div>
                  <div className="mt-1 text-slate-100">{verifiedTx.gas_fee_eth} ETH ({verifiedTx.gas_used} gas)</div>
                  <div className="text-[11px] text-slate-400">{verifiedTx.confirmations} confirmations</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <div className="text-slate-400">Evidence SHA-256</div>
                  <div className="mt-1 break-all font-mono text-[11px] text-sky-300">{verifiedTx.evidence_sha256}</div>
                </div>
              </div>
              <div className="mt-3 flex items-center gap-2 text-[11px] text-amber-300">
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                <span>{verifiedTx.disclaimer}</span>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
