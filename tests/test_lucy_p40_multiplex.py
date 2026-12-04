"""Multiplexed P40 campaign (offline part). No network, no QLMaaS client.

All captures are local_synthetic, never hardware evidence.
"""
import json
import math
import socket
from pathlib import Path

import numpy as np
import pytest

from photonic_balanced_partitioning.hardware import lucy_p40_multiplex as x
from photonic_balanced_partitioning.hardware import lucy_threshold as t
from photonic_balanced_partitioning.hardware import p40_threshold as m


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("multiplex unit test attempted a network connection")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)


@pytest.fixture(scope="module")
def manifest(tmp_path_factory):
    root = tmp_path_factory.mktemp("mux")
    return x.campaign_plan(root / "plan", campaign_id="UNIT-TEST-MUX")


@pytest.fixture(scope="module")
def synthetic(manifest, tmp_path_factory):
    root = tmp_path_factory.mktemp("mux-syn")
    syn = x.synthesize(manifest, root / "syn", seed=11)
    _, data, sources = x.load_captures(manifest, sorted(p for p in syn.iterdir() if p.is_dir()))
    truth = json.loads((syn / "synthetic-truth.json").read_text())["params"]
    return data, sources, truth


def test_routing_matches_pilot_and_reaches_logical_inputs():
    assert x.routing((0, 2)) == t.INPUT_ROUTING["permutation"]
    for rel in ((0, 2), (1, 3), (0, 3)):
        perm = x.routing(rel)
        assert sorted(perm) == [0, 1, 2, 3]
        assert perm[rel[0]] == 0 and perm[rel[1]] == 1


def test_every_job_is_verified_and_sealed(manifest):
    man = x.read_manifest(manifest)
    assert man["totals"]["jobs"] == len(x.LEVELS["multiplex3"])
    assert man["totals"]["shots"] <= x.c.HARD_LIMITS["max_total_shots"]
    for e in man["entries"]:
        plan = x.read_plan(manifest.parent / e["plan"])
        design = plan["design"]
        assert design["circuits"] == e["circuits"]
        assert max(design["verification"].values()) <= x.TOLERANCE
        assert [i for i, n in enumerate(design["physical_input"]) if n] == [0, 2, 5, 7, 8, 10]
        assert plan["parameters"]["final_mode_number"] == 12
        assert plan["max_shots"] <= x.c.HARD_LIMITS["max_shots_each"]
        assert plan["authorization"] is False and plan["network_used"] is False


def test_tampered_plan_is_rejected(manifest, tmp_path):
    entry = x.read_manifest(manifest)["entries"][1]
    plan = json.loads((manifest.parent / entry["plan"]).read_text())
    plan["design"]["blocks"][1]["routing"] = [0, 1, 2, 3]
    bad = tmp_path / "plan.json"
    bad.write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="differs from the verified"):
        x.read_plan(bad)
    plan["design"]["circuits"] = ["hom", "hom"]
    bad.write_text(json.dumps(plan))
    with pytest.raises(ValueError):
        x.read_plan(bad)


def test_batch_laws_match_click_law():
    rng = np.random.default_rng(3)
    v = 6
    xs, t0, t1 = rng.uniform(size=v), rng.uniform(0.4, 1, v), rng.uniform(0.4, 1, v)
    d, dark = rng.uniform(0.005, 0.6, (v, 4)), rng.uniform(0, 0.02, v)
    for cid in x.CIRCUITS:
        batch = x.batch_laws(cid, xs, t0, t1, d, dark)
        ref = np.array([m.click_law(m.logical_unitary(cid), xs[i], (t0[i], t1[i]), d[i], dark[i])
                        for i in range(v)])
        assert np.max(np.abs(batch - ref)) < 1e-14
        noise = (0.013, 0.004)
        batch = x.batch_laws(cid, xs, t0, t1, d, dark, noise)
        ref = np.array([m.click_law(m.logical_unitary(cid), xs[i], (t0[i], t1[i]), d[i], dark[i],
                                    noise) for i in range(v)])
        assert np.max(np.abs(batch - ref)) < 1e-14


