"use client";

import React, { useEffect, useRef, useState } from "react";
import cytoscape, { Core } from "cytoscape";
import { Crosshair, Search, ZoomIn, ZoomOut } from "lucide-react";
import { apiGet, fmtNum } from "@/lib/api";
import { Card, ErrorBanner, InfoBanner, LoadingState, StatusBadge } from "@/components/ui";

interface GraphResponse {
  source: string;
  snapshot_id: string;
  scope_disclaimer?: string;
  total_nodes_in_snapshot?: number;
  total_root_context_edges?: number;
  returned_nodes?: number;
  returned_edges?: number;
  elements: {
    nodes: Array<{ data: Record<string, unknown> }>;
    edges: Array<{ data: Record<string, unknown> }>;
  };
}

interface CriticalityItem {
  package_id: string;
  canonical_package_id: string;
  criticality_score: number | null;
  weighted_dependent_count?: number;
  direct_dependent_count?: number;
  indirect_only_dependent_count?: number;
  global_v3alpha_dependent_count: number | null;
}

interface BlastRadiusResponse {
  source: string;
  snapshot_id: string;
  target_entity_id?: string;
  total_affected_identities?: number;
  direct_dependent_count?: number;
  indirect_only_dependent_count?: number;
  affected_identities?: Array<{ entity_id?: string; min_depth?: number; shortest_path?: string[] } | string>;
  dependents?: Array<{ package_id: string; min_depth: number; shortest_path?: string[] }>;
}

