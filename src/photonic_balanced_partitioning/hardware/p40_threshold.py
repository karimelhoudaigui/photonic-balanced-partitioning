"""P40 predictions as threshold click patterns, calibration fit and analysis.

Offline only: numpy/scipy, no Perceval, no network. Used by ``lucy_p40`` and by
the budget/demo scripts.

Physical model (assumptions, all reported with every result)
------------------------------------------------------------
* Two single photons enter logical inputs 0 and 1 (physical 0 and 2, routed by
  PERM(0,2,1,3); the routed physical unitary equals U_log P exactly).
* Pure internal states with pair overlap x = |S12|^2 (the P40 ``x``).
* Independent input survival tau = (tau_0, tau_1) before U, independent output
  efficiency d_i (path + detector) after U, threshold detectors, independent
  dark/stray click probability ``dark`` per mode and per shot.
* Convention tau_0 = 1: only products tau*d are identifiable (exactly for the
  single-click sector, up to O(d) for the others).
* A shot is a provider nonempty event (>=1 click). Vacuum is never recorded.
* Multiphoton emission: optional fully distinguishable noise photon per input
  (``noise``), fixed, 0 in the pre-registered analysis; used for the g2
  sensitivity run (docs/LUCY_P40_SYSTEMATICS.md).
* Not modelled: detector dead time, drift inside a job, photon recycling
  (requested off, not confirmed), provider filtering of events with photons on
  unused modes (bounds in docs/LUCY_P40_SYSTEMATICS.md).

With uniform output efficiency eta, tau = (1, 1) and dark = 0, the model is the
sealed P40 uniform-loss law mapped to clicks: this identity is tested against
all 45 archived P40 cells.
"""
from __future__ import annotations

import functools
import hashlib
import itertools
import json
import math
from fractions import Fraction
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
P40_ARCHIVE = ROOT / "results/validated/P40_sharpness_pilot_2026-11-24"
P40_HASHES = {
    "research/P40_SHARPNESS_PILOT_CONTRACT.md":
        "30dbbdae5aa2d0c89eb936f7700e5808cde49f215c5118011f10f8fd2e70c4a2",
    "results/validated/P40_sharpness_pilot_2026-11-24/raw.jsonl":
        "b3189ac6143c31654d97d06209a94494281b25c43b37c5cd33782014bd277658",
    "results/validated/P40_sharpness_pilot_2026-11-24/circuits.json":
        "f945154043ff220ca18d105a9528a9a404664a992da107707ab9c0927036e598",
}
P40_R = {"p40_r0": "0", "p40_r1_20": "1/20", "p40_r1_10": "1/10",
         "p40_r1_5": "1/5", "p40_r1_3": "1/3"}
P40_CIRCUITS = tuple(P40_R)
CALIBRATION_CIRCUITS = ("identity", "hom")
REFERENCE_CIRCUIT = "p40_r0"
SUCCESS = ("1100", "0011")
PAIRS = tuple("".join("1" if k in (i, j) else "0" for k in range(4))
              for i, j in itertools.combinations(range(4), 2))
PATTERNS = tuple("".join(b) for b in itertools.product("01", repeat=4))
NONEMPTY = PATTERNS[1:]
MODEL_ASSUMPTIONS = (
    "pure internal states, pair overlap x = |S12|^2",
    "independent input survival (tau_0 = 1 convention) and output efficiencies d_i",
    "threshold detectors; independent dark/stray clicks per mode",
    "shots are provider nonempty events; vacuum unrecorded",
    ("multiphoton noise photon fixed (0 unless stated); dead time, intra-job drift, "
    "photon recycling and provider filtering not modelled"),
)
UNMEASURABLE = {
    "collision_probability": "a bunched pair (2 photons in one mode) gives one click, "
                             "indistinguishable from a pair with one photon lost; at "
                             "eta ~ 2-3 % lost-photon singles outnumber bunched pairs ~70:1",
    "tv_to_same_unitary_distinguishable": "requires the complete law including vacuum, "
                                          "one-photon and bunched sectors",
    "path_success_probability_per_attempt": "needs the number of emission attempts "
                                            "(physical_attempts = null); only the "
                                            "conditional two-click fraction is measured",
    "loss_sectors": "vacuum is not recorded; one-photon and bunched events merge into "
                    "single clicks",
}


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def authenticate_p40():
    for relative, expected in P40_HASHES.items():
        if sha256(ROOT / relative) != expected:
            raise ValueError(f"Sealed P40 file hash mismatch: {relative}")


def rx(theta, mode):
    g = np.eye(4, dtype=complex)
    c, s = math.cos(theta / 2), 1j * math.sin(theta / 2)
    g[mode:mode + 2, mode:mode + 2] = [[c, s], [s, c]]
    return g


PERM_0213 = np.eye(4, dtype=complex)[:, [0, 2, 1, 3]]


