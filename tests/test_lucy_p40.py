"""P40 campaign adapter with a fake transport only.

No test constructs a QLMaaS client or contacts a network. All captures are
local_mock or local_synthetic, never hardware evidence.
"""
import json
import shutil
import socket
from pathlib import Path

import numpy as np
import pytest
from test_lucy_threshold import PROVIDER, mock_runtime

from photonic_balanced_partitioning.hardware import lucy_p40 as c
from photonic_balanced_partitioning.hardware import offline


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("P40 campaign unit test attempted a network connection")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)


@pytest.fixture(scope="module")
def sealed(tmp_path_factory):
    root = tmp_path_factory.mktemp("campaign")
    return c.campaign_plan(root / "plan", level="minimal", campaign_id="UNIT-TEST")


@pytest.fixture
def manifest(sealed, tmp_path):
    """Fresh copy per test: run() writes submission claims next to plans."""
    shutil.copytree(sealed.parent, tmp_path / "plan")
    return tmp_path / "plan/manifest.json"


def authorize(tmp_path, manifest, **override):
    ledger = tmp_path / "ledger"
    if not ledger.exists():
        c.ledger_init(ledger, manifest)
    totals = json.loads(manifest.read_text())["totals"]
    auth = {"schema": c.AUTH_SCHEMA, "authorized": True, "target": "Lucy/TGCC",
            "manifest_sha256": offline.digest(manifest.read_bytes()),
            "max_total_shots": totals["shots"], "max_jobs": totals["jobs"],
            "max_shots_each": totals["max_shots_each"], "expected_detector": "threshold",
            "expected_provider_name": PROVIDER, "campaign_ledger": str(ledger),
            "tgcc_project": "UNIT-TEST-PROJECT", "cost_estimate": "synthetic",
            "operator": "UNIT TEST ONLY", "approval_reference": "fake-transport-only",
            "capability_evidence": "synthetic fixture",
            **{k: True for k in c.CONFIRMATIONS}} | override
    path = tmp_path / "auth.json"
    path.write_text(json.dumps(auth))
    return path, ledger


def plan_path(manifest, position):
    entry = json.loads(manifest.read_text())["entries"][position - 1]
    return manifest.parent / entry["plan"]


def test_levels_and_manifest_are_interleaved_and_routed(manifest):
    data = json.loads(manifest.read_text())
    entries = data["entries"]
    assert [e["circuit_id"] for e in entries][:2] == ["identity", "hom"]
    assert [e["circuit_id"] for e in entries][-2:] == ["hom", "identity"]
    assert {e["circuit_id"] for e in entries} == set(c.CIRCUITS)
    assert data["totals"]["shots"] == sum(j["max_shots"] for b in c.LEVELS["minimal"] for j in b)
    rec = sum(j["max_shots"] for b in c.LEVELS["recommended"] for j in b)
    assert 50_000 <= rec <= 70_000
    for e in entries:
        plan = c.read_plan(manifest.parent / e["plan"])
        design = plan["design"]
        assert design["physical_input"] == [1, 0, 1, 0]
        assert design["physical_gates"][0] == {"kind": "PERM", "permutation": [0, 2, 1, 3]}
        assert max(design["verification"].values()) < 1e-10
        assert plan["max_samples"] == plan["max_shots"] <= c.HARD_LIMITS["max_shots_each"]


def test_p40_lossless_threshold_laws_from_sealed_archive(manifest):
    plan = c.read_plan(plan_path(manifest, 3))  # p40_r1_3
    law = plan["design"]["ideal_threshold_lossless"]
    assert plan["design"]["r"] == "1/3"
    # M = 0.4608: bunched mass appears as single clicks without PNR.
    singles = sum(v for k, v in law["bosonic"].items() if k.count("1") == 1)
    assert singles == pytest.approx(0.4608, abs=1e-12)
    assert law["bosonic"]["1100"] + law["bosonic"]["0011"] == pytest.approx(0.4608, abs=1e-12)


def test_tampered_plan_and_manifest_rejected(manifest):
    path = plan_path(manifest, 3)
    plan = json.loads(path.read_text())
    plan["design"]["physical_gates"][1]["theta"] = 1.0
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError):
        c.read_plan(path)
    with pytest.raises(ValueError, match="changed after sealing"):
        c.read_manifest(manifest)


