"""Serve the reviewed real-v2 evidence and Member 2 risk analysis locally."""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from evidence.export import load_bundle
from evidence.release_validation import validate_real_release_paths
from risk.engine import evaluate_from_member1_risk_inputs
from risk.graph.builder import export_graph_json

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data" / "processed" / "real-v2"


def load_state() -> dict:
    bundle_path = DATASET / "bundle.json"
    validation = validate_real_release_paths(bundle_path, ROOT / "data" / "snapshots" / "real-v2")
    bundle = load_bundle(bundle_path)
    _, graph, risk, blasts = evaluate_from_member1_risk_inputs(DATASET / "member2_risk_inputs.json")
    if risk.is_synthetic or risk.snapshot_id != bundle.snapshot_id:
        raise ValueError("Risk engine did not consume the reviewed REAL snapshot")
    evidence = {record.evidence_id: record for record in bundle.evidence_index}
    packages = [record.model_dump(mode="json") for record in risk.records]
    for package in packages:
        for ref in package["evidence_refs"]:
            observed = evidence.get(ref["ref_id"])
            if observed:
                ref["source_url"] = observed.source_url
                ref["fetched_at"] = observed.fetched_at.isoformat()
                ref["response_hash"] = observed.raw_sha256
    grants = []
    for grant in bundle.grants:
        source = evidence[grant.evidence_ids[0]]
        grants.append({
            "grant_id": grant.grant_id, "recipient": grant.recipient_name_raw,
            "round_id": grant.round_id, "awarded_amount": grant.awarded_amount,
            "currency": grant.currency, "paid_amount": grant.paid_amount,
            "source_url": source.source_url, "source_locator": source.record_locator,
        })
    return {
        "summary": {
            "snapshot_id": bundle.snapshot_id, "as_of": bundle.as_of.isoformat(),
            "method_version": bundle.method_version, "dataset_status": bundle.dataset_status.value,
            "grant_count": len(bundle.grants), "transfer_count": len(bundle.transfers),
            "package_count": len(risk.records), "evidence_count": len(bundle.evidence_index),
            "source_completeness": bundle.source_completeness,
            "failed_captures": validation["non_success_entries"],
            "risk_excluded_count": len(risk.excluded_packages),
            "limitations": bundle.limitations,
        },
        "packages": packages,
        "grants": grants,
        "transfers": [record.model_dump(mode="json") for record in bundle.transfers],
        "graph": export_graph_json(graph),
        "blasts": {key: report.model_dump(mode="json") for key, report in blasts.items()},
        "evidence": {key: record.model_dump(mode="json") for key, record in evidence.items()},
    }


def make_handler(state: dict):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, data: object, status: int = 200) -> None:
            body = json.dumps(data, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            if parsed.path == "/":
                body = (Path(__file__).parent / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            routes = {
                "/api/summary": state["summary"],
                "/api/packages": state["packages"],
                "/api/grants": state["grants"],
                "/api/transfers": state["transfers"],
                "/api/graph": state["graph"],
            }
            if parsed.path in routes:
                self.respond(routes[parsed.path])
                return
            key = query.get("id", [""])[0]
            lookups = {
                "/api/package": {row["package_id"]: row for row in state["packages"]},
                "/api/blast-radius": state["blasts"],
                "/api/evidence": state["evidence"],
            }
            if parsed.path in lookups and key in lookups[parsed.path]:
                self.respond(lookups[parsed.path][key])
                return
            self.respond({"error": "Not found"}, 404)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description="STRATUM local real-data preview")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    state = load_state()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(state))
    print(f"STRATUM real-v2 preview: http://127.0.0.1:{args.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