def p40_logical_gates(r):
    """Contract order: Rx(4 atan r) on (0,1), PERM(0,2,1,3), Rx(pi/2) on (0,1), (2,3)."""
    r = float(Fraction(r))
    return [{"kind": "BS_Rx", "mode": 0, "theta": 4 * math.atan(r)},
            {"kind": "PERM", "permutation": [0, 2, 1, 3]},
            {"kind": "BS_Rx", "mode": 0, "theta": math.pi / 2},
            {"kind": "BS_Rx", "mode": 2, "theta": math.pi / 2}]


def gates_unitary(gates):
    u = np.eye(4, dtype=complex)
    for gate in gates:
        if gate["kind"] == "BS_Rx":
            g = rx(gate["theta"], gate["mode"])
        elif gate["kind"] == "PERM":
            g = np.eye(4, dtype=complex)[:, gate["permutation"]]
        else:
            raise ValueError("Unsupported gate")
        u = g @ u
    return u


def sealed_p40_circuits():
    """Archived P40 circuit records keyed by circuit id (hash-authenticated)."""
    authenticate_p40()
    records = {c["r"]: c for c in json.loads((P40_ARCHIVE / "circuits.json").read_text())}
    out = {}
    for cid, r in P40_R.items():
        rec = records[r]
        u = np.array(rec["unitary_real"]) + 1j * np.array(rec["unitary_imag"])
        if np.max(np.abs(u - gates_unitary(p40_logical_gates(r)))) > 1e-12:
            raise ArithmeticError(f"Contract gate order does not reproduce archived U for r={r}")
        out[cid] = {"r": r, "unitary": u, "record": rec}
    return out


def sealed_p40_cells():
    authenticate_p40()
    return [json.loads(line) for line in (P40_ARCHIVE / "raw.jsonl").read_text().splitlines()]


def calibration_unitary(circuit_id):
    if circuit_id == "identity":
        return np.eye(4, dtype=complex)
    if circuit_id == "hom":
        return rx(math.pi / 2, 0)
    raise ValueError(circuit_id)


@functools.cache
def logical_unitary(circuit_id):
    """Logical unitary of a campaign circuit (cached, returned read-only)."""
    if circuit_id in P40_R:
        u = gates_unitary(p40_logical_gates(P40_R[circuit_id]))
    else:
        u = calibration_unitary(circuit_id)
    u.setflags(write=False)
    return u


def m_ideal(r):
    r = Fraction(r)
    c, s = (1 - r * r) / (1 + r * r), 2 * r / (1 + r * r)
    return 2 * c * c * s * s


# ---------------------------------------------------------------- model
def two_photon_fock(u, x):
    """Two-photon output law for inputs 0, 1 with overlap x: ({(i,j): p}, {i: p_ii})."""
    a, b = u[:, 0], u[:, 1]
    pairs, bunched = {}, {}
    for i, j in itertools.combinations(range(4), 2):
        d1, d2 = a[i] * b[j], a[j] * b[i]
        pairs[(i, j)] = abs(d1) ** 2 + abs(d2) ** 2 + 2 * x * (d1 * np.conj(d2)).real
    for i in range(4):
        bunched[i] = (1 + x) * abs(a[i] * b[i]) ** 2
    return pairs, bunched


def _idx(bits):
    return int("".join(map(str, bits)), 2)


SINGLE_PATTERN = np.array([8, 4, 2, 1])            # index of "1000", "0100", ...
PAIR_INDEX = np.array([[SINGLE_PATTERN[i] | SINGLE_PATTERN[j] for j in range(4)]
                       for i in range(4)])
_UPPER = np.triu_indices(4, 1)
_POP = np.array([(n).bit_count() for n in range(16)])
_SUBSET = np.array([[float(m & n == m) for m in range(16)] for n in range(16)])
_ADDED = np.subtract.outer(_POP, _POP).clip(min=0)
_ZEROS = np.repeat((4 - _POP)[:, None], 16, axis=1)


def _unitary_terms(u):
    """x-independent pieces of the two-photon law (cached per unitary by callers)."""
    a, b = u[:, 0], u[:, 1]
    d1 = np.outer(a, b)                      # a_i b_j
    d2 = d1.T                                # a_j b_i
    direct = np.abs(d1) ** 2 + np.abs(d2) ** 2
    interference = 2 * (d1 * np.conj(d2)).real
    bunched = np.abs(a * b) ** 2
    return direct, interference, bunched, np.abs(u[:, :2]) ** 2


_TERMS_CACHE = {}


def _terms(u):
    key = u.tobytes()
    if key not in _TERMS_CACHE:
        _TERMS_CACHE[key] = _unitary_terms(u)
    return _TERMS_CACHE[key]