def test_stage1_likelihood_matches_explicit_conditional_law():
    params = x.scenario(eta=0.2)
    circuits = ("hom", "p40_r1_3", "p40_r1_5")
    rng = np.random.default_rng(5)
    item = x.to_item("J", circuits, x.simulate(params, circuits, "J", 3000, rng))
    laws = [params.block_law(b, cid, "J") for b, cid in enumerate(circuits)]
    joint = m.multiplex_law(laws).reshape(16, 16, 16).copy()
    joint[0, 0, 0] = 0.0
    full = joint / joint.sum()
    joint[:, x.POP >= 2, :] = 0.0
    joint[:, :, x.POP >= 2] = 0.0
    stage = joint / joint.sum()
    pats, n = item["patterns"], item["counts"]
    keep = x.LE1[pats[:, 1]] & x.LE1[pats[:, 2]]
    ref_full = float(np.dot(n, np.log(full[pats[:, 0], pats[:, 1], pats[:, 2]])))
    ref_stage = float(np.dot(n[keep], np.log(stage[pats[keep, 0], pats[keep, 1], pats[keep, 2]])))
    assert math.isclose(x._log_likelihood(params, item, False), ref_full, rel_tol=1e-12)
    assert math.isclose(x._log_likelihood(params, item, True), ref_stage, rel_tol=1e-12)


def test_fit_is_start_independent_and_matches_reference_likelihood(synthetic):
    data, _, truth = synthetic
    a, info = x.fit(data)
    b, _ = x.fit(data, start=x.scenario(x=0.4))
    assert abs(a.x[0] - b.x[0]) < 1e-4
    reference = -sum(x._log_likelihood(a, it, True) for it in data) + x._saturated(data, True)
    assert math.isclose(info["nll_minus_saturated"], reference, rel_tol=1e-9, abs_tol=1e-6)
    assert abs(a.x[0] - truth["x"][0]) < 0.12
    true_params = x.Params(truth["x"], truth["d"], truth["tau_ratio"], truth["dark"],
                           truth["job_scale"])
    for cid in ("p40_r1_3", "p40_r1_5"):
        q_fit = x.predicted(a, data, cid)["success_fraction_given_two_clicks"]
        q_true = x.predicted(true_params, data, cid)["success_fraction_given_two_clicks"]
        assert abs(q_fit - q_true) < 0.05


def test_fit_with_noise_photon_matches_reference_likelihood(synthetic):
    data, _, _ = synthetic
    noise = (0.01, 0.01)
    a, info = x.fit(data, noise=noise)
    assert a.noise == noise
    reference = -sum(x._log_likelihood(a, it, True) for it in data) + x._saturated(data, True)
    assert math.isclose(info["nll_minus_saturated"], reference, rel_tol=1e-9, abs_tol=1e-6)
    b, _ = x.fit(data)
    assert a.x[0] > b.x[0]      # the noise photon fills the HOM dip: fixing it raises x


def _with_declared_g2(sources, root, g2):
    dirs = []
    for s, value in zip(sources, g2):
        folder = root / Path(s["directory"]).name
        folder.mkdir(parents=True)
        for name in ("request.json", "threshold-counts.json"):
            (folder / name).write_text((Path(s["directory"]) / name).read_text())
        perf = {"Transmittance (%)": 3.1} | ({} if value is None else {"g2 (%)": value})
        (folder / "live-specs.json").write_text(json.dumps({"performances": perf}))
        dirs.append(folder)
    return dirs


def test_noise_setting_rules(synthetic, tmp_path):
    _, sources, _ = synthetic
    g2 = [1.8 + 0.1 * i for i in range(len(sources))]
    dirs = _with_declared_g2(sources, tmp_path / "a", g2)
    src = [{"slot": s["slot"], "directory": str(d)} for s, d in zip(sources, dirs)]
    noise, role = x.c.noise_setting(src)
    assert noise == (0.0, 0.0) and role["analysis_role"].startswith("primary")
    noise, role = x.c.noise_setting(src, g2_sensitivity=True)
    assert math.isclose(noise[0], sum(g2) / len(g2) / 200) and noise[0] == noise[1]
    assert role["declared_g2_percent_by_job"][sources[0]["slot"]] == g2[0]
    assert x.c.noise_setting(src, epsilon=0.004)[0] == (0.004, 0.004)
    for kwargs in ({"g2_sensitivity": True, "epsilon": 0.01}, {"epsilon": 0.5},
                   {"epsilon": -0.01}):
        with pytest.raises(ValueError):
            x.c.noise_setting(src, **kwargs)
    dirs = _with_declared_g2(sources, tmp_path / "b", [None] + g2[1:])
    src = [{"slot": s["slot"], "directory": str(d)} for s, d in zip(sources, dirs)]
    with pytest.raises(ValueError, match="declared g2 for every"):
        x.c.noise_setting(src, g2_sensitivity=True)


