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
    glob = res["global_success_fraction_test"]
    assert glob["excluded_small_expected_counts"] == ["p40_r0"] and glob["dof"] == 1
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


def _brute_force_click_law(u, x, tau, d, dark, noise):
    """Independent reference: enumerate every photon's fate, then OR the clicks.

    Signal pair: input survival per photon, then the partially distinguishable
    two-photon law (or a single photon if one is lost). Each noise photon is
    distinguishable, so it propagates alone. Detection per photon, stray clicks
    per mode, all by explicit enumeration.
    """
    import itertools
    pairs, bunched = m.two_photon_fock(u, x)
    # photon-number outcomes before detection: dict {occupation tuple: prob}
    occ = {}
    def add(o, w):
        occ[o] = occ.get(o, 0.0) + w
    t0, t1 = tau
    for (i, j), q in pairs.items():
        o = [0] * 4
        o[i] += 1
        o[j] += 1
        add(tuple(o), t0 * t1 * q)
    for i, q in bunched.items():
        o = [0] * 4
        o[i] = 2
        add(tuple(o), t0 * t1 * q)
    for col, w in ((0, t0 * (1 - t1)), (1, t1 * (1 - t0))):
        for i in range(4):
            o = [0] * 4
            o[i] = 1
            add(tuple(o), w * abs(u[i, col]) ** 2)
    add((0, 0, 0, 0), (1 - t0) * (1 - t1))
    for k, eps in enumerate(noise):
        new = {}
        for o, w in occ.items():
            new[o] = new.get(o, 0.0) + w * (1 - eps * tau[k])
            for j in range(4):
                o2 = list(o)
                o2[j] += 1
                o2 = tuple(o2)
                new[o2] = new.get(o2, 0.0) + w * eps * tau[k] * abs(u[j, k]) ** 2
        occ = new
    law = np.zeros(16)
    for o, w in occ.items():
        for clicks in itertools.product((0, 1), repeat=4):
            pr = 1.0
            for mode, c in enumerate(clicks):
                miss = (1 - d[mode]) ** o[mode] * (1 - dark)
                pr *= (1 - miss) if c else miss
            law[int("".join(map(str, clicks)), 2)] += w * pr
    return law


@pytest.mark.parametrize("seed", range(6))
def test_click_law_matches_brute_force_with_noise_photons_and_dark(seed):
    rng = np.random.default_rng(seed)
    z = rng.normal(size=(4, 4)) + 1j * rng.normal(size=(4, 4))
    u, _ = np.linalg.qr(z)
    x = rng.uniform()
    tau = tuple(rng.uniform(0.3, 1.0, size=2))
    d = rng.uniform(0.01, 0.9, size=4)
    dark = rng.uniform(0, 0.05)
    noise = tuple(rng.uniform(0, 0.2, size=2))
    fast = m.click_law(u, x, tau, d, dark, noise)
    ref = _brute_force_click_law(u, x, tau, d, dark, noise)
    assert np.max(np.abs(fast - ref)) < 1e-13
    assert abs(fast.sum() - 1) < 1e-13 and fast.min() >= -1e-15


def test_noise_photon_reduces_hom_dip_like_g2():
    """Small-efficiency HOM: coincidence ratio to identity rises by ~2*eps (= g2)."""
    p = m.scenario(eta=1e-3, x=1.0, asymmetry=(1, 1, 1, 1))
    q = m.scenario(eta=1e-3, x=1.0, asymmetry=(1, 1, 1, 1), noise=(0.01, 0.01))
    ratio = lambda s: (m.observables_from_law(m.conditional(s.law("hom")))["coincidence_fraction"]
                       / m.observables_from_law(m.conditional(s.law("identity")))
                       ["coincidence_fraction"])
    assert ratio(p) < 1e-6
    assert 0.005 < ratio(q) < 0.03


def test_multiplex_law_factorizes_and_reduces_to_one_block():
    p = m.scenario(eta=0.03)
    a, b = p.law("identity"), p.law("hom")
    assert np.allclose(m.multiplex_law([a]), a)
    joint = m.multiplex_law([a, b])
    assert joint.shape == (256,) and abs(joint.sum() - 1) < 1e-12
    cube = joint.reshape(16, 16)
    assert np.allclose(cube.sum(axis=1), a) and np.allclose(cube.sum(axis=0), b)
    # global pattern index = block-A pattern then block-B pattern
    assert joint[int("1100" + "0000", 2)] == a[int("1100", 2)] * b[0]
    cond = m.conditional(joint)
    assert abs(cond.sum() - 1) < 1e-12