def _or_single(p, s):
    """OR-combine pattern law p with an independent click in mode i w.p. s[i]."""
    cube = p.reshape(2, 2, 2, 2)
    out = (1 - s.sum()) * cube
    for i in range(4):
        moved = np.zeros_like(cube)
        idx_on = [slice(None)] * 4
        idx_on[i] = 1
        on = tuple(idx_on)
        moved[on] = cube.sum(axis=i)
        out = out + s[i] * moved
    return out.reshape(16)


def click_law(u, x, tau=(1.0, 1.0), d=(1.0, 1.0, 1.0, 1.0), dark=0.0, noise=(0.0, 0.0)):
    """Unconditioned probability of the 16 click patterns (index = bits mode0..3).

    ``noise[k]`` is the probability that input k carries one additional photon,
    fully distinguishable from both signal photons (multiphoton emission,
    g2 ~ 2 noise[k] at unit brightness). It shares the input survival tau_k and
    the output efficiencies d_i; being distinguishable it propagates
    independently, so its click is OR-combined with the two-photon pattern.
    """
    d = np.asarray(d, float)
    t0, t1 = tau
    direct, interference, bunched, cols = _terms(np.asarray(u, complex))
    both = t0 * t1
    q = both * (direct + x * interference)   # symmetric, pair (i, j) probability
    np.fill_diagonal(q, 0.0)
    p = np.zeros(16)
    iu, ju = _UPPER
    p[PAIR_INDEX[iu, ju]] = q[iu, ju] * d[iu] * d[ju]
    one = (q @ (1 - d)) * d                                  # pair, one photon lost
    one += both * (1 + x) * bunched * (1 - (1 - d) ** 2)     # bunched pair, one click
    one += (t0 * (1 - t1) * cols[:, 0] + t1 * (1 - t0) * cols[:, 1]) * d
    p[SINGLE_PATTERN] = one
    p[0] = 1.0 - p[1:].sum()
    for k, eps in enumerate(noise):
        if eps:
            s = tau[k] * cols[:, k] * d
            p = (1 - eps) * p + eps * _or_single(p, s)
    if dark:   # independent stray click per mode: pattern m -> n for every m subset of n
        p = (_SUBSET * dark ** _ADDED * (1 - dark) ** _ZEROS) @ p
    return p


def multiplex_law(block_laws):
    """Unconditioned law of a multiplexed job made of independent 4-mode blocks.

    Blocks act on disjoint modes with disjoint inputs, so their photons never
    interfere and the joint law is the Kronecker product of the unconditioned
    block laws (each including its vacuum). Index = concatenated block patterns,
    block 0 most significant (mode order of the job). Apply ``conditional`` to
    model provider events, which are nonempty over the whole job.
    """
    law = np.ones(1)
    for block in block_laws:
        law = np.kron(law, np.asarray(block, float))
    return law


def conditional(p):
    """Law of nonempty patterns (vacuum removed and renormalized)."""
    tail = p[1:]
    return tail / tail.sum()


def law_dict(values, keys=NONEMPTY):
    return {k: float(v) for k, v in zip(keys, values)}


def observables_from_law(cond):
    """Measurable threshold observables from a nonempty-pattern law (array or dict)."""
    law = cond if isinstance(cond, dict) else law_dict(cond)
    two = sum(law[k] for k in PAIRS)
    single = sum(v for k, v in law.items() if k.count("1") == 1)
    pairs = {k: law[k] / two if two else None for k in PAIRS}
    return {"coincidence_fraction": two, "single_click_fraction": single,
            "success_fraction_given_two_clicks":
                (law["1100"] + law["0011"]) / two if two else None,
            "pair_pattern_law_given_two_clicks": pairs,
            "single_click_mode_law": {
                str(i): law["".join("1" if j == i else "0" for j in range(4))] / single
                for i in range(4)} if single else None}


def fock_to_clicks(rows):
    law = {}
    for row in rows:
        key = "".join("1" if n else "0" for n in row["occupation"])
        law[key] = law.get(key, 0.0) + float(row["probability"])
    return law


# ---------------------------------------------------------------- parameters
class Params:
    """x, relative input survival, block efficiencies d_i, dark clicks, noise photons.

    ``noise`` (per input, see ``click_law``) is never fitted: it is fixed by
    the caller (0 in the pre-registered analysis, g2/2 in the sensitivity run).
    """

    def __init__(self, x, d, tau_ratio=1.0, dark=1e-7, block_scale=None, noise=(0.0, 0.0)):
        self.x = float(x)
        self.d = np.asarray(d, float)
        self.tau_ratio = float(tau_ratio)
        self.dark = float(dark)
        self.block_scale = dict(block_scale or {})
        self.noise = tuple(float(v) for v in noise)

    @property
    def tau(self):
        return (1.0, self.tau_ratio) if self.tau_ratio <= 1 else (1 / self.tau_ratio, 1.0)

    def efficiencies(self, block=None):
        return np.clip(self.d * self.block_scale.get(block, 1.0), 0.0, 1.0)

    def law(self, circuit_id, block=None, x=None):
        return click_law(logical_unitary(circuit_id), self.x if x is None else x,
                         self.tau, self.efficiencies(block), self.dark, self.noise)

    def as_dict(self):
        return {"x": self.x, "d": self.d.tolist(), "tau": list(self.tau),
                "tau_ratio_input1_over_input0": self.tau_ratio, "dark": self.dark,
                "block_scale": self.block_scale, "noise_photon_per_input": list(self.noise)}


