"""P40 threshold model: physics checks against independent oracles, fit recovery.

Offline; all counts here are synthetic.
"""
from fractions import Fraction

import numpy as np
import pytest

from photonic_balanced_partitioning.hardware import p40_threshold as m
from photonic_balanced_partitioning.noise import noisy_distribution


def test_sealed_p40_authenticated_and_gate_order_reproduces_archive():
    circuits = m.sealed_p40_circuits()
    assert set(circuits) == set(m.P40_CIRCUITS)
    for rec in circuits.values():
        assert Fraction(rec["record"]["M_ideal_exact"]) == m.m_ideal(rec["r"])


@pytest.mark.parametrize("x", [0.0, 0.37, 1.0])
def test_click_law_matches_noise_module_with_unequal_output_losses(x):
    d = [0.31, 0.52, 0.77, 0.93]
    gram = np.array([[1, np.sqrt(x)], [np.sqrt(x), 1]])
    for cid in m.P40_CIRCUITS + m.CALIBRATION_CIRCUITS:
        u = m.logical_unitary(cid)
        p = m.click_law(u, x, (1, 1), d)
        fock = noisy_distribution(u, [0, 1], gram, eta=d)
        law = m.fock_to_clicks([{"occupation": k, "probability": v} for k, v in fock.items()])
        assert abs(p.sum() - 1) < 1e-12
        assert max(abs(p[int(k, 2)] - law.get(k, 0.0)) for k in m.PATTERNS) < 1e-12


def test_all_45_sealed_cells_map_exactly_to_clicks():
    circuits = m.sealed_p40_circuits()
    cells = m.sealed_p40_cells()
    assert len(cells) == 45
    for cell in cells:
        cid = next(k for k, v in m.P40_R.items() if v == cell["r"])
        eta, x = float(Fraction(cell["eta"])), float(Fraction(cell["x"]))
        p = m.click_law(circuits[cid]["unitary"], x, (1, 1), [eta] * 4)
        law = m.fock_to_clicks(cell["noisy_partial_law"])
        assert max(abs(p[int(k, 2)] - law.get(k, 0.0)) for k in m.PATTERNS) < 1e-12


def test_input_loss_and_dark_counts_are_probability_laws():
    u = m.logical_unitary("p40_r1_3")
    p = m.click_law(u, 0.8, (0.6, 0.9), [0.02, 0.03, 0.025, 0.02], dark=1e-3)
    assert np.all(p >= 0) and abs(p.sum() - 1) < 1e-12
    # Identity with dark=0 never clicks in modes 2, 3.
    q = m.click_law(m.logical_unitary("identity"), 0.8, (0.6, 0.9), [0.1] * 4)
    assert all(q[int(k, 2)] == 0 for k in m.PATTERNS if k[2] == "1" or k[3] == "1")


@pytest.mark.parametrize("cid", m.P40_CIRCUITS)
def test_small_uniform_efficiency_limit(cid):
    """q -> a/(1-a) and c_r/c_0 -> 1-a with a = (1+x) M / 2 when eta -> 0."""
    x, eta = 0.9, 1e-5
    a = (1 + x) * float(m.m_ideal(m.P40_R[cid])) / 2
    base = m.scenario(eta=eta, x=x, asymmetry=(1, 1, 1, 1))
    o = m.observables_from_law(m.conditional(base.law(cid)))
    o0 = m.observables_from_law(m.conditional(base.law("p40_r0")))
    assert o["success_fraction_given_two_clicks"] == pytest.approx(a / (1 - a), abs=1e-4)
    assert o["coincidence_fraction"] / o0["coincidence_fraction"] == pytest.approx(1 - a, abs=1e-4)


def test_threshold_hides_bunching_at_low_efficiency():
    """Bunched pairs are a tiny fraction of single clicks at eta ~ 3 %."""
    base = m.scenario(eta=0.0282, x=0.9)
    u = m.logical_unitary("p40_r1_3")
    _, bunched = m.two_photon_fock(u, 0.9)
    single = sum(m.conditional(base.law("p40_r1_3"))[m.NONEMPTY.index(k)]
                 for k in m.NONEMPTY if k.count("1") == 1)
    bunched_click = sum(bunched.values()) * 0.0282 ** 2 / (1 - (1 - 0.0282) ** 2)
    assert bunched_click / single < 0.02


