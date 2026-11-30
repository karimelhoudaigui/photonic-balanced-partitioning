"""Lucy v2 (threshold, connected inputs, pilot ledger) with a fake transport only.

No test constructs a QLMaaS client or contacts a network. All captures here are
local_mock; their counts are synthetic and never hardware evidence.
"""
import json
from pathlib import Path
import socket
from types import SimpleNamespace

import pytest

from photonic_balanced_partitioning.hardware import lucy_threshold as t
from photonic_balanced_partitioning.hardware import offline

PROVIDER = "UNIT-TEST-PROVIDER"


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("Lucy unit test attempted a network connection")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)


def setup(tmp_path, circuit="identity", ledger=None, **plan_kwargs):
    path = t.create_plan(tmp_path / f"plan-{circuit}", circuit_id=circuit, **plan_kwargs)
    ledger = ledger or t.ledger_init(tmp_path / "ledger")
    plan = t.read_plan(path)
    auth = {"schema": t.AUTH_SCHEMA, "authorized": True, "target": t.TARGET,
            "plan_sha256": offline.digest(path.read_bytes()), "max_jobs": 1,
            "max_shots": plan["max_shots"], "max_samples": plan["max_samples"],
            "expected_detector": "threshold", "expected_provider_name": PROVIDER,
            "calibration_reviewed": True, "detector_reviewed": True,
            "routing_reviewed": True, "filtering_and_recycling_reviewed": True,
            "final_mode_filter_acknowledged": True, "pilot_ledger": str(ledger),
            "operator": "UNIT TEST ONLY", "approval_reference": "fake-transport-only",
            "capability_evidence": "synthetic fixture"}
    auth_path = tmp_path / f"auth-{circuit}.json"
    auth_path.write_text(json.dumps(auth))
    return path, auth_path, ledger


def mock_runtime(*, states=None, detector="threshold", connected=(0, 2, 5),
                 fail_submit=False, status="available"):
    pcvl = offline.local_perceval()
    states = states or {(1, 1, 0, 0): 19, (1, 0, 0, 0): 500, (0, 1, 0, 0): 481}
    data = {"results": pcvl.BSCount({pcvl.BasicState(list(s)): c for s, c in states.items()})}
    calls = []

    class Job:
        def dump(self, path):
            Path(path).write_bytes(b"SYNTHETIC-REQUEST")

    class Result:
        meta_data = {"fixture": "SYNTHETIC"}
        def dump(self, path):
            Path(path).write_bytes(b"SYNTHETIC-NATIVE-RESULT")

    class Helper:
        @staticmethod
        def make_job(command, experiment, **kwargs):
            payload = pcvl.PayloadGenerator.generate_payload(command, experiment, **kwargs)
            calls.append(("payload", payload, experiment))
            return Job()
        @staticmethod
        def retrieve_specs(hw):
            return {"detector": detector, "connected_input_modes": list(connected),
                    "processor_name": PROVIDER,
                    "constraints": {"min_mode_count": 1, "max_mode_count": 24,
                                    "min_photon_count": 1, "max_photon_count": 12,
                                    "support_multi_photon": False}}
        retrieve_perf = staticmethod(lambda hw: {})
        retrieve_type = staticmethod(lambda hw: "PHYSICAL")
        retrieve_status = staticmethod(lambda hw: status)
        retrieve_job_in_queue = staticmethod(lambda hw: "0")
        PAYLOAD_KEY = "perceval_payload"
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

    return (lambda: (pcvl, Helper, QPU)), calls, Result, Helper


def test_plans_are_local_and_route_inputs_exactly(tmp_path, monkeypatch):
    monkeypatch.setattr(t.v1, "load_runtime", lambda: pytest.fail("remote import"))
    for circuit in t.CIRCUITS:
        plan = t.read_plan(t.create_plan(tmp_path / circuit, circuit_id=circuit))
        design = plan["design"]
        assert design["physical_input"] == [1, 0, 1, 0]
        assert design["physical_gates"][0] == t.INPUT_ROUTING
        assert max(design["verification"].values()) < 1e-10
        assert plan["parameters"]["use_photon_recycling"] is False
    hom = t.read_plan(tmp_path / "hom/plan.json")["design"]["ideal_threshold_lossless"]
    assert hom["bosonic"]["1100"] < 1e-12 and hom["distinguishable"]["1100"] == pytest.approx(.5)


@pytest.mark.parametrize("kwargs", [dict(max_shots=1001), dict(max_samples=1001),
                                    dict(max_shots=0), dict(wall_seconds=3601)])