def scenario(eta=0.0282, x=0.9, asymmetry=(1.0, 1.13, 1.0, 1.0), tau_ratio=1.0,
             dark=0.0, block_scale=None, noise=(0.0, 0.0)):
    """Planning scenario: provider-declared end-to-end transmittance on output modes."""
    return Params(x, eta * np.asarray(asymmetry, float), tau_ratio, dark, block_scale, noise)


# ---------------------------------------------------------------- data
def capture_counts(summary_patterns):
    """Dense count vector over NONEMPTY from a {pattern: count} dict."""
    unknown = set(summary_patterns) - set(NONEMPTY)
    if unknown:
        raise ValueError(f"Unexpected click patterns: {sorted(unknown)}")
    return np.array([summary_patterns.get(k, 0) for k in NONEMPTY], float)


SINGLE_IDX = [NONEMPTY.index(k) for k in ("1000", "0100", "0010", "0001")]


def _nll(params, data, use):
    total = 0.0
    for item in data:
        cond = conditional(params.law(item["circuit_id"], item["block"]))
        n = item["counts"]
        if use(item) == "singles":
            cond, n = cond[SINGLE_IDX], n[SINGLE_IDX]
            cond = cond / cond.sum()
        total -= float(np.dot(n, np.log(np.maximum(cond, 1e-300))))
    return total


def _merge_repeats(data, use):
    """Sum counts of repeated jobs with the same circuit, block and likelihood mode.

    The multinomial likelihood of the merged item equals the product of the
    originals up to a constant, so the fit is unchanged and faster.
    """
    merged = {}
    for item in data:
        key = (item["circuit_id"], item["block"], use(item))
        if key in merged:
            merged[key]["counts"] = merged[key]["counts"] + item["counts"]
        else:
            merged[key] = {"circuit_id": item["circuit_id"], "block": item["block"],
                           "counts": np.asarray(item["counts"], float), "_use": key[2]}
    return list(merged.values())


def _saturated_nll(data, use):
    """NLL of the saturated model (observed frequencies): a constant offset."""
    total = 0.0
    for item in data:
        n = item["counts"]
        if use(item) == "singles":
            n = n[SINGLE_IDX]
        tot = n.sum()
        pos = n > 0
        if tot:
            total -= float(np.dot(n[pos], np.log(n[pos] / tot)))
    return total


def _unpack(theta, blocks, fixed_x, noise=(0.0, 0.0)):
    k = 0
    x = fixed_x
    if fixed_x is None:
        x, k = theta[0], 1
    d = np.exp(theta[k:k + 4])
    tau_ratio, dark = math.exp(theta[k + 4]), math.exp(theta[k + 5])
    scale = {b: math.exp(v) for b, v in zip(blocks[1:], theta[k + 6:])}
    return Params(x, d, tau_ratio, dark, scale, noise)


def fit(data, *, use=lambda item: "full", fixed_x=None, start=None, noise=(0.0, 0.0)):
    """Maximum likelihood over captures; returns (Params, info).

    ``data`` items: {"circuit_id", "block", "counts" (dense NONEMPTY)}. ``use``
    maps an item to "full" (all nonempty patterns) or "singles" (single-click
    mode law only, used to calibrate efficiencies without using two-photon
    information). The first block's efficiencies are absolute; later blocks get
    one common scale factor each (calibration drift between windows). ``noise``
    (noise photon probability per input) is held fixed, never fitted.
    """
    from scipy.optimize import minimize
    blocks = sorted({item["block"] for item in data})
    start = start or scenario(x=0.8 if fixed_x is None else fixed_x)
    theta0 = ([] if fixed_x is not None else [start.x]) + list(np.log(start.d)) + [
        math.log(start.tau_ratio), math.log(max(start.dark, 1e-6))] + [0.0] * (len(blocks) - 1)
    bounds = ([] if fixed_x is not None else [(0.0, 1.0)]) + [(math.log(1e-5), 0.0)] * 4 + [
        (math.log(0.05), math.log(20.0)), (math.log(1e-8), math.log(1e-2))] + [
        (math.log(0.2), math.log(5.0))] * (len(blocks) - 1)
    # Subtract the saturated NLL so the objective is O(dof), not O(shots): with
    # the raw NLL (~7e4) L-BFGS-B's relative stopping rule left x up to ~0.3 sigma
    # from the optimum. Then polish once from the first solution.
    data = _merge_repeats(data, use)
    offset = _saturated_nll(data, use)
    use = lambda item: item["_use"]
    def objective(theta):
        return _nll(_unpack(theta, blocks, fixed_x, noise), data, use) - offset
    options = {"ftol": 1e-13, "gtol": 1e-8, "maxiter": 5000}
    res = minimize(objective, np.array(theta0, float), method="L-BFGS-B", bounds=bounds,
                   options=options)
    res = minimize(objective, res.x, method="L-BFGS-B", bounds=bounds, options=options)
    res.fun = float(res.fun) + offset
    params = _unpack(res.x, blocks, fixed_x, noise)
    params.block_scale = {blocks[0]: 1.0, **params.block_scale}
    return params, {"converged": bool(res.success), "nll": float(res.fun),
                    "iterations": int(res.nit), "message": str(res.message),
                    "blocks": blocks, "x_fixed": fixed_x}


