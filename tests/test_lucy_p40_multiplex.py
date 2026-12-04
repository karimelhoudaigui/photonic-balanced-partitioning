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


def test_synthetic_end_to_end_analysis(manifest, synthetic, tmp_path):
    _, sources, _ = synthetic
    report = x.analyze(manifest, [s["directory"] for s in sources], tmp_path / "an",
                       bootstrap=3)
    assert report["label"] == "SYNTHETIC OR MIXED: NOT QPU EVIDENCE"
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
