"""Phase 6: Evidence-backed HTML & PDF report generator and SHA-256 fingerprint verifier.

Integrity notice (STRATUM §3.5):
A matching SHA-256 fingerprint proves only that the report has not been modified since
publication. It does NOT prove factual accuracy; factual accuracy rests on the linked
raw evidence records.
"""

from __future__ import annotations

import hashlib
import html
import io
import json
import uuid
from datetime import datetime, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

REPORT_INTEGRITY_NOTICE = (
    "INTEGRITY VS ACCURACY: This canonical SHA-256 fingerprint proves only that the report "
    "contents have not been altered since publication. It does NOT prove factual accuracy. "
    "Factual accuracy is established independently by the cited public evidence trail."
)


def compute_report_fingerprint(report_payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 over sorted JSON bytes excluding `canonical_sha256`."""
    copy_payload = dict(report_payload)
    copy_payload["canonical_sha256"] = None
    canonical_bytes = json.dumps(
        copy_payload, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


def build_evidence_report(
    *,
    target_id: str,
    target_name: str,
    snapshot_id: str,
    dataset_status: str,
    method_versions: dict[str, str],
    funding_history: dict[str, Any],
    criticality_and_blast: dict[str, Any],
    maintenance_and_gaps: dict[str, Any],
    simulation_result: dict[str, Any] | None,
    allocation_result: dict[str, Any] | None,
    evidence_citations: list[dict[str, Any]],
    limitations: list[str],
    sepolia_testnet_transfers: list[dict[str, Any]] | None = None,
    report_id: str | None = None,
) -> dict[str, Any]:
    """Build a canonical evidence-backed report payload with SHA-256 fingerprint."""
    rid = report_id or f"report-{snapshot_id}-{uuid.uuid4().hex[:10]}"
    all_limitations = list(limitations)
    if REPORT_INTEGRITY_NOTICE not in all_limitations:
        all_limitations.append(REPORT_INTEGRITY_NOTICE)

    payload: dict[str, Any] = {
        "schema_version": "1.0.0",
        "report_id": rid,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "target_id": target_id,
        "target_name": target_name,
        "snapshot_id": snapshot_id,
        "dataset_status": dataset_status,
        "method_versions": method_versions,
        "integrity_notice": REPORT_INTEGRITY_NOTICE,
        "funding_history": funding_history,
        "criticality_and_blast": criticality_and_blast,
        "maintenance_and_gaps": maintenance_and_gaps,
        "simulation_result": simulation_result,
        "allocation_result": allocation_result,
        "evidence_citations": evidence_citations,
        "sepolia_testnet_transfers": sepolia_testnet_transfers or [],
        "limitations": all_limitations,
        "canonical_sha256": None,
    }
    payload["canonical_sha256"] = compute_report_fingerprint(payload)
    return payload


def verify_report_fingerprint(
    report_payload: dict[str, Any],
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Recompute canonical SHA-256 and compare against embedded and/or expected hash."""
    computed = compute_report_fingerprint(report_payload)
    embedded = report_payload.get("canonical_sha256")
    matches_embedded = embedded == computed if embedded else False
    matches_expected = (expected_sha256.lower().strip() == computed) if expected_sha256 else True
    valid = bool(matches_embedded and matches_expected)
    return {
        "valid": valid,
        "computed_sha256": computed,
        "embedded_sha256": embedded,
        "expected_sha256": expected_sha256,
        "integrity_notice": REPORT_INTEGRITY_NOTICE,
    }


def render_report_html(report: dict[str, Any]) -> str:
    """Render an XSS-safe standalone HTML evidence report."""
    e = lambda v: html.escape(str(v if v is not None else "Unknown"))
    funding = report.get("funding_history") or {}
    crit = report.get("criticality_and_blast") or {}
    gaps = report.get("maintenance_and_gaps") or {}
    sim = report.get("simulation_result")
    alloc = report.get("allocation_result")
    citations = report.get("evidence_citations") or []
    limitations = report.get("limitations") or []

    cite_rows = "".join(
        f"<tr><td class='mono'>{e(c.get('evidence_id'))}</td>"
        f"<td>{e(c.get('source_type'))}</td>"
        f"<td><a href='{e(c.get('source_url'))}' target='_blank' rel='noopener noreferrer'>{e(c.get('source_url'))}</a></td>"
        f"<td class='mono'>{e((c.get('raw_sha256') or '')[:16])}...</td></tr>"
        for c in citations[:40]
    ) or "<tr><td colspan='4'>No direct evidence citations attached.</td></tr>"

    sim_block = ""
    if sim:
        alt_rows = "".join(
            f"<tr><td>{e(a['label'])}</td><td>${a['p10_usd']:,.2f}</td>"
            f"<td>${a['median_usd']:,.2f}</td><td>${a['p90_usd']:,.2f}</td></tr>"
            for a in sim.get("alternatives", [])
        )
        sim_block = f"""
        <h2>4. Maintainer-Loss Simulation (SCENARIO MODEL — Seed {e(sim.get('seed'))})</h2>
        <p class="warn">{e(sim.get('disclaimer'))}</p>
        <table><thead><tr><th>Alternative</th><th>P10 (USD)</th><th>Median (USD)</th><th>P90 (USD)</th></tr></thead>
        <tbody>{alt_rows}</tbody></table>
        """

    alloc_block = ""
    if alloc:
        rec_rows = "".join(
            f"<tr><td>{e(r['canonical_name'])}</td><td>${r['allocated_usd']:,.2f}</td>"
            f"<td>${r['loss_reduction_usd']:,.2f}</td><td>{e(r['rationale'])}</td></tr>"
            for r in alloc.get("recommendations", [])[:15]
        )
        alloc_block = f"""
        <h2>5. Capital Allocation Recommendations ({e(alloc.get('planning_mode'))})</h2>
        <p class="warn">{e(alloc.get('disclaimer'))}</p>
        <p>Budget: <strong>${alloc.get('budget_usd', 0):,.2f}</strong> | Total Allocated: <strong>${alloc.get('total_allocated_usd', 0):,.2f}</strong> | Modeled Loss Reduction: <strong>${alloc.get('total_loss_reduction_usd', 0):,.2f}</strong></p>
        <table><thead><tr><th>Recipient</th><th>Allocated</th><th>Loss Reduction</th><th>Rationale</th></tr></thead>
        <tbody>{rec_rows or '<tr><td colspan="4">All candidates excluded due to insufficient observed data.</td></tr>'}</tbody></table>
        """

    lim_items = "".join(f"<li>{e(l)}</li>" for l in limitations)
    sep_txs = report.get("sepolia_testnet_transfers") or []
    sep_block = ""
    if sep_txs:
        sep_rows = "".join(
            f"<tr><td class='mono'>{e(t.get('tx_hash'))}</td>"
            f"<td><strong>{e(t.get('label', 'TESTNET_DEMO'))}</strong></td>"
            f"<td>{e(t.get('value_eth'))} SepoliaETH ({e(t.get('value_wei'))} wei)</td>"
            f"<td>{e(t.get('block_number'))}</td>"
            f"<td class='mono'>{e((t.get('evidence_sha256') or '')[:16])}...</td></tr>"
            for t in sep_txs[:20]
        )
        sep_block = f"""
        <h2>Sepolia Testnet Demonstration Transfers (TESTNET_DEMO — Excluded from Real Funding)</h2>
        <p class="warn">TESTNET_DEMO ONLY: Sepolia transfers use test ETH with zero monetary value. They are NOT evidence of actual project funding or verified recipient ownership and are excluded from USD coverage and observed rankings.</p>
        <table><thead><tr><th>Tx Hash</th><th>Label</th><th>Amount</th><th>Block</th><th>Evidence SHA-256</th></tr></thead>
        <tbody>{sep_rows}</tbody></table>
        """

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>STRATUM Evidence Report — {e(report.get('target_name'))}</title>
<style>
  body{{font-family:Inter,system-ui,sans-serif;max-width:980px;margin:32px auto;padding:0 20px;color:#0f172a;line-height:1.5}}
  h1,h2{{color:#0f172a;border-bottom:1px solid #cbd5e1;padding-bottom:6px}}
  .meta{{background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:14px;font-size:13px}}
  .mono{{font-family:ui-monospace,Consolas,monospace;font-size:12px;word-break:break-all}}
  .warn{{background:#fef3c7;border-left:4px solid #d97706;padding:10px 12px;font-size:13px}}
  table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px}}
  th,td{{border:1px solid #cbd5e1;padding:8px;text-align:left;vertical-align:top}}
  th{{background:#f1f5f9}}
</style>
</head>
<body>
  <h1>STRATUM Economic Intelligence Report</h1>
  <div class="meta">
    <div><strong>Report ID:</strong> <span class="mono">{e(report.get('report_id'))}</span></div>
    <div><strong>Target:</strong> {e(report.get('target_name'))} (<span class="mono">{e(report.get('target_id'))}</span>)</div>
    <div><strong>Snapshot:</strong> <span class="mono">{e(report.get('snapshot_id'))}</span> ({e(report.get('dataset_status'))}) | <strong>Generated:</strong> {e(report.get('generated_at'))}</div>
    <div><strong>Canonical SHA-256 Fingerprint:</strong> <span class="mono">{e(report.get('canonical_sha256'))}</span></div>
  </div>
  <p class="warn">{e(report.get('integrity_notice'))}</p>

  <h2>1. Funding History & Attribution</h2>
  <p>Observed Grants: <strong>{e(funding.get('grant_count', 0))}</strong> | Verified Transfers: <strong>{e(funding.get('transfer_count', 0))}</strong> | Confirmed Attributed Funding: <strong>{e(funding.get('known_attributed_amount'))}</strong> ({e(funding.get('funding_status', 'UNKNOWN'))})</p>

  <h2>2. Dependency Criticality & Blast Radius</h2>
  <p>Criticality Score (C_p): <strong>{e(crit.get('criticality'))}</strong> | Observed Scoped Dependents: <strong>{e(crit.get('observed_dependents'))}</strong> | Global v3alpha Count (separate): <strong>{e(crit.get('global_dependent_count'))}</strong></p>

  <h2>3. Maintenance Risk & Funding Gaps</h2>
  <p>Bus Factor Proxy (B_p): <strong>{e(gaps.get('bus_factor_proxy'))}</strong> | Concentration (R_p): <strong>{e(gaps.get('concentration_r'))}</strong> | Maintenance Requirement (USD/yr): <strong>{e(gaps.get('maintenance_requirement_usd'))}</strong> | Funding Coverage: <strong>{e(gaps.get('funding_coverage'))}</strong> | Ranking Status: <strong>{e(gaps.get('ranking_status'))}</strong></p>

  {sim_block}
  {alloc_block}
  {sep_block}

  <h2>6. Evidence Citations ({len(citations)} total)</h2>
  <table><thead><tr><th>Evidence ID</th><th>Source Type</th><th>Source URL</th><th>Raw SHA-256</th></tr></thead>
  <tbody>{cite_rows}</tbody></table>

  <h2>7. Stated Limitations & Methodology</h2>
  <ul>{lim_items}</ul>
</body>
</html>
"""


def render_report_pdf(report: dict[str, Any]) -> bytes:
    """Render a genuine downloadable PDF document using ReportLab."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=42, rightMargin=42, topMargin=42, bottomMargin=42)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=16, spaceAfter=8)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=9, leading=13)
    mono = ParagraphStyle("Mono", parent=styles["BodyText"], fontName="Courier", fontSize=8, leading=11)

    esc = lambda v: html.escape(str(v if v is not None else "Unknown"))
    story = [
        Paragraph(f"STRATUM Evidence-Backed Report: {esc(report.get('target_name'))}", h1),
        Paragraph(f"<b>Report ID:</b> {esc(report.get('report_id'))} | <b>Snapshot:</b> {esc(report.get('snapshot_id'))} ({esc(report.get('dataset_status'))})", body),
        Paragraph(f"<b>Canonical SHA-256 Fingerprint:</b> {esc(report.get('canonical_sha256'))}", mono),
        Spacer(1, 6),
        Paragraph(f"<i>{esc(report.get('integrity_notice'))}</i>", body),
    ]

    funding = report.get("funding_history") or {}
    crit = report.get("criticality_and_blast") or {}
    gaps = report.get("maintenance_and_gaps") or {}

    summary_rows = [
        ["Dimension", "Observed / Modeled Value"],
        ["Target ID", str(report.get("target_id"))],
        ["Grant Awards / Verified Transfers", f"{funding.get('grant_count', 0)} grants / {funding.get('transfer_count', 0)} transfers"],
        ["Attributed Funding", f"{funding.get('known_attributed_amount')} ({funding.get('funding_status', 'UNKNOWN')})"],
        ["Criticality (C_p) / Dependents", f"{crit.get('criticality')} / {crit.get('observed_dependents')} observed"],
        ["Bus Factor Proxy / Maintenance Req", f"B_p={gaps.get('bus_factor_proxy')} / {gaps.get('maintenance_requirement_usd')}"],
        ["Funding Coverage / Ranking", f"{gaps.get('funding_coverage')} / {gaps.get('ranking_status')}"],
    ]
    tbl = Table(summary_rows, colWidths=[180, 340])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.extend([Spacer(1, 8), tbl])

    sim = report.get("simulation_result")
    if sim:
        story.append(Paragraph(f"Maintainer-Loss Simulation (SCENARIO — seed={sim.get('seed')})", h2))
        alt_rows = [["Alternative", "P10 USD", "Median USD", "P90 USD"]]
        for a in sim.get("alternatives", []):
            alt_rows.append([a["label"], f"${a['p10_usd']:,.2f}", f"${a['median_usd']:,.2f}", f"${a['p90_usd']:,.2f}"])
        atbl = Table(alt_rows, colWidths=[220, 100, 100, 100])
        atbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(atbl)

    story.append(Paragraph(f"Evidence Citations ({len(report.get('evidence_citations') or [])} total, top 15 shown)", h2))
    for cite in (report.get("evidence_citations") or [])[:15]:
        story.append(
            Paragraph(
                f"• <b>{esc(cite.get('evidence_id'))}</b> [{esc(cite.get('source_type'))}] — {esc(cite.get('source_url'))}",
                mono,
            )
        )

    sep_txs = report.get("sepolia_testnet_transfers") or []
    if sep_txs:
        story.append(Paragraph(f"Sepolia Testnet Transfers (TESTNET_DEMO ONLY — {len(sep_txs)} recorded)", h2))
        story.append(
            Paragraph(
                "<i>TESTNET_DEMO ONLY: Excluded from historical Optimism funding, USD coverage, and observed rankings. Does not establish real funding or recipient ownership.</i>",
                body,
            )
        )
        for st in sep_txs[:10]:
            story.append(
                Paragraph(
                    f"• <b>{esc(st.get('tx_hash'))}</b> | {esc(st.get('value_eth'))} SepoliaETH | Block {esc(st.get('block_number'))} | SHA-256 {esc((st.get('evidence_sha256') or '')[:16])}...",
                    mono,
                )
            )

    story.append(Paragraph("Limitations & Methodology", h2))
    for lim in report.get("limitations") or []:
        story.append(Paragraph(f"• {esc(lim)}", body))

    doc.build(story)
    return buf.getvalue()