def simulate_counts(params, circuit_id, block, shots, rng):
    return rng.multinomial(int(shots), conditional(params.law(circuit_id, block))).astype(float)


# ---------------------------------------------------------------- statistics
def clopper_pearson(k, n, level=0.95):
    from scipy.stats import beta
    if n == 0:
        return (None, None)
    a = (1 - level) / 2
    lo = 0.0 if k == 0 else float(beta.ppf(a, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - a, k + 1, n - k))
    return (lo, hi)


def ratio_interval(c_num, n_num, c_den, n_den, level=0.95):
    """Ratio of Poisson rates (c/n): conditional binomial, Clopper-Pearson."""
    total = c_num + c_den
    if total == 0 or c_den == 0:
        return {"estimate": None, "low": None, "high": None}
    lo, hi = clopper_pearson(c_num, total, level)
    conv = lambda q: (q / (1 - q)) * n_den / n_num if q is not None and q < 1 else None
    return {"estimate": (c_num / n_num) / (c_den / n_den), "low": conv(lo), "high": conv(hi)}


def measured_observables(counts):
    law = law_dict(counts)
    n = float(sum(counts))
    two = sum(law[k] for k in PAIRS)
    succ = law["1100"] + law["0011"]
    lo, hi = clopper_pearson(int(succ), int(two))
    clo, chi = clopper_pearson(int(two), int(n))
    return {"nonempty_events": int(n), "two_click_events": int(two),
            "success_two_click_events": int(succ),
            "more_than_two_clicks": int(sum(v for k, v in law.items() if k.count("1") > 2)),
            "success_fraction_given_two_clicks": {
                "estimate": succ / two if two else None, "low": lo, "high": hi},
            "coincidence_fraction": {"estimate": two / n if n else None, "low": clo, "high": chi},
            "pair_patterns": {k: int(law[k]) for k in PAIRS}}


def pooled(data, circuit_id):
    rows = [item["counts"] for item in data if item["circuit_id"] == circuit_id]
    return np.sum(rows, axis=0) if rows else None


def predicted_observables(params, circuit_id, data):
    """Model observables for a circuit, shot-weighted over the blocks where it ran."""
    items = [it for it in data if it["circuit_id"] == circuit_id]
    weights = np.array([it["counts"].sum() for it in items], float)
    laws = [conditional(params.law(circuit_id, it["block"])) for it in items]
    cond = np.average(laws, axis=0, weights=weights)
    return observables_from_law(cond)


def predict_campaign(params, data):
    out = {}
    circuits = sorted({it["circuit_id"] for it in data})
    for cid in circuits:
        out[cid] = predicted_observables(params, cid, data)
    if REFERENCE_CIRCUIT in out:
        ref = out[REFERENCE_CIRCUIT]["coincidence_fraction"]
        for cid in circuits:
            out[cid]["coincidence_ratio_to_r0"] = out[cid]["coincidence_fraction"] / ref
    return out


# Normal approximation of z only where at least this many successes and failures
# are expected; other circuits (q ~ 0 at r = 0, r = 1/20) are judged by their
# exact binomial test and left out of the global chi2 (fixed before any shot).
MIN_EXPECTED_FOR_Z = 5


def in_global_test(two_click_events, q):
    return (two_click_events * q >= MIN_EXPECTED_FOR_Z
            and two_click_events * (1 - q) >= MIN_EXPECTED_FOR_Z)


def stage1_use(item):
    return "full" if item["circuit_id"] in CALIBRATION_CIRCUITS else "singles"