@pytest.mark.parametrize("override", [
    {"authorized": False}, {"manifest_sha256": "0" * 64}, {"max_total_shots": 500},
    {"tgcc_project": "REPLACE_ME"}, {"cost_estimate": ""}, {"cost_reviewed": False},
    {"interleaving_order_reviewed": False}, {"expected_detector": "pnr"}])
def test_authorization_required_fields(tmp_path, manifest, override):
    auth, _ = authorize(tmp_path, manifest, **override)
    with pytest.raises(ValueError):
        c.check_authorization(auth, manifest)


def test_run_enforces_order_ledger_and_single_submission(tmp_path, manifest):
    auth, ledger = authorize(tmp_path, manifest)
    factory, calls, *_ = mock_runtime()
    with pytest.raises(ValueError, match="Out of order"):
        c.execute(plan_path(manifest, 2), auth, manifest, tmp_path / "out-2",
                  runtime_factory=factory, evidence_kind="local_mock")
    assert not any(call[0] == "submit" for call in calls)
    receipt = c.execute(plan_path(manifest, 1), auth, manifest, tmp_path / "out-1",
                        runtime_factory=factory, evidence_kind="local_mock")
    assert receipt["status"] == "CAPTURED" and receipt["threshold_export"] == "PASS"
    assert sum(call[0] == "submit" for call in calls) == 1
    with pytest.raises(ValueError, match="already in the ledger"):
        c.execute(plan_path(manifest, 1), auth, manifest, tmp_path / "out-1b",
                  runtime_factory=factory, evidence_kind="local_mock")
    _, entries = c.ledger_entries(ledger)
    assert len(entries) == 1
    assert c.next_entry(json.loads(manifest.read_text()), entries)["position"] == 2


def test_live_block_prevents_ledger_claim(tmp_path, manifest):
    auth, ledger = authorize(tmp_path, manifest)
    factory, calls, *_ = mock_runtime(status="calibration")
    with pytest.raises(ValueError, match="calibration"):
        c.execute(plan_path(manifest, 1), auth, manifest, tmp_path / "out",
                  runtime_factory=factory, evidence_kind="local_mock")
    assert c.ledger_entries(ledger)[1] == []
    assert not any(call[0] == "submit" for call in calls)


def test_ambiguous_submit_is_recorded_and_counted(tmp_path, manifest):
    auth, ledger = authorize(tmp_path, manifest)
    factory, *_ = mock_runtime(fail_submit=True)
    with pytest.raises(ConnectionError):
        c.execute(plan_path(manifest, 1), auth, manifest, tmp_path / "out",
                  runtime_factory=factory, evidence_kind="local_mock")
    stage = json.loads((tmp_path / "out/interruption.json").read_text())["stage"]
    assert stage == "submission_may_have_occurred"
    assert len(c.ledger_entries(ledger)[1]) == 1


def test_pilot_ledger_cannot_be_reused(tmp_path, manifest):
    from photonic_balanced_partitioning.hardware import lucy_threshold as t
    pilot = t.ledger_init(tmp_path / "pilot-ledger")
    with pytest.raises(ValueError, match="pilot ledger"):
        c.ledger_entries(pilot)


def test_preflight_offline(tmp_path, manifest):
    factory, calls, *_ = mock_runtime()
    summary = c.preflight_all(manifest, tmp_path / "pre", runtime_factory=factory)
    assert summary["verdict"] == "PASS" and summary["submit_called"] is False
    assert not any(call[0] == "submit" for call in calls)


def test_fetch_never_submits(tmp_path, manifest):
    _factory, calls, Result, Helper = mock_runtime()
    conn = type("Conn", (), {"get_result": lambda self, job_id: Result()})
    receipt = c.fetch("FAKE-JOB", plan_path(manifest, 1), tmp_path / "fetch",
                      connection_factory=conn, helper=Helper, evidence_kind="local_mock")
    assert receipt["status"] == "CAPTURED"
    assert not any(call[0] == "submit" for call in calls)