def test_g2_sensitivity_analysis_records_its_setting(manifest, synthetic, tmp_path):
    _, sources, _ = synthetic
    dirs = _with_declared_g2(sources, tmp_path / "cap", [2.0] * len(sources))
    report = x.analyze(manifest, dirs, tmp_path / "an", bootstrap=2, g2_sensitivity=True)
    assert report["analysis_setting"]["analysis_role"].startswith("secondary: g2")
    assert report["analysis"]["stage1_calibration"]["params"]["noise_photon_per_input"] == \
        [0.01, 0.01]


def test_synthetic_end_to_end_analysis(manifest, synthetic, tmp_path):
    _, sources, _ = synthetic
    report = x.analyze(manifest, [s["directory"] for s in sources], tmp_path / "an",
                       bootstrap=3)
    assert report["label"] == "SYNTHETIC OR MIXED: NOT QPU EVIDENCE"
    assert report["analysis_setting"]["noise_photon_per_input"] == 0.0
    a = report["analysis"]
    assert set(a["per_circuit"]) == set(m.P40_CIRCUITS)
    assert a["per_circuit"]["p40_r1_5"]["blocks"] == [0, 1, 2]
    assert a["x_uniformity_across_input_pairs"]["hom_blocks"] == [0, 1, 2]
    assert a["x_from_p40_only_profile"]["llr_x0"] > 1.92
    glob = a["global_success_fraction_test"]
    assert "p40_r0" in glob["excluded_small_expected_counts"]
    assert a["per_circuit"]["p40_r1_5"]["comparison"]["included_in_global_test"]
    assert (tmp_path / "an" / "table_p40_multiplex.md").read_text().startswith(
        "Evidence: **SYNTHETIC")


def test_captures_reject_foreign_or_relabelled_counts(manifest, synthetic, tmp_path):
    _, sources, _ = synthetic
    src = Path(sources[0]["directory"])
    folder = tmp_path / "cap"
    folder.mkdir()
    counts = json.loads((src / "threshold-counts.json").read_text())
    (folder / "request.json").write_text((src / "request.json").read_text())
    counts["rows"][0]["state"][0] = 2
    (folder / "threshold-counts.json").write_text(json.dumps(counts))
    with pytest.raises(ValueError, match="Non-threshold"):
        x.load_captures(manifest, [folder])
    (folder / "request.json").write_text(json.dumps({"plan_sha256": "0" * 64}))
    with pytest.raises(ValueError, match="does not belong"):
        x.load_captures(manifest, [folder])


def test_preflight_builds_every_job_without_submitting(manifest, tmp_path):
    import perceval as pcvl
    made = []

    class FakeJob:
        def dump(self, path):
            Path(path).write_text("fake job")

    class FakeHelper:
        @staticmethod
        def make_job(command, experiment, params, max_shots, max_samples):
            made.append((command, params, max_shots))
            return FakeJob()

    summary = x.preflight_all(manifest, tmp_path / "pre",
                              runtime_factory=lambda: (pcvl, FakeHelper, None))
    assert summary["verdict"] == "PASS" and summary["submit_called"] is False
    assert len(made) == len(x.LEVELS["multiplex3"])
    assert all(cmd == "sample_count" and p["final_mode_number"] == 12 for cmd, p, _ in made)


# ---------------------------------------------------------------- execution (fake transport)
PROVIDER = "qpu:bellatrix"
ALL_CONNECTED = (0, 2, 5, 7, 8, 10, 13, 15, 16, 18, 20, 23)