def analyze_campaign(data, *, bootstrap=200, seed=20261201, global_fit=True,
                     noise=(0.0, 0.0)):
    """Pre-registered analysis.

    Stage 1 (calibration): identity and HOM captures in full, P40 captures by
    their single-click mode law only -> d_i, tau ratio, dark, block scales, x_HOM.
    Stage 2 (prediction): P40 two-click observables predicted with no free
    parameter; uncertainty by parametric bootstrap of stage 1.
    Stage 3 (comparison): binomial z/p for the two-click success fraction, G
    statistic of the 6-pattern law, coincidence ratio to r=0, x fitted on P40
    data alone with stage-1 nuisances fixed, and a global fit. ``noise`` fixes
    the multiphoton noise-photon probability per input (0 = pre-registered).
    """
    from scipy.stats import binom, chi2
    rng = np.random.default_rng(seed)
    cal, info = fit(data, use=stage1_use, noise=noise)
    pred = predict_campaign(cal, data)
    boot = []
    for _ in range(bootstrap):
        fake = [{**it, "counts": simulate_counts(cal, it["circuit_id"], it["block"],
                                                 it["counts"].sum(), rng)} for it in data]
        params_b, _ = fit(fake, use=stage1_use, start=cal, noise=noise)
        boot.append((params_b.x, predict_campaign(params_b, data)))
    p40 = [c for c in P40_CIRCUITS if any(it["circuit_id"] == c for it in data)]
    rows, chi2_total, dof, excluded = {}, 0.0, 0, []
    for cid in sorted({it["circuit_id"] for it in data}, key=_order):
        counts = pooled(data, cid)
        meas = measured_observables(counts)
        p = pred[cid]
        q = p["success_fraction_given_two_clicks"]
        q_boot = [b[1][cid]["success_fraction_given_two_clicks"] for b in boot]
        band = _band(q_boot)
        row = {"measured": meas, "predicted": {
            "success_fraction_given_two_clicks": {"estimate": q, **band},
            "coincidence_fraction": p["coincidence_fraction"],
            "pair_pattern_law_given_two_clicks": p["pair_pattern_law_given_two_clicks"]}}
        if "coincidence_ratio_to_r0" in p:
            rho_boot = [b[1][cid].get("coincidence_ratio_to_r0") for b in boot]
            row["predicted"]["coincidence_ratio_to_r0"] = {
                "estimate": p["coincidence_ratio_to_r0"], **_band(rho_boot)}
            ref = pooled(data, REFERENCE_CIRCUIT)
            row["measured"]["coincidence_ratio_to_r0"] = ratio_interval(
                meas["two_click_events"], meas["nonempty_events"],
                sum(ref[NONEMPTY.index(k)] for k in PAIRS), ref.sum())
        if cid in P40_CIRCUITS and meas["two_click_events"]:
            c2, k = meas["two_click_events"], meas["success_two_click_events"]
            var = q * (1 - q) / c2 + band["sd"] ** 2
            z = (k / c2 - q) / math.sqrt(var) if var > 0 else None
            row["comparison"] = {
                "z_success_fraction": z,
                "binomial_two_sided_p_ignoring_prediction_uncertainty": float(min(1.0, 2 * min(
                    binom.cdf(k, c2, q), binom.sf(k - 1, c2, q)))),
                "g_statistic_pair_law": _g_stat(meas["pair_patterns"],
                                                p["pair_pattern_law_given_two_clicks"]),
                "distinguishable_x0_success_fraction": predicted_observables(
                    Params(0.0, cal.d, cal.tau_ratio, cal.dark, cal.block_scale, noise),
                    cid, data)
                ["success_fraction_given_two_clicks"]}
            included = z is not None and in_global_test(c2, q)
            row["comparison"]["included_in_global_test"] = included
            if included:
                chi2_total += z * z
                dof += 1
            else:
                excluded.append(cid)
        rows[cid] = row
    p40_data = [it for it in data if it["circuit_id"] in P40_CIRCUITS]
    x_p40 = None
    if p40_data:
        fixed = lambda theta_x: _nll(Params(theta_x, cal.d, cal.tau_ratio, cal.dark,
                                            cal.block_scale, noise), p40_data,
                                     lambda it: "full")
        x_p40 = _profile_x(fixed)
    glob, ginfo = fit(data, start=cal, noise=noise) if global_fit else (None, None)
    x_boot = [b[0] for b in boot]
    repetitions = block_homogeneity(data)
    return {
        "schema": "pbp.lucy-p40-analysis.v1",
        "stage1_calibration": {"params": cal.as_dict(), "fit": info,
                               "x_hom_bootstrap": _band(x_boot)},
        "per_circuit": rows,
        "global_success_fraction_test": {
            "chi2": chi2_total, "dof": dof,
            "p_value": float(chi2.sf(chi2_total, dof)) if dof else None,
            "excluded_small_expected_counts": excluded,
            "min_expected_successes_and_failures": MIN_EXPECTED_FOR_Z,
            "note": "sum of per-circuit z^2 over circuits with >= 5 expected successes and "
                    "failures; correlations through shared calibration ignored"},
        "x_from_p40_only_profile": x_p40,
        "global_fit": {"params": glob.as_dict(), "fit": ginfo} if glob else None,
        "repetitions": repetitions,
        "p40_circuits_present": p40,
        "bootstrap": {"replicates": bootstrap, "seed": seed, "kind": "parametric, stage 1"},
        "noise_photon_per_input_fixed": list(noise),
        "model_assumptions": list(MODEL_ASSUMPTIONS),
        "not_measurable_with_threshold_detection": UNMEASURABLE,
    }


