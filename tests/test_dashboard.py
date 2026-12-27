import json
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread

import pytest
from pydantic import ValidationError

from agentloadlab.dashboard import (
    DATA,
    GRID,
    AdviceInput,
    InspectorInput,
    Override,
    Scenario,
    Server,
    advise,
    catalog,
    context,
    forecast,
    inspect_artifact,
    options,
    run_curve,
    studies,
)


def test_catalog_covers_each_family_and_reference_engine():
    demos = catalog()["demos"]
    assert {item["family"] for item in demos.values()} == {
        "invoice",
        "support-rag",
        "engineering-agent",
    }
    for topology in ("invoice-erp", "support-api", "engineering-inference"):
        spec = Scenario(topology=topology, grid=GRID)
        cfg, features = context(spec)
        assert cfg.simulation.backend_id == topology.removeprefix("invoice-")
        assert features.dataset.size == 25 and features.dataset.origin == "simulated"
        _, rows = run_curve(spec, features, options())
        expected = demos[topology]["initial"]["baseline"]
        assert [(p["throughput"], p["p95"]) for p in rows] == [
            (p["throughput"], p["p95"]) for p in expected
        ]


def test_hypothetical_resource_change_preserves_baseline():
    spec = Scenario(
        topology="invoice-inference",
        grid=(2, 4, 8, 12),
        overrides=(Override(target="llm", kind="workers", value=3),),
    )
    output = forecast(spec)
    base, changed = output["baseline"][-1], output["scenario"][-1]
    assert (base["n"], changed["n"]) == (12, 12)
    assert base["throughput"] == 96 and changed["throughput"] > base["throughput"]
    assert next(d for d in context(spec)[1].declared if d.service == "llm").workers == 1


@pytest.mark.parametrize("grid", [(0, 2), (2, 2), (4, 2), (2, 33), tuple(range(1, 10))])
def test_grid_guards(grid):
    with pytest.raises(ValidationError):
        Scenario(topology="invoice-erp", grid=grid)


def test_unknown_topologies_and_incompatible_modification_are_rejected():
    with pytest.raises(ValueError, match="Unknown bundled"):
        forecast(Scenario(topology="unknown", grid=(2,)))
    with pytest.raises(ValueError, match="does not model"):
        forecast(
            Scenario(
                topology="invoice-erp",
                grid=(2,),
                method="B0",
                overrides=(Override(target="erp", kind="workers", value=2),),
            )
        )


def test_advice_uses_same_proposal_and_preserves_abstention():
    s = Scenario(topology="invoice-erp", grid=GRID)
    present = advise(AdviceInput(scenario=s, current=8))["records"][0]["decision"]
    preview = catalog()["demos"]["invoice-erp"]["initial_advice"]["records"][0][
        "decision"
    ]
    assert present == preview
    assert present["action"] in {"SCALE_UP", "SCALE_DOWN", "HOLD"}
    missing = advise(AdviceInput(scenario=s, current=8, withhold_tail=True))["records"][
        0
    ]["decision"]
    assert (
        missing["action"] == "ABSTAIN"
        and missing["observed_checks"]["p95_ms"] == "unknown"
    )


@pytest.mark.parametrize(
    ("kind", "example"),
    [
        ("features", "calibration"),
        ("prediction", "prediction"),
        ("bootstrap", "bootstrap"),
        ("structural", "structural"),
        ("evidence", "evidence"),
        ("advisor", "advisor"),
    ],
)
def test_bundled_example_contracts(kind, example):
    artifact = json.loads((DATA / f"example-{example}.json").read_bytes())
    result = inspect_artifact(InspectorInput(kind=kind, artifact=artifact))
    assert result["schema_version"] == "1.0"
    with pytest.raises(ValidationError):
        inspect_artifact(InspectorInput(kind=kind, artifact={"unknown": True}))


def test_studies_match_the_authoritative_records():
    root = Path("research")
    pilot = json.loads((root / "pilot_results.json").read_bytes())
    controller = json.loads((root / "controller_evaluation_results.json").read_bytes())
    rows = {s["id"]: s for s in studies()["studies"]}
    assert len(rows) == 4
    b0 = next(
        m
        for m in rows["pilot"]["metrics"]
        if m["method"] == "B0" and not m.get("topology")
    )
    assert b0["mae"] == pilot["primary"]["b0_mae"]
    assert (
        rows["followup"]["verdict"] == "NO-GO"
        and rows["followup"]["matrix"]["false_safe"] == 3
    )
    assert rows["controller"]["policies"] == controller["overall"]
    assert len(studies()["windows"]) == len(controller["windows"])


def test_loopback_server_limits_cross_origin_and_artifact_paths():
    with Server(("127.0.0.1", 0)) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        port = server.server_port

        def request(method, path, body=None, headers=None):
            conn = HTTPConnection("127.0.0.1", port)
            try:
                conn.request(method, path, body=body, headers=headers or {})
                res = conn.getresponse()
                return res.status, res.getheader("Content-Security-Policy"), res.read()
            finally:
                conn.close()

        try:
            status, csp, page = request("GET", "/")
            assert status == 200 and "frame-ancestors 'none'" in csp
            assert b"AgentLoadLab" in page
            assert request("GET", "/api/bootstrap")[0] == 200
            assert request("GET", "/assets/../dashboard_data/catalog.json")[0] == 404
            assert (
                request("GET", "/api/studies", headers={"Host": "outside.invalid"})[0]
                == 403
            )
            assert (
                request(
                    "POST", "/api/forecast", "{}", {"Origin": "http://outside.invalid"}
                )[0]
                == 403
            )
            assert (
                request(
                    "POST", "/api/inspect", "{}", {"Content-Type": "application/json"}
                )[0]
                == 422
            )
            assert (
                request(
                    "POST",
                    "/api/forecast",
                    "",
                    {"Content-Type": "application/json", "Content-Length": "1000001"},
                )[0]
                == 413
            )
        finally:
            server.shutdown()
            worker.join()


def test_launcher_rejects_nonloopback(capsys):
    from argparse import Namespace

    from agentloadlab.dashboard import serve

    with pytest.raises(ValueError, match="loopback"):
        serve(Namespace(host="0.0.0.0", port=0, no_browser=True))
    assert not capsys.readouterr().out