def fake_runtime(*, connected=ALL_CONNECTED, status="running", max_photons=12,
                 fail_submit=False, states=None, transmittance=3.1):
    from types import SimpleNamespace

    import perceval as pcvl
    states = states or {(1,) + (0,) * 11: 400, (0,) * 4 + (0, 1, 0, 0) + (0,) * 4: 380,
                        (0,) * 8 + (1, 1, 0, 0): 20}
    data = {"results": pcvl.BSCount({pcvl.BasicState(list(s)): n for s, n in states.items()})}
    calls = []

    class Job:
        def dump(self, path):
            Path(path).write_bytes(b"SYNTHETIC-REQUEST")

    class Result:
        def __init__(self):
            self.meta_data = {"fixture": "SYNTHETIC"}

        def dump(self, path):
            Path(path).write_bytes(b"SYNTHETIC-NATIVE-RESULT")

    class Helper:
        @staticmethod
        def make_job(command, experiment, **kwargs):
            calls.append(("make_job", command, kwargs["params"], kwargs["max_shots"]))
            return Job()

        @staticmethod
        def retrieve_specs(hw):
            return {"detector": "threshold", "connected_input_modes": list(connected),
                    "processor_name": PROVIDER, "available_commands": ["sample_count"],
                    "constraints": {"min_mode_count": 1, "max_mode_count": 24,
                                    "min_photon_count": 1, "max_photon_count": max_photons,
                                    "support_multi_photon": False}}
        retrieve_perf = staticmethod(lambda hw: {"Transmittance (%)": transmittance})
        retrieve_type = staticmethod(lambda hw: "PHYSICAL")
        retrieve_status = staticmethod(lambda hw: status)
        retrieve_job_in_queue = staticmethod(lambda hw: "0")
        retrieve_results = staticmethod(lambda result: data)

    class QPU:
        def get_specs(self):
            return None

        def submit(self, job):
            calls.append(("submit",))
            if fail_submit:
                raise ConnectionError("synthetic ambiguous failure")
            return SimpleNamespace(join=lambda: Result(),
                                   get_info=lambda: SimpleNamespace(id="FAKE-JOB"))

    return (lambda: (pcvl, Helper, QPU)), calls


@pytest.fixture
def campaign(manifest, tmp_path):
    """Fresh copy per test: run() writes submission claims next to plans."""
    import shutil
    shutil.copytree(manifest.parent, tmp_path / "plan")
    return tmp_path / "plan/manifest.json"


def authorize(tmp_path, manifest, **override):
    ledger = tmp_path / "ledger"
    if not ledger.exists():
        x.ledger_init(ledger, manifest)
    totals = json.loads(manifest.read_text())["totals"]
    auth = {"schema": x.AUTH_SCHEMA, "authorized": True, "target": "Lucy/TGCC",
            "manifest_sha256": x.v1.sha(manifest),
            "max_total_shots": totals["shots"], "max_jobs": totals["jobs"],
            "max_shots_each": totals["max_shots_each"], "expected_detector": "threshold",
            "expected_provider_name": PROVIDER, "campaign_ledger": str(ledger),
            "tgcc_project": "UNIT-TEST-PROJECT", "cost_estimate": "synthetic",
            "operator": "UNIT TEST ONLY", "approval_reference": "fake-transport-only",
            "capability_evidence": "synthetic fixture",
            **{k: True for k in x.CONFIRMATIONS}} | override
    path = tmp_path / "auth.json"
    path.write_text(json.dumps(auth))
    return path, ledger


def plan_at(manifest, position):
    return manifest.parent / json.loads(manifest.read_text())["entries"][position - 1]["plan"]


@pytest.mark.parametrize("override", [
    {"authorized": False}, {"manifest_sha256": "0" * 64}, {"max_total_shots": 100},
    {"tgcc_project": "REPLACE_ME"}, {"multiplexing_reviewed": False},
    {"expected_detector": "pnr"}, {"schema": "pbp.lucy-p40-authorization.v1"}])
def test_authorization_required_fields(tmp_path, campaign, override):
    auth, _ = authorize(tmp_path, campaign, **override)
    with pytest.raises(ValueError):
        x.check_authorization(auth, campaign)


def test_authorization_example_is_inert_and_complete(campaign):
    example = json.loads((x.v1.ROOT / "qpu/configs/lucy_p40_multiplex_authorization.example.json")
                         .read_text())
    assert example["authorized"] is False and example["schema"] == x.AUTH_SCHEMA
    for key in (*x.CONFIRMATIONS, *x.AUTH_TEXT, "max_total_shots", "max_jobs", "max_shots_each"):
        assert key in example
    with pytest.raises(ValueError):
        x.check_authorization(x.v1.ROOT / "qpu/configs/lucy_p40_multiplex_authorization.example.json",
                              campaign)