def block_homogeneity(data):
    """Per-job observables and 2 x J homogeneity tests across repeated jobs.

    Tests whether repeated jobs of one circuit share the same coincidence
    fraction (C2 vs N - C2) and, for P40, the same success fraction (success vs
    other two-click events). Drift between calibration windows shows up here.
    """
    from scipy.stats import chi2_contingency
    out = {}
    for cid in sorted({it["circuit_id"] for it in data}, key=_order):
        jobs = [it for it in data if it["circuit_id"] == cid]
        rows = []
        for it in jobs:
            meas = measured_observables(it["counts"])
            rows.append({"block": it["block"], "slot": it.get("slot"),
                         "nonempty_events": meas["nonempty_events"],
                         "two_click_events": meas["two_click_events"],
                         "success_two_click_events": meas["success_two_click_events"]})
        entry = {"jobs": rows}
        if len(rows) > 1:
            for label, a, b in (("coincidence_fraction", "two_click_events", "nonempty_events"),
                                ("success_fraction", "success_two_click_events",
                                 "two_click_events")):
                table = np.array([[r[a], r[b] - r[a]] for r in rows], float)
                if table.sum(axis=0).min() > 0 and table.sum(axis=1).min() > 0:
                    stat, p, dof, _ = chi2_contingency(table, correction=False)
                    entry[label + "_homogeneity"] = {"chi2": float(stat), "dof": int(dof),
                                                     "p_value": float(p)}
        out[cid] = entry
    return out


def _order(cid):
    seq = list(CALIBRATION_CIRCUITS) + list(P40_CIRCUITS)
    return seq.index(cid) if cid in seq else len(seq)


def _band(values):
    vals = np.array([v for v in values if v is not None], float)
    if not len(vals):
        return {"low": None, "high": None, "sd": 0.0}
    return {"low": float(np.percentile(vals, 2.5)), "high": float(np.percentile(vals, 97.5)),
            "sd": float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0}


def _g_stat(observed, law):
    from scipy.stats import chi2
    n = sum(observed.values())
    if not n:
        return None
    g = 2 * sum(o * math.log(o / (n * law[k])) for k, o in observed.items() if o > 0)
    return {"G": g, "dof": len(observed) - 1, "p_value": float(chi2.sf(g, len(observed) - 1)),
            "note": "asymptotic; prediction uncertainty ignored; small counts make it rough"}


def _profile_x(nll_of_x):
    """MLE of x on [0,1] with a likelihood-ratio 95 % interval (Delta NLL = 1.92)."""
    from scipy.optimize import minimize_scalar
    grid = np.linspace(0, 1, 101)
    values = np.array([nll_of_x(g) for g in grid])
    best = minimize_scalar(nll_of_x, bounds=(0, 1), method="bounded")
    x_hat, nll_min = float(best.x), float(min(best.fun, values.min()))
    inside = grid[values <= nll_min + 1.920729]
    return {"estimate": x_hat, "low": float(inside.min()), "high": float(inside.max()),
            "method": "profile likelihood on P40 captures, stage-1 nuisances fixed",
            "llr_x0": float(nll_of_x(0.0) - nll_min)}


# ---------------------------------------------------------------- tables
def prediction_table(x_values=(0.0, 0.5, 0.85, 0.9, 1.0), scenarios=None):
    """Threshold predictions for the five P40 circuits (planning, not measurement)."""
    scenarios = scenarios or {
        "lossless_uniform": scenario(eta=1.0, asymmetry=(1, 1, 1, 1)),
        "declared_2.82pct_uniform": scenario(eta=0.0282, asymmetry=(1, 1, 1, 1)),
        "declared_2.82pct_mode1_plus13pct": scenario(eta=0.0282),
        "declared_1.25pct_mode1_plus13pct": scenario(eta=0.0125),
    }
    out = {}
    for name, base in scenarios.items():
        ref = {x: conditional(base.law(REFERENCE_CIRCUIT, x=x)) for x in x_values}
        for cid in P40_CIRCUITS:
            r = P40_R[cid]
            for x in x_values:
                cond = conditional(base.law(cid, x=x))
                obs = observables_from_law(cond)
                obs["coincidence_ratio_to_r0"] = (obs["coincidence_fraction"]
                                                  / observables_from_law(ref[x])
                                                  ["coincidence_fraction"])
                m = float(m_ideal(r))
                out.setdefault(name, []).append({
                    "circuit_id": cid, "r": r, "M_ideal": m, "x": x, **obs,
                    "sealed_P40_collision_eta1": (1 + x) * m / 2,
                    "small_eta_limit_success_fraction": ((1 + x) * m / 2) / (1 - (1 + x) * m / 2),
                    "small_eta_limit_coincidence_ratio": 1 - (1 + x) * m / 2})
    return out