def test_pilot_caps_enforced_at_planning(tmp_path, kwargs):
    with pytest.raises(ValueError):
        t.create_plan(tmp_path / "bad", **kwargs)
    assert not (tmp_path / "bad").exists()


def test_tampered_plan_rejected(tmp_path):
    path, auth, _ = setup(tmp_path)
    plan = json.loads(path.read_text())
    plan["design"]["physical_input"] = [1, 1, 0, 0]
    path.write_text(json.dumps(plan))
    with pytest.raises(ValueError):
        t.execute(path, auth, tmp_path / "c", runtime_factory=lambda: pytest.fail("import"))


@pytest.mark.parametrize("change", [{"detector_reviewed": False}, {"expected_detector": "pnr"},
    {"final_mode_filter_acknowledged": False}, {"plan_sha256": "x"}, {"max_shots": 10},
    {"pilot_ledger": "REPLACE"}])
def test_authorization_scope(tmp_path, change):
    path, auth, _ = setup(tmp_path)
    auth.write_text(json.dumps(json.loads(auth.read_text()) | change))
    with pytest.raises(ValueError):
        t.execute(path, auth, tmp_path / "c", runtime_factory=lambda: pytest.fail("import"))
    assert not (tmp_path / "c").exists()


def test_mock_capture_payload_and_threshold_export(tmp_path):
    path, auth, ledger = setup(tmp_path)
    runtime, calls, _, _ = mock_runtime()
    out = tmp_path / "capture"
    receipt = t.execute(path, auth, out, runtime_factory=runtime, evidence_kind="local_mock")
    _, payload, experiment = next(c for c in calls if c[0] == "payload")
    assert payload["payload"]["max_shots"] == payload["payload"]["max_samples"] == 1000
    assert payload["payload"]["parameters"] == t.PARAMETERS
    assert list(experiment.input_state) == [1, 0, 1, 0]
    assert receipt["pnr"] is False and receipt["threshold_export"] == "PASS"
    counts = json.loads((out / "threshold-counts.json").read_text())
    assert counts["total"] == 1000 and counts["physical_attempts"] is None
    assert (out / "vendor-result.res").read_bytes() == b"SYNTHETIC-NATIVE-RESULT"
    assert len(t.ledger_entries(ledger)) == 1
    with pytest.raises(ValueError, match="already in the ledger"):
        t.execute(path, auth, tmp_path / "again", runtime_factory=runtime)


def test_ambiguous_failure_counts_in_ledger_and_blocks_repeat(tmp_path):
    path, auth, ledger = setup(tmp_path)
    runtime, calls, _, _ = mock_runtime(fail_submit=True)
    with pytest.raises(ConnectionError):
        t.execute(path, auth, tmp_path / "f", runtime_factory=runtime, evidence_kind="local_mock")
    info = json.loads((tmp_path / "f/interruption.json").read_text())
    assert info["stage"] == "submission_may_have_occurred" and info["automatic_retry"] is False
    assert t.ledger_entries(ledger)[0]["max_shots"] == 1000
    with pytest.raises(ValueError):
        t.execute(path, auth, tmp_path / "r", runtime_factory=runtime)
    assert sum(c[0] == "submit" for c in calls) == 1


def test_ledger_caps_three_acquisitions_and_3000_shots(tmp_path):
    ledger = t.ledger_init(tmp_path / "ledger")
    for i, circuit in enumerate(t.CIRCUITS):
        sub = tmp_path / str(i)
        sub.mkdir()
        path, auth, _ = setup(sub, circuit, ledger=ledger)
        runtime, *_ = mock_runtime()
        t.execute(path, auth, sub / "c", runtime_factory=runtime, evidence_kind="local_mock")
    extra = tmp_path / "extra"
    extra.mkdir()
    path, auth, _ = setup(extra, "identity", ledger=ledger, max_shots=10, max_samples=10)
    runtime, calls, _, _ = mock_runtime()
    with pytest.raises(ValueError, match="limit"):
        t.execute(path, auth, extra / "c", runtime_factory=runtime)
    assert not any(c[0] == "submit" for c in calls)


@pytest.mark.parametrize("kwargs,match", [(dict(detector="pnr"), "detector"),
                                          (dict(connected=(0, 1)), "connected")])