def test_run_order_staged_prefix_ledger_and_single_submission(tmp_path, campaign):
    first = json.loads(campaign.read_text())["entries"][0]["max_shots"]
    auth, ledger = authorize(tmp_path, campaign, max_total_shots=first, max_jobs=1)
    factory, calls = fake_runtime()
    with pytest.raises(ValueError, match="beyond the authorized prefix"):
        x.execute(plan_at(campaign, 2), auth, campaign, tmp_path / "o2", runtime_factory=factory,
                  evidence_kind="local_mock")
    receipt = x.execute(plan_at(campaign, 1), auth, campaign, tmp_path / "o1",
                        runtime_factory=factory, evidence_kind="local_mock",
                        job_lister=lambda: ["SJob1"])
    assert receipt["status"] == "CAPTURED" and receipt["threshold_export"] == "PASS"
    assert sum(call[0] == "submit" for call in calls) == 1
    made = next(call for call in calls if call[0] == "make_job")
    assert made[1] == "sample_count" and made[2]["final_mode_number"] == 12
    counts = json.loads((tmp_path / "o1/threshold-counts.json").read_text())
    assert counts["schema"] == x.COUNTS_SCHEMA and counts["modes"] == 12 and counts["total"] == 800
    assert counts["circuits"] == ["hom", "hom", "hom"]
    assert (tmp_path / "o1/jobs-before-submit.json").is_file()
    with pytest.raises(ValueError, match="already in the ledger"):
        x.execute(plan_at(campaign, 1), auth, campaign, tmp_path / "o1b",
                  runtime_factory=factory, evidence_kind="local_mock")
    _, entries = x.ledger_entries(ledger)
    assert len(entries) == 1 and entries[0]["circuits"] == ["hom", "hom", "hom"]


@pytest.mark.parametrize("kwargs,match", [
    ({"status": "calibration"}, "platform status"),
    ({"connected": (0, 2, 5, 7)}, "connected_input_modes"),
    ({"max_photons": 4}, "photon constraints"),
    ({"transmittance": 1.5}, "transmittance")])
def test_live_checks_block_before_any_ledger_claim(tmp_path, campaign, kwargs, match):
    auth, ledger = authorize(tmp_path, campaign)
    factory, calls = fake_runtime(**kwargs)
    with pytest.raises(ValueError, match=match):
        x.execute(plan_at(campaign, 1), auth, campaign, tmp_path / "o", runtime_factory=factory,
                  evidence_kind="local_mock")
    assert not any(call[0] == "submit" for call in calls)
    assert x.ledger_entries(ledger)[1] == []
    report = x.live_check(auth, tmp_path / "lc", runtime_factory=factory)
    assert report["verdict"].startswith("BLOCK") and report["submit_called"] is False


def test_ambiguous_submit_is_recorded_and_counted(tmp_path, campaign):
    auth, ledger = authorize(tmp_path, campaign)
    factory, _ = fake_runtime(fail_submit=True)
    with pytest.raises(ConnectionError):
        x.execute(plan_at(campaign, 1), auth, campaign, tmp_path / "o", runtime_factory=factory,
                  evidence_kind="local_mock", job_lister=lambda: ["SJob1", "SJob2"])
    stop = json.loads((tmp_path / "o/interruption.json").read_text())
    assert stop["stage"] == "submission_may_have_occurred" and stop["automatic_retry"] is False
    assert (tmp_path / "o/jobs-after-interruption.json").is_file()
    assert len(x.ledger_entries(ledger)[1]) == 1


def test_missing_transmittance_does_not_block(tmp_path, campaign):
    factory, _ = fake_runtime(transmittance=None)
    auth, _ = authorize(tmp_path, campaign)
    assert x.live_check(auth, tmp_path / "lc", runtime_factory=factory)["verdict"] == "PASS"