# ---------------------------------------------------------------- power
THETA = ("x", "ln_d0", "ln_d1", "ln_d2", "ln_d3", "ln_tau_ratio")


def _with_theta(base, theta):
    return Params(theta[0], np.exp(theta[1:5]), math.exp(theta[5]), base.dark)


def _theta(base):
    return np.array([base.x, *np.log(base.d), math.log(base.tau_ratio)])


def _law_for(params, cid, mode, x=None):
    cond = conditional(params.law(cid, x=x))
    if mode == "singles":
        cond = cond[SINGLE_IDX] / cond[SINGLE_IDX].sum()
    return cond


def expected_information(base, allocation, use=lambda cid: "full", step=1e-6):
    """Expected Fisher information (multinomial) on THETA for {circuit: shots}.

    ``use(cid)`` selects "full" nonempty-pattern likelihood or the single-click
    mode law ("singles"), as in the stage-1 calibration. Dark clicks fixed.
    """
    theta0 = _theta(base)
    info = np.zeros((len(theta0), len(theta0)))
    for cid, shots in allocation.items():
        mode = use(cid)
        if mode is None or not shots:
            continue
        p0 = _law_for(base, cid, mode)
        jac = []
        for k in range(len(theta0)):
            h = np.zeros_like(theta0)
            h[k] = step
            jac.append((_law_for(_with_theta(base, theta0 + h), cid, mode)
                        - _law_for(_with_theta(base, theta0 - h), cid, mode)) / (2 * step))
        jac = np.array(jac)
        keep = p0 > 1e-15
        info += shots * (jac[:, keep] / p0[keep]) @ jac[:, keep].T
    return info


def observable_gradient(base, cid, key="success_fraction_given_two_clicks", step=1e-6):
    theta0 = _theta(base)
    grad = []
    for k in range(len(theta0)):
        h = np.zeros_like(theta0)
        h[k] = step
        hi = observables_from_law(conditional(_with_theta(base, theta0 + h).law(cid)))[key]
        lo = observables_from_law(conditional(_with_theta(base, theta0 - h).law(cid)))[key]
        grad.append((hi - lo) / (2 * step))
    return np.array(grad)


def power_summary(base, allocation):
    """Asymptotic precision of the pre-registered analysis for one allocation.

    Returns sigma(x) for the calibration stage, for P40 data alone (nuisances
    fixed) and for the global fit; per P40 circuit the expected two-click
    count, sigma of the predicted and measured success fraction, the
    separation x vs x=0 in measurement sigmas, and the minimal deviation
    detectable with 80 % power at 5 % two-sided.
    """
    stage1 = expected_information(base, allocation, use=lambda c: (
        "full" if c in CALIBRATION_CIRCUITS else "singles"))
    p40_only = expected_information(base, allocation, use=lambda c: (
        "full" if c in P40_CIRCUITS else None))
    full = expected_information(base, allocation)
    cov1 = np.linalg.pinv(stage1)
    sig = lambda info: float(1 / math.sqrt(info[0, 0])) if info[0, 0] > 0 else None
    out = {"sigma_x_calibration_stage": float(math.sqrt(cov1[0, 0])),
           "sigma_x_p40_only_nuisances_fixed": sig(p40_only),
           "sigma_x_global": float(math.sqrt(np.linalg.pinv(full)[0, 0])),
           "total_shots": int(sum(allocation.values())), "circuits": {}}
    ref_c = observables_from_law(conditional(base.law(REFERENCE_CIRCUIT)))["coincidence_fraction"]
    for cid, shots in allocation.items():
        o = observables_from_law(conditional(base.law(cid)))
        c2 = shots * o["coincidence_fraction"]
        row = {"shots": int(shots), "expected_two_click_events": c2}
        if cid in P40_CIRCUITS:
            q = o["success_fraction_given_two_clicks"]
            q0 = observables_from_law(conditional(base.law(cid, x=0.0)))[
                "success_fraction_given_two_clicks"]
            g = observable_gradient(base, cid)
            s_pred = float(math.sqrt(max(g @ cov1 @ g, 0.0)))
            s_meas = math.sqrt(q * (1 - q) / c2) if c2 else float("inf")
            ref_shots = allocation.get(REFERENCE_CIRCUIT, 0)
            row.update({"q_predicted": q, "q_if_x0": q0, "sigma_q_prediction": s_pred,
                        "sigma_q_measurement": s_meas,
                        "separation_from_x0_in_sigma": (q - q0) / s_meas if s_meas else None,
                        "min_detectable_deviation_80pct": 2.8016 * math.sqrt(
                            s_meas ** 2 + s_pred ** 2),
                        "relative_sigma_coincidence_ratio_to_r0": math.sqrt(
                            1 / c2 + 1 / (ref_shots * ref_c)) if c2 and ref_shots else None})
        out["circuits"][cid] = row
    return out