def test_live_specs_block_submission(tmp_path, kwargs, match):
    path, auth, ledger = setup(tmp_path)
    runtime, calls, _, _ = mock_runtime(**kwargs)
    with pytest.raises(ValueError, match=match):
        t.execute(path, auth, tmp_path / "c", runtime_factory=runtime, evidence_kind="local_mock")
    assert not any(c[0] == "submit" for c in calls)
    assert t.ledger_entries(ledger) == []


def test_fetch_never_submits(tmp_path):
    path, _, _ = setup(tmp_path)
    _, calls, Result, Helper = mock_runtime()
    seen = []
    conn = lambda: SimpleNamespace(get_result=lambda job_id: seen.append(job_id) or Result())
    receipt = t.fetch("FAKE-JOB", path, tmp_path / "f", connection_factory=conn,
                      helper=Helper, evidence_kind="local_mock")
    assert seen == ["FAKE-JOB"] and receipt["status"] == "CAPTURED"
    assert not any(c[0] == "submit" for c in calls)


def test_analysis_hom_visibility_from_coincidence_ratio(tmp_path):
    ledger = t.ledger_init(tmp_path / "ledger")
    data = {"identity": {(1, 1, 0, 0): 40, (1, 0, 0, 0): 480, (0, 1, 0, 0): 480},
            "hom": {(1, 1, 0, 0): 4, (1, 0, 0, 0): 498, (0, 1, 0, 0): 498},
            "pair_mixing": {(1, 1, 0, 0): 10, (1, 0, 0, 1): 10, (0, 1, 1, 0): 10,
                            (0, 0, 1, 1): 10, (1, 0, 0, 0): 480, (0, 0, 0, 1): 480}}
    captures = []
    for circuit, states in data.items():
        sub = tmp_path / circuit
        sub.mkdir()
        path, auth, _ = setup(sub, circuit, ledger=ledger)
        runtime, *_ = mock_runtime(states=states)
        t.execute(path, auth, sub / "c", runtime_factory=runtime, evidence_kind="local_mock")
        captures.append(sub / "c")
    report = t.analyze(captures, tmp_path / "analysis")
    checks = report["checks"]
    assert checks["identity_routing"]["two_click_on_expected_pattern_1100"]["estimate"] == 1
    assert checks["hom_coincidence_ratio_vs_identity"]["ratio"]["estimate"] == pytest.approx(.1)
    assert checks["hom_coincidence_ratio_vs_identity"]["visibility_1_minus_2r"]["estimate"] \
        == pytest.approx(.8)
    assert checks["pair_mixing_two_click_support"]["estimate"] == 1
    assert report["summaries"]["hom"]["evidence_kind"] == "local_mock"
    assert report["pnr"] is False and report["physical_attempts"] is None


def test_unavailable_platform_blocks_submission(tmp_path):
    path, auth, ledger = setup(tmp_path)
    runtime, calls, _, _ = mock_runtime(status="maintenance")
    with pytest.raises(ValueError, match="status"):
        t.execute(path, auth, tmp_path / "c", runtime_factory=runtime, evidence_kind="local_mock")
    assert not any(c[0] == "submit" for c in calls) and t.ledger_entries(ledger) == []


def test_preflight_builds_payload_without_qpu(tmp_path):
    path, _, _ = setup(tmp_path, "hom")
    runtime, calls, _, _ = mock_runtime()
    report = t.preflight(path, tmp_path / "pre", runtime_factory=runtime)
    assert report["input_state"] == [1, 0, 1, 0] and report["submit_called"] is False
    assert report["installed_unitary_error"] < 1e-10
    assert not any(c[0] == "submit" for c in calls)


def test_single_click_marginals():
    assert t.single_photon_marginal("identity") == pytest.approx([.5, .5, 0, 0])
    assert t.single_photon_marginal("hom") == pytest.approx([.5, .5, 0, 0])
    assert t.single_photon_marginal("pair_mixing") == pytest.approx([.25] * 4)
    summary = {"circuit_id": "pair_mixing",
               "patterns": {"1000": 25, "0100": 25, "0010": 25, "0001": 25, "1100": 3}}
    check = t.single_click_check(summary)
    assert check["single_click_events"] == 100 and check["max_abs_deviation"] == pytest.approx(0)


@pytest.mark.parametrize("status,verdict", [("calibration", "BLOCK"), ("running", "PASS")])
def test_live_check_reports_without_submitting(tmp_path, status, verdict):
    _, auth, _ = setup(tmp_path)
    runtime, calls, _, _ = mock_runtime(status=status)
    report = t.live_check(auth, tmp_path / "chk", runtime_factory=runtime)
    assert report["verdict"].startswith(verdict) and report["submit_called"] is False
    assert not any(c[0] == "submit" for c in calls)