export default function DependencyMapperPage() {
  const cyContainerRef = useRef<HTMLDivElement | null>(null);
  const cyRef = useRef<Core | null>(null);

  const [search, setSearch] = useState("");
  const [maxNodes, setMaxNodes] = useState(90);
  const [graph, setGraph] = useState<GraphResponse | null>(null);
  const [crit, setCrit] = useState<CriticalityItem[]>([]);
  const [selectedNode, setSelectedNode] = useState<Record<string, unknown> | null>(null);
  const [blast, setBlast] = useState<BlastRadiusResponse | null>(null);
  const [blastLoading, setBlastLoading] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadGraph = (q = search, limit = maxNodes) => {
    setLoading(true);
    setError(null);
    Promise.all([
      apiGet<GraphResponse>("/api/v1/dependencies/graph", { source: "joel", search: q, max_nodes: limit }),
      apiGet<{ items: CriticalityItem[] }>("/api/v1/dependencies/criticality", { search: q, limit: 40 }),
    ])
      .then(([g, c]) => {
        setGraph(g);
        setCrit(c.items);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadGraph("", 90);
  }, []);

  const fetchBlastRadius = (pkgId: string) => {
    setBlastLoading(true);
    apiGet<BlastRadiusResponse>("/api/v1/dependencies/blast-radius", { package_id: pkgId })
      .then((res) => {
        setBlast(res);
        // Highlight affected nodes in Cytoscape if mounted
        const cy = cyRef.current;
        if (cy) {
          cy.elements().removeClass("highlighted target-node");
          const targetCanonical = pkgId.startsWith("package:") ? pkgId : `package:${pkgId}`;
          const tNode = cy.getElementById(targetCanonical);
          if (tNode.length) {
            tNode.addClass("target-node");
            tNode.predecessors().addClass("highlighted");
          }
        }
      })
      .catch((e) => setError(e.message))
      .finally(() => setBlastLoading(false));
  };

  useEffect(() => {
    if (!cyContainerRef.current || !graph?.elements) return;
    if (cyRef.current) {
      cyRef.current.destroy();
      cyRef.current = null;
    }

    const cy = cytoscape({
      container: cyContainerRef.current,
      elements: [...graph.elements.nodes, ...graph.elements.edges],
      style: [
        {
          selector: "node",
          style: {
            label: "data(label)",
            "font-size": "9px",
            color: "#cbd5e1",
            "background-color": "#38bdf8",
            width: 18,
            height: 18,
            "text-valign": "top",
            "text-margin-y": -4,
          },
        },
        {
          selector: "node[?is_seed]",
          style: {
            "background-color": "#10b981",
            width: 26,
            height: 26,
            "font-weight": "bold",
            color: "#ffffff",
          },
        },
        {
          selector: "edge",
          style: {
            width: 1.2,
            "line-color": "#334155",
            "target-arrow-color": "#475569",
            "target-arrow-shape": "triangle",
            "curve-style": "bezier",
          },
        },
        {
          selector: ".target-node",
          style: {
            "background-color": "#f43f5e",
            "border-width": 3,
            "border-color": "#fecdd3",
            width: 30,
            height: 30,
          },
        },
        {
          selector: ".highlighted",
          style: {
            "background-color": "#f59e0b",
            "line-color": "#f59e0b",
            "target-arrow-color": "#f59e0b",
            width: 2.2,
          },
        },
      ],
      layout: {
        name: "cose",
        animate: false,
        idealEdgeLength: () => 75,
        nodeRepulsion: () => 4500,
      },
    });

    cy.on("tap", "node", (evt) => {
      const d = evt.target.data();
      setSelectedNode(d);
      if (d.joel_id || d.id) {
        fetchBlastRadius(String(d.joel_id || d.id));
      }
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, [graph]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">F3 · Dependency Intelligence</h1>
          <p className="mt-1 text-sm text-slate-400">
            Interactive occurrence-aware dependency graph (558 nodes, 1,609 root-context edges), depth-weighted criticality, and reverse blast radius.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadGraph(search, maxNodes);
          }}
          className="flex flex-wrap items-center gap-2"
        >
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search package (e.g. viem, solana, ethers)…"
              className="w-64 rounded-lg border border-slate-700 bg-slate-900 py-2 pl-9 pr-3 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            />
          </div>
          <select
            value={maxNodes}
            onChange={(e) => setMaxNodes(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
          >
            <option value={60}>Max 60 nodes</option>
            <option value={90}>Max 90 nodes</option>
            <option value={150}>Max 150 nodes</option>
            <option value={250}>Max 250 nodes</option>
          </select>
          <button type="submit" className="rounded-lg bg-sky-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-sky-500">
            Update Graph
          </button>
        </form>
      </div>

      {graph?.scope_disclaimer && <InfoBanner message={graph.scope_disclaimer} />}
      {error && <ErrorBanner error={error} onRetry={() => loadGraph()} />}

      <Card
        title="Interactive Cytoscape.js Dependency Graph"
        subtitle={
          graph
            ? `Showing ${graph.returned_nodes} of ${graph.total_nodes_in_snapshot} nodes · ${graph.returned_edges} edges · Click any node to compute occurrence-aware blast radius`
            : "Loading graph…"
        }
        action={
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 1.25)}
              className="rounded border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:bg-slate-700"
              aria-label="Zoom in"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => cyRef.current?.zoom(cyRef.current.zoom() * 0.8)}
              className="rounded border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:bg-slate-700"
              aria-label="Zoom out"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => cyRef.current?.fit(undefined, 24)}
              className="rounded border border-slate-700 bg-slate-800 p-1.5 text-slate-300 hover:bg-slate-700"
              aria-label="Fit graph"
            >
              <Crosshair className="h-3.5 w-3.5" />
            </button>
          </div>
        }
      >
        {loading ? (
          <LoadingState message="Rendering dependency graph…" />
        ) : (
          <div ref={cyContainerRef} className="h-[460px] w-full rounded-lg border border-slate-800 bg-[#070b14]" />
        )}
        <div className="mt-3 flex flex-wrap items-center gap-4 text-[11px] text-slate-400">
          <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-emerald-500" /> Seed package</span>
          <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-sky-400" /> Transitive dependency</span>
          <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-rose-500" /> Selected target</span>
          <span className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-amber-500" /> Blast radius reverse dependents</span>
        </div>
      </Card>

      {(selectedNode || blast || blastLoading) && (
        <Card
          title={`Blast Radius Inspector${blast?.target_entity_id ? ` · ${blast.target_entity_id}` : ""}`}
          subtitle="Occurrence-aware reverse dependency traversal (sampled ecosystem scope — never mixed with global registry counts)"
        >
          {blastLoading ? (
            <LoadingState message="Computing blast radius…" />
          ) : (
            <div className="grid gap-4 md:grid-cols-3">
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs">
                <div className="text-slate-400">Sampled Unique Affected</div>
                <div className="mt-1 text-2xl font-bold text-rose-400">{blast?.total_affected_identities ?? 0}</div>
                <div className="mt-1 text-slate-400">
                  Direct: {blast?.direct_dependent_count ?? 0} · Indirect: {blast?.indirect_only_dependent_count ?? 0}
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-4 text-xs md:col-span-2">
                <div className="mb-2 font-semibold text-slate-200">Affected Dependent Identities &amp; Shortest Paths</div>
                <div className="max-h-48 space-y-1.5 overflow-auto">
                  {(blast?.affected_identities || []).slice(0, 25).map((item, idx) => {
                    const label = typeof item === "string" ? item : item.entity_id || JSON.stringify(item);
                    const depth = typeof item === "object" && item.min_depth !== undefined ? `depth ${item.min_depth}` : null;
                    return (
                      <div key={idx} className="flex items-center justify-between rounded bg-slate-900 px-2.5 py-1.5 font-mono text-[11px] text-slate-300">
                        <span className="truncate">{label}</span>
                        {depth && <StatusBadge status={depth} />}
                      </div>
                    );
                  })}
                  {(!blast?.affected_identities || blast.affected_identities.length === 0) && (
                    <div className="text-slate-500">No reverse dependents recorded in this sampled graph.</div>
                  )}
                </div>
              </div>
            </div>
          )}
        </Card>
      )}

      <Card
        title={`Criticality Rankings (${crit.length} shown)`}
        subtitle="Sampled depth-weighted criticality vs separate global deps.dev v3alpha dependent counts"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[11px] uppercase text-slate-400">
              <tr>
                <th className="pb-2.5 pr-4">Package@Version</th>
                <th className="pb-2.5 pr-4">Normalized Criticality</th>
                <th className="pb-2.5 pr-4">Sampled Direct</th>
                <th className="pb-2.5 pr-4">Sampled Indirect</th>
                <th className="pb-2.5 pr-4">Global v3alpha Count</th>
                <th className="pb-2.5 text-right">Blast Radius</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {crit.map((c) => (
                <tr key={c.package_id} className="hover:bg-slate-800/35">
                  <td className="py-2 pr-4 font-mono text-sky-300">{c.package_id}</td>
                  <td className="py-2 pr-4 tabular-nums font-semibold text-slate-100">{fmtNum(c.criticality_score, 4)}</td>
                  <td className="py-2 pr-4 tabular-nums text-slate-300">{c.direct_dependent_count ?? 0}</td>
                  <td className="py-2 pr-4 tabular-nums text-slate-300">{c.indirect_only_dependent_count ?? 0}</td>
                  <td className="py-2 pr-4 tabular-nums text-slate-400">
                    {c.global_v3alpha_dependent_count !== null ? fmtNum(c.global_v3alpha_dependent_count, 0) : "N/A"}
                  </td>
                  <td className="py-2 text-right">
                    <button
                      type="button"
                      onClick={() => fetchBlastRadius(c.package_id)}
                      className="rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-[11px] text-amber-300 hover:border-amber-500"
                    >
                      Inspect Blast
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
