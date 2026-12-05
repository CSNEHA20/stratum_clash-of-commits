"""The local API must serve the reviewed real bundle and its risk analysis."""

import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen
from http.server import ThreadingHTTPServer

from app.server import load_state, make_handler


def test_local_api_uses_real_v2_and_preserves_unknowns():
    state = load_state()
    assert state["summary"]["snapshot_id"] == "real-v2"
    assert state["summary"]["dataset_status"] == "REAL"
    assert len(state["packages"]) == 20
    assert all(record["excluded_from_ranking"] for record in state["packages"])
    assert any(ref.get("source_url") for record in state["packages"] for ref in record["evidence_refs"])

    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        with urlopen(base + "/api/summary") as response:
            assert json.load(response)["snapshot_id"] == "real-v2"
        with urlopen(base + "/api/packages") as response:
            assert len(json.load(response)) == 20
        with urlopen(base + "/api/grants") as response:
            assert len(json.load(response)) == 45
        with urlopen(base + "/api/transfers") as response:
            assert len(json.load(response)) == 8
        try:
            urlopen(base + "/api/evidence?id=missing")
        except HTTPError as exc:
            assert exc.code == 404
        else:
            raise AssertionError("Missing evidence unexpectedly resolved")
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()