def test_synthetic_end_to_end_analysis_table_and_figure(tmp_path, manifest):
    syn = c.synthesize(manifest, tmp_path / "syn", seed=5, x=0.9)
    captures = sorted(p for p in syn.iterdir() if p.is_dir())
    report = c.analyze(manifest, captures, tmp_path / "ana", bootstrap=2)
    assert report["label"].startswith("SYNTHETIC")
    assert report["missing_manifest_jobs"] == []
    tex = (tmp_path / "ana/table_p40_qpu.tex").read_text()
    assert "Synthetic data, not QPU" in tex and "tab:p40qpu" in tex
    assert len(c.table_rows(report)) == 5
    assert (tmp_path / "ana/fig_p40_qpu.pdf").stat().st_size > 1000
    x = report["analysis"]["stage1_calibration"]["params"]["x"]
    assert 0.6 < x <= 1.0
    with pytest.raises(ValueError, match="twice"):
        c.load_captures(manifest, captures + captures[:1])
    assert report["analysis_setting"]["analysis_role"].startswith("primary")
    sens = c.analyze(manifest, captures, tmp_path / "sens", bootstrap=2, figure=False,
                     epsilon=0.01)
    assert sens["analysis_setting"]["noise_photon_per_input"] == 0.01
    assert sens["analysis"]["stage1_calibration"]["params"]["noise_photon_per_input"] == \
        [0.01, 0.01]
    with pytest.raises(ValueError, match="declared g2"):   # synthetic captures declare none
        c.analyze(manifest, captures, tmp_path / "sens2", bootstrap=2, figure=False,
                  g2_sensitivity=True)


def test_analysis_rejects_foreign_or_relabelled_counts(tmp_path, manifest):
    syn = c.synthesize(manifest, tmp_path / "syn", seed=6)
    first = min(p for p in syn.iterdir() if p.is_dir())
    counts = json.loads((first / "threshold-counts.json").read_text())
    counts["rows"][0]["state"] = [2, 0, 0, 0]
    counts["states_with_value_above_one"] = 1
    (first / "threshold-counts.json").write_text(json.dumps(counts))
    with pytest.raises(ValueError, match="Non-threshold"):
        c.load_captures(manifest, [first])
    (first / "request.json").write_text(json.dumps({"plan_sha256": "f" * 64}))
    with pytest.raises(ValueError, match="does not belong"):
        c.load_captures(manifest, [first])


def test_predictions_cover_sealed_cells(tmp_path):
    out = c.predictions(tmp_path / "pred")
    assert out["max_sealed_error"] < 1e-12
    assert len(out["sealed_cells_mapped_to_clicks"]) == 45
    rows = out["planning_scenarios"]["declared_2.82pct_mode1_plus13pct"]
    q = {(r["circuit_id"], r["x"]): r["success_fraction_given_two_clicks"] for r in rows}
    assert q[("p40_r1_3", 0.9)] > 2 * q[("p40_r1_3", 0.0)]
    assert np.isfinite(rows[0]["coincidence_ratio_to_r0"])
    assert Path(tmp_path / "pred/predictions.json").is_file()


def test_authorization_example_lists_every_required_field_and_is_inert(tmp_path, manifest):
    root = Path(c.__file__).resolve().parents[3]
    example = json.loads((root / "qpu/configs/lucy_p40_authorization.example.json").read_text())
    assert example["authorized"] is False
    assert set(c.AUTH_TEXT) | set(c.CONFIRMATIONS) <= set(example)
    path = tmp_path / "example.json"
    path.write_text(json.dumps(example))
    with pytest.raises(ValueError):
        c.check_authorization(path, manifest)


def _set_counts(folder, patterns, eta=None):
    path = folder / "threshold-counts.json"
    record = json.loads(path.read_text())
    record["rows"] = [{"state": [int(ch) for ch in k], "count": v} for k, v in patterns.items()]
    record["total"] = sum(patterns.values())
    path.write_text(json.dumps(record))
    if eta is not None:
        (folder / "live-specs.json").write_text(json.dumps(
            {"performances": {"Transmittance (%)": eta, "HOM (%)": 90.0, "g2 (%)": 2.0}}))