def test_fit_recovers_synthetic_parameters():
    rng = np.random.default_rng(7)
    truth = m.scenario(x=0.85, dark=2e-4, tau_ratio=0.9, block_scale={"B2": 0.85})
    alloc = {"identity": 3000, "hom": 6000, "p40_r1_3": 6000, "p40_r1_5": 6000, "p40_r0": 2000}
    data = [{"circuit_id": c, "block": b, "counts": m.simulate_counts(truth, c, b, n, rng)}
            for b in ("B1", "B2") for c, n in alloc.items()]
    params, info = m.fit(data, use=m.stage1_use)
    assert info["converged"]
    assert params.d == pytest.approx(truth.d, rel=0.15)
    assert params.block_scale["B2"] == pytest.approx(0.85, rel=0.1)
    assert abs(params.x - 0.85) < 0.15


def test_analysis_detects_wrong_model_and_accepts_right_one():
    rng = np.random.default_rng(11)
    alloc = {"identity": 3000, "hom": 8000, "p40_r1_3": 8000, "p40_r0": 2000}
    good = m.scenario(x=0.9)
    data = [{"circuit_id": c, "block": "B1", "counts": m.simulate_counts(good, c, "B1", n, rng)}
            for c, n in alloc.items()]
    res = m.analyze_campaign(data, bootstrap=3, seed=1)
    z = res["per_circuit"]["p40_r1_3"]["comparison"]["z_success_fraction"]
    assert abs(z) < 3
    assert res["x_from_p40_only_profile"]["llr_x0"] > 5
    assert "collision_probability" in res["not_measurable_with_threshold_detection"]
    # P40 photons distinguishable while HOM is indistinguishable: must be flagged.
    bad = [dict(it) for it in data]
    for it in bad:
        if it["circuit_id"].startswith("p40"):
            it["counts"] = m.simulate_counts(m.scenario(x=0.0), it["circuit_id"], "B1",
                                             it["counts"].sum(), rng)
    res_bad = m.analyze_campaign(bad, bootstrap=3, seed=1)
    assert res_bad["per_circuit"]["p40_r1_3"]["comparison"]["z_success_fraction"] < -3


def test_ratio_interval_and_homogeneity():
    r = m.ratio_interval(50, 1000, 100, 1000)
    assert r["low"] < 0.5 < r["high"]
    rng = np.random.default_rng(3)
    s = m.scenario()
    data = [{"circuit_id": "p40_r1_3", "block": b, "slot": b,
             "counts": m.simulate_counts(s, "p40_r1_3", "B1", 5000, rng)} for b in ("B1", "B2")]
    h = m.block_homogeneity(data)["p40_r1_3"]
    assert "coincidence_fraction_homogeneity" in h and len(h["jobs"]) == 2


def test_power_summary_scales_and_ranks_circuits():
    alloc = {"identity": 2000, "hom": 4000, "p40_r0": 2000, "p40_r1_5": 8000, "p40_r1_3": 4000}
    base = m.scenario(eta=0.0282, x=0.88)
    small = m.power_summary(base, alloc)
    big = m.power_summary(base, {k: 4 * v for k, v in alloc.items()})
    assert big["sigma_x_calibration_stage"] == pytest.approx(
        small["sigma_x_calibration_stage"] / 2, rel=1e-3)
    r3, r5 = small["circuits"]["p40_r1_3"], small["circuits"]["p40_r1_5"]
    assert r3["separation_from_x0_in_sigma"] > r5["separation_from_x0_in_sigma"] > 1
    low = m.power_summary(m.scenario(eta=0.0125, x=0.88), alloc)
    assert low["circuits"]["p40_r1_3"]["expected_two_click_events"] < 0.5 * r3[
        "expected_two_click_events"]