def test_failure_after_claim_is_labelled_submit_not_called(tmp_path, campaign):
    auth, ledger = authorize(tmp_path, campaign)
    factory, calls = fake_runtime()

    def lister():
        raise RuntimeError("synthetic job-list failure")
    with pytest.raises(RuntimeError):
        x.execute(plan_at(campaign, 1), auth, campaign, tmp_path / "o", runtime_factory=factory,
                  evidence_kind="local_mock", job_lister=lister)
    stop = json.loads((tmp_path / "o/interruption.json").read_text())
    assert stop["stage"] == "claimed_submit_not_called" and stop["submit_called"] is False
    assert not any(call[0] == "submit" for call in calls)
    assert (plan_at(campaign, 1).parent / "submission-claim.json").is_file()
    assert len(x.ledger_entries(ledger)[1]) == 1  # stays claimed: release is a manual decision


def test_single_block_ledger_cannot_be_reused(tmp_path, campaign):
    other = tmp_path / "other-ledger"
    other.mkdir()
    (other / "ledger.json").write_text(json.dumps({"schema": "pbp.lucy-p40-ledger.v1"}))
    with pytest.raises(ValueError, match="cannot be reused"):
        x.ledger_entries(other)


def test_fetch_never_submits(tmp_path, campaign):
    factory, calls = fake_runtime()
    _, helper, _ = factory()

    class Conn:
        def get_result(self, job_id):
            from types import SimpleNamespace
            return SimpleNamespace(dump=lambda path: Path(path).write_bytes(b"R"), meta_data={})
    receipt = x.fetch("SJob42", plan_at(campaign, 1), tmp_path / "f",
                      connection_factory=Conn, helper=helper, evidence_kind="local_mock")
    assert receipt["threshold_export"] == "PASS"
    assert not any(call[0] == "submit" for call in calls)


def test_checkpoint_go_on_synthetic_and_stop_on_silent_block(manifest, synthetic, tmp_path):
    _, sources, _ = synthetic
    dirs = [s["directory"] for s in sources]
    report = x.checkpoint(manifest, dirs)
    assert report["verdict"] == "GO", report["jobs"][0]
    assert report["inspects_p40_success_fraction"] is False
    assert report["jobs"][0]["blocks"][0]["hom_dip_p_value"] < 0.05
    src = Path(dirs[1])
    folder = tmp_path / "cap"
    folder.mkdir()
    (folder / "request.json").write_text((src / "request.json").read_text())
    counts = json.loads((src / "threshold-counts.json").read_text())
    counts["rows"] = [r for r in counts["rows"] if not any(r["state"][4:8])]
    (folder / "threshold-counts.json").write_text(json.dumps(counts))
    job = x.checkpoint(manifest, [folder])["jobs"][0]
    assert job["verdict"] == "STOP" and any("block 1" in r for r in job["reasons"])


def test_checkpoint_crosstalk_is_relative_to_the_block_events(manifest, synthetic, tmp_path):
    _, sources, _ = synthetic
    src = Path(sources[0]["directory"])          # job 1: HOM | HOM | HOM
    counts = json.loads((src / "threshold-counts.json").read_text())
    block0 = sum(r["count"] for r in counts["rows"] if any(r["state"][0:4]))
    stray = math.ceil(0.02 * block0)             # 2 % of block-0 events, < 1 % of the job
    assert stray / (counts["total"] + stray) < 0.01
    counts["rows"].append({"state": [0, 0, 1, 0] + [0] * 8, "count": stray})
    counts["rows"].sort(key=lambda r: r["state"])
    counts["total"] += stray
    folder = tmp_path / "cap"
    folder.mkdir()
    (folder / "request.json").write_text((src / "request.json").read_text())
    (folder / "threshold-counts.json").write_text(json.dumps(counts))
    job = x.checkpoint(manifest, [folder])["jobs"][0]
    assert job["verdict"] == "STOP" and any("block 0" in r and "modes 2/3" in r
                                            for r in job["reasons"])


def test_frugal_level_is_sealed_with_hom_in_every_job(tmp_path):
    path = x.campaign_plan(tmp_path / "frugal", level="multiplex3_frugal9", campaign_id="UNIT")
    man = x.read_manifest(path)
    assert man["totals"]["shots"] == 45000 and man["totals"]["jobs"] == 9
    assert all("hom" in e["circuits"] for e in man["entries"])
    assert man["entries"][0]["circuits"] == ["hom", "hom", "hom"]
    for cid in ("p40_r0", "p40_r1_10", "p40_r1_20", "p40_r1_3", "p40_r1_5"):
        assert man["totals"]["block_slot_shots_by_circuit"][cid] >= 5000