def test_checkpoint_go_on_pilot_like_captures(tmp_path, manifest):
    syn = c.synthesize(manifest, tmp_path / "syn", seed=7)
    slots = sorted(p for p in syn.iterdir() if p.is_dir())
    ident = next(p for p in slots if p.name.endswith("identity"))
    hom = next(p for p in slots if p.name.endswith("-hom"))
    _set_counts(ident, {"1000": 463, "0100": 523, "1100": 14}, eta=2.82)
    _set_counts(hom, {"1000": 466, "0100": 531, "0010": 2, "1100": 1}, eta=2.25)
    report = c.checkpoint(manifest, [ident, hom])
    assert report["verdict"] == "GO", report
    assert report["inspects_p40_success_fraction"] is False


def test_checkpoint_stops_on_low_transmittance_crosstalk_and_routing(tmp_path, manifest):
    syn = c.synthesize(manifest, tmp_path / "syn", seed=8)
    slots = sorted(p for p in syn.iterdir() if p.is_dir())
    ident = next(p for p in slots if p.name.endswith("identity"))
    _set_counts(ident, {"1000": 460, "0100": 500, "0010": 30, "1100": 10}, eta=1.25)
    reasons = c.checkpoint(manifest, [ident])["jobs"][0]["reasons"]
    assert c.checkpoint(manifest, [ident])["verdict"] == "STOP"
    assert any("transmittance" in r for r in reasons)
    assert any("modes 2/3" in r for r in reasons)
    p40 = next(p for p in slots if "p40_r1_3" in p.name)
    _set_counts(p40, {"1000": 500, "0100": 480, "0010": 10, "1100": 10})
    assert "P40 routing" in c.checkpoint(manifest, [p40])["jobs"][0]["reasons"][0]


def test_checkpoint_flags_missing_hom_dip(tmp_path, manifest):
    syn = c.synthesize(manifest, tmp_path / "syn", seed=9)
    slots = sorted(p for p in syn.iterdir() if p.is_dir())
    ident = next(p for p in slots if p.name.endswith("identity"))
    hom = next(p for p in slots if p.name.endswith("-hom"))
    _set_counts(ident, {"1000": 490, "0100": 490, "1100": 20})
    _set_counts(hom, {"1000": 495, "0100": 495, "1100": 10})
    job = c.checkpoint(manifest, [ident, hom])["jobs"][1]
    assert job["verdict"] == "CHECK" and "HOM dip" in job["reasons"][0]


def test_staged_authorization_covers_a_prefix_only(tmp_path, manifest):
    entries = json.loads(manifest.read_text())["entries"]
    first_two = entries[0]["max_shots"] + entries[1]["max_shots"]
    auth, _ = authorize(tmp_path, manifest, max_total_shots=first_two)
    _, man = c.check_authorization(auth, manifest)
    prefix = c.authorized_prefix(json.loads(auth.read_text()), man)
    assert prefix["through_position"] == 2 and not prefix["complete"]
    assert not prefix["ends_on_block_boundary"]
    factory, calls, *_ = mock_runtime()
    for pos in (1, 2):
        c.execute(plan_path(manifest, pos), auth, manifest, tmp_path / f"out-{pos}",
                  runtime_factory=factory, evidence_kind="local_mock")
    with pytest.raises(ValueError, match="beyond the authorized prefix"):
        c.execute(plan_path(manifest, 3), auth, manifest, tmp_path / "out-3",
                  runtime_factory=factory, evidence_kind="local_mock")
    assert sum(call[0] == "submit" for call in calls) == 2


def test_metadata_prefers_tgcc_sync_stamp_over_stale_git(tmp_path, monkeypatch):
    stamp = tmp_path / ".tgcc-sync-stamp"
    monkeypatch.setattr(c, "STAMP", stamp)
    monkeypatch.setattr(c.t, "metadata", lambda: {"git_commit": "f" * 40,
                                                  "git_commit_source": "git"})
    assert c.metadata()["git_commit"] == "f" * 40          # no stamp: unchanged
    stamp.write_text("a" * 40 + "|2026-12-02 09:00|poste1\n")
    meta = c.metadata()
    assert meta["git_commit"] == "a" * 40
    assert meta["git_commit_of_local_repository_ignored"] == "f" * 40
    assert meta["git_commit_source"].startswith(".tgcc-sync-stamp")
    stamp.write_text("a" * 40 + "|2026-12-02 09:00|poste1|+2 non commité(s)\n")
    assert "uncommitted" in c.metadata()["git_commit_source"]
    stamp.write_text("not-a-commit|x\n")
    assert c.metadata()["git_commit"] is None