def test_job_list_snapshots_identify_blocked_submission(tmp_path):
    path, auth, _ = setup(tmp_path)
    runtime, calls, _, _ = mock_runtime(fail_submit=True)
    listings = iter([["SJob1"], ["SJob1", "SJob2"]])
    with pytest.raises(ConnectionError):
        t.execute(path, auth, tmp_path / "c", runtime_factory=runtime,
                  evidence_kind="local_mock", job_lister=lambda: next(listings))
    after = json.loads((tmp_path / "c/jobs-after-interruption.json").read_text())
    assert after["new_since_before_submit"] == ["SJob2"]
    assert json.loads((tmp_path / "c/jobs-before-submit.json").read_text())["job_ids"] == ["SJob1"]


def test_extract_job_ids_from_jobinfo_objects():
    infos = [SimpleNamespace(id="SJob105058", status=12), SimpleNamespace(id="SJob104356")]
    assert t.extract_job_ids(infos) == ["SJob104356", "SJob105058"]
    assert t.extract_job_ids(object()) == []


def test_hom_reference_pair_mixing_and_calibration_sensitivity(tmp_path):
    ledger = t.ledger_init(tmp_path / "ledger")
    data = {"identity": ({(1, 1, 0, 0): 14, (1, 0, 0, 0): 493, (0, 1, 0, 0): 493}, 2.82),
            "hom": ({(1, 1, 0, 0): 2, (1, 0, 0, 0): 499, (0, 1, 0, 0): 499}, 2.25),
            "pair_mixing": ({(1, 1, 0, 0): 3, (1, 0, 0, 1): 3, (0, 1, 1, 0): 3, (0, 0, 1, 1): 2,
                             (1, 0, 0, 0): 494, (0, 0, 0, 1): 495}, 2.25)}
    captures = []
    for circuit, (states, eta) in data.items():
        sub = tmp_path / circuit
        sub.mkdir()
        path, auth, _ = setup(sub, circuit, ledger=ledger)
        runtime, _, _, helper = mock_runtime(states=states)
        helper.retrieve_perf = staticmethod(lambda hw, eta=eta: {"Transmittance (%)": eta})
        t.execute(path, auth, sub / "c", runtime_factory=runtime, evidence_kind="local_mock")
        captures.append(sub / "c")
    checks = t.analyze(captures, tmp_path / "a")["checks"]
    assert checks["hom_coincidence_ratio_vs_pair_mixing"]["ratio"]["estimate"] == pytest.approx(2 / 11)
    assert checks["hom_coincidence_ratio_vs_identity"]["reference"] == "identity"
    sens = checks["calibration_sensitivity"]
    assert sens["declared_transmittance_at_submission"]["identity"] == pytest.approx(.0282)
    corr = sens["corrected_ratios"]["identity"]
    assert corr["corrected_ratio"] == pytest.approx(corr["raw_ratio"] * corr["declared_eta_correction_factor"])
    assert sens["corrected_ratios"]["pair_mixing"]["declared_eta_correction_factor"] == pytest.approx(1)


def test_hom_conditional_exact_test():
    mk = lambda cid, c: {"circuit_id": cid, "coincidence_fraction": {"successes": c, "trials": 1000}}
    hom, ident, mix = mk("hom", 1), mk("identity", 14), mk("pair_mixing", 15)
    both = t.hom_conditional_test(hom, [ident, mix])
    # C_hom | 30 ~ Bin(30, 0.2) under r=1/2: P(X<=1) = 0.8^30 + 30*0.2*0.8^29
    assert both["p_value_vs_distinguishable_r_half"] == pytest.approx(.8**30 + 6 * .8**29)
    assert both["ratio_95_clopper_pearson"]["estimate"] == pytest.approx((1 / 29) * 2)
    assert 0 < both["visibility_1_minus_2r"]["low"] < both["visibility_1_minus_2r"]["estimate"]
    eta = {"hom": .0225, "identity": .0282, "pair_mixing": .0245}
    corr = t.hom_conditional_test(hom, [ident, mix], eta)
    assert corr["p_value_vs_distinguishable_r_half"] > both["p_value_vs_distinguishable_r_half"]


def test_provenance_hashes_threshold_module():
    meta = t.metadata()
    assert meta["threshold_module_sha256"] == offline.digest(Path(t.__file__).read_bytes())
    assert meta["credential_values_recorded"] is False
