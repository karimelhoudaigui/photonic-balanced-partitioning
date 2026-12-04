"""Multiplexed Lucy/TGCC P40 campaign — offline part: design, plans, analysis.

Several independent 4-mode blocks in one job (docs/LUCY_P40_MULTIPLEX_STUDY.md).
Each block receives two photons on its connected inputs, routes them to its
logical modes 0 and 1 with a permutation, then runs one campaign circuit
(identity, HOM or a sealed P40 circuit). Blocks never interfere, so the job law
is the product of the block laws conditioned on a nonempty event.

This module opens no connection and never submits: ``plan``, ``preflight``,
``synthesize`` and ``analyze`` only. Execution (ledger, authorization, live
checks, run) is a separate, reviewed step and is not implemented here.

Analysis, as in the single-block campaign (``p40_threshold.analyze_campaign``):
* stage 1 (calibration): every block in full, except that events where a P40
  block shows two clicks or more are discarded (law conditioned on at most one
  click in every P40 block), so no two-photon P40 information enters it.
  Per-block efficiencies d_b and input-survival ratio, one efficiency scale per
  job (drift between calibration windows), stray clicks, and x (common to all
  input pairs, or one per block);
* stage 2: P40 two-click observables predicted without free parameter,
  parametric bootstrap band;
* stage 3: z and exact binomial test of the success fraction q, G statistic
  of the six-pattern law, x from the P40 pair laws alone, and a test of x
  uniformity across input pairs when HOM ran in several blocks.
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from . import lucy_p40 as c
from . import lucy_tgcc as v1
from . import lucy_threshold as t
from . import offline
from . import p40_threshold as m

PLAN_SCHEMA = "pbp.lucy-plan.v4-p40-multiplex"
MANIFEST_SCHEMA = "pbp.lucy-p40-multiplex-manifest.v1"
COUNTS_SCHEMA = "pbp.threshold-counts.multiplex.v1"
ANALYSIS_SCHEMA = "pbp.lucy-p40-multiplex-analysis.v1"
CIRCUITS = c.CIRCUITS
# Connected inputs observed on 2026-11-30 and 2026-12-04: 0 2 5 7 8 10 13 15 16 18 20 23.
BLOCK_LAYOUT = ({"offset": 0, "inputs": [0, 2]},
                {"offset": 4, "inputs": [5, 7]},
                {"offset": 8, "inputs": [8, 10]})
H, R3, R5, R0, R10, R20 = "hom", "p40_r1_3", "p40_r1_5", "p40_r0", "p40_r1_10", "p40_r1_20"
# Justification: scripts/lucy_multiplex_fisher.py (design multiplex3_no_identity).
LEVELS = {"multiplex3": [
    ((H, H, H), 8000), ((H, R5, R3), 8000), ((R3, R5, R5), 8000), ((R5, R3, R0), 8000),
    ((R5, R0, R3), 8000), ((R10, R5, R3), 8000), ((R5, R20, R5), 8000)]}
TOLERANCE = 1e-10
POP = np.array([i.bit_count() for i in range(16)])
TWO, LE1 = POP == 2, POP <= 1
SUCCESS_IDX = [int("1100", 2), int("0011", 2)]
PAIR_IDX = [int(k, 2) for k in m.PAIRS]


def _now():
    return datetime.now(UTC).isoformat()


# ---------------------------------------------------------------- design
def routing(relative_inputs):
    """Permutation sending the block's occupied modes to logical modes 0 and 1.

    Perceval/recipe convention: input mode i goes to output perm[i].
    """
    a, b = relative_inputs
    perm = [None] * 4
    perm[a], perm[b] = 0, 1
    free = iter((2, 3))
    return [p if p is not None else next(free) for p in perm]


def logical_gates(circuit_id):
    if circuit_id in m.P40_R:
        return m.p40_logical_gates(m.P40_R[circuit_id])
    if circuit_id == "hom":
        return [{"kind": "BS_Rx", "mode": 0, "theta": math.pi / 2}]
    if circuit_id == "identity":
        return []
    raise ValueError(f"Choose one of {CIRCUITS}")


def design_job(circuits):
    """Physical multiplexed job and its local verification (no network)."""
    circuits = tuple(circuits)
    if len(circuits) != len(BLOCK_LAYOUT) or any(cid not in CIRCUITS for cid in circuits):
        raise ValueError(f"A job needs {len(BLOCK_LAYOUT)} circuits among {CIRCUITS}")
    p = offline.local_perceval()
    modes = 4 * len(BLOCK_LAYOUT)
    physical_input = [0] * modes
    sealed = m.sealed_p40_circuits()
    blocks, compiled, worst = [], p.Circuit(modes), {}
    for cid, lay in zip(circuits, BLOCK_LAYOUT):
        for i in lay["inputs"]:
            physical_input[i] = 1
        relative = [i - lay["offset"] for i in lay["inputs"]]
        perm = routing(relative)
        lgates = logical_gates(cid)
        gates = [{"kind": "PERM", "permutation": perm}, *lgates]
        u = offline.recipe_unitary(gates)
        ulog = m.logical_unitary(cid)
        sub = offline.compile_recipe(gates)
        checks = {"U_phys_minus_U_log_P": float(np.max(np.abs(u - ulog @ np.eye(4)[:, perm]))),
                  "compile_error_up_to_phase": offline.phase_error(
                      u, np.asarray(sub.compute_unitary(), complex))}
        if cid in sealed:
            checks["logical_vs_sealed_P40"] = float(np.max(np.abs(ulog - sealed[cid]["unitary"])))
        compiled.add(lay["offset"], sub)
        blocks.append({"circuit_id": cid, "offset": lay["offset"], "inputs": lay["inputs"],
                       "relative_inputs": relative, "routing": perm, "logical_gates": lgates,
                       "physical_gates": gates, "physical_unitary": offline.encode_matrix(u),
                       "verification": checks})
        for k, v in checks.items():
            worst[k] = max(worst.get(k, 0.0), v)
    big = np.asarray(compiled.compute_unitary(), complex)
    mask = np.zeros((modes, modes), bool)
    for blk in blocks:
        o = blk["offset"]
        mask[o:o + 4, o:o + 4] = True
        worst["installed_block_error_up_to_phase"] = max(
            worst.get("installed_block_error_up_to_phase", 0.0),
            offline.phase_error(offline.decode_matrix(blk["physical_unitary"]), big[o:o + 4, o:o + 4]))
    worst["off_block_amplitude"] = float(np.max(np.abs(big[~mask])))
    backend = p.SLOSBackend()
    backend.set_circuit(compiled)
    backend.set_input_state(p.BasicState(physical_input))
    clicks = np.zeros(2 ** modes)
    for state, prob in backend.prob_distribution().items():
        clicks[int("".join("1" if n else "0" for n in state), 2)] += float(prob)
    expected = m.multiplex_law([m.click_law(m.logical_unitary(cid), 1.0) for cid in circuits])
    worst["slos_job_vs_product_of_block_laws"] = float(np.max(np.abs(clicks - expected)))
    if max(worst.values()) > TOLERANCE:
        raise ArithmeticError(f"Multiplexed design failed verification: {worst}")
    from perceval.serialization import serialize
    return {"circuits": list(circuits), "modes": modes, "physical_input": physical_input,
            "blocks": blocks, "output_labels": "block b logical modes 0..3 = job modes 4b..4b+3",
            "perceval_serialized": serialize(compiled), "verification": worst,
            "p40_sealed_sha256": dict(m.P40_HASHES)}


def parameters(modes):
    return dict(t.PARAMETERS, final_mode_number=modes)


# ---------------------------------------------------------------- plans
def _plan(design, slot, campaign, max_shots, wall_seconds):
    return {"schema": PLAN_SCHEMA, "target": t.TARGET, "route": t.ROUTE,
            "command": "sample_count", "campaign": campaign | {"slot": slot},
            "design": design, "expected_detector": t.EXPECTED_DETECTOR,
            "parameters": parameters(design["modes"]), "max_jobs": 1, "max_shots": max_shots,
            "max_samples": max_shots, "wall_seconds": wall_seconds,
            "shot_unit": "provider nonempty detection event over the whole job",
            "observable": "threshold click patterns on all job modes",
            "physical_attempts": None, "evidence_kind": "local_plan",
            "network_used": False, "authorization": False}


def _short(cid):
    return {"identity": "I", "hom": "H"}.get(cid, cid.replace("p40_", ""))


def campaign_plan(output, level="multiplex3", campaign_id="P40-MUX-TGCC-01",
                  wall_seconds=c.MAX_WALL_SECONDS):
    """Seal every multiplexed job of a level and the ordered manifest (local)."""
    if level not in LEVELS:
        raise ValueError(f"Level must be one of {sorted(LEVELS)}")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    designs, entries = {}, []
    for position, (circuits, shots) in enumerate(LEVELS[level], start=1):
        c._check_job(shots, wall_seconds)
        design = designs.setdefault(circuits, design_job(circuits))
        slot = f"{position:02d}-M{position - 1}-" + "+".join(_short(x) for x in circuits)
        plan = _plan(design, slot, {"campaign_id": campaign_id, "level": level,
                                    "position": position}, shots, wall_seconds)
        folder = output / "plans" / slot
        folder.mkdir(parents=True)
        v1.write_json(folder / "plan.json", plan)
        entries.append({"position": position, "slot": slot, "circuits": list(circuits),
                        "max_shots": shots, "plan": f"plans/{slot}/plan.json",
                        "plan_sha256": v1.sha(folder / "plan.json")})
    slots = {cid: sum(e["max_shots"] for e in entries for x in e["circuits"] if x == cid)
             for cid in CIRCUITS}
    totals = {"jobs": len(entries), "shots": sum(e["max_shots"] for e in entries),
              "block_slot_shots_by_circuit": slots,
              "max_shots_each": max(e["max_shots"] for e in entries)}
    if (totals["shots"] > c.HARD_LIMITS["max_total_shots"]
            or totals["jobs"] > c.HARD_LIMITS["max_jobs"]):
        raise ValueError("Level exceeds the code ceilings")
    manifest = {"schema": MANIFEST_SCHEMA, "campaign_id": campaign_id, "level": level,
                "target": t.TARGET, "block_layout": list(BLOCK_LAYOUT),
                "order": "strict: jobs are submitted in position order", "entries": entries,
                "totals": totals, "wall_seconds_each": wall_seconds, "network_used": False,
                "authorization": False, "created_utc": _now()}
    v1.write_json(output / "manifest.json", manifest)
    v1.write_json(output / "provenance.json", c.metadata())
    return output / "manifest.json"


def read_manifest(path):
    path = Path(path).resolve()
    manifest = json.loads(path.read_text())
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("Not a multiplexed P40 campaign manifest")
    for e in manifest["entries"]:
        if v1.sha(path.parent / e["plan"]) != e["plan_sha256"]:
            raise ValueError(f"Plan file changed after sealing: {e['slot']}")
    return manifest


def read_plan(path):
    plan = json.loads(Path(path).read_text())
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError("Not a multiplexed P40 plan")
    design = plan.get("design") or {}
    circuits = tuple(design.get("circuits") or ())
    modes = 4 * len(BLOCK_LAYOUT)
    fixed = {"target": t.TARGET, "route": t.ROUTE, "command": "sample_count",
             "expected_detector": t.EXPECTED_DETECTOR, "parameters": parameters(modes),
             "max_jobs": 1, "physical_attempts": None, "evidence_kind": "local_plan",
             "network_used": False, "authorization": False}
    for key, value in fixed.items():
        if offline.canonical(plan.get(key)) != offline.canonical(value):
            raise ValueError(f"Unsupported or modified plan field: {key}")
    if offline.canonical(c._rounded(design)) != offline.canonical(
            c._rounded(design_job(circuits))):
        raise ValueError("Plan design differs from the verified multiplexed design")
    c._check_job(plan.get("max_shots"), plan.get("wall_seconds"))
    if plan.get("max_samples") != plan["max_shots"]:
        raise ValueError("max_samples must equal max_shots")
    return plan


def build_experiment(pcvl, plan):
    design = plan["design"]
    circuit = pcvl.Circuit(design["modes"])
    for blk in design["blocks"]:
        sub = pcvl.Circuit(4)
        for gate in blk["physical_gates"]:
            if gate["kind"] == "BS_Rx":
                sub.add(gate["mode"], pcvl.BS.Rx(theta=gate["theta"]))
            elif gate["kind"] == "PERM":
                sub.add(0, pcvl.PERM(gate["permutation"]))
            else:
                raise ValueError("Unsupported optical gate")
        circuit.add(blk["offset"], sub)
    big = np.asarray(circuit.compute_unitary(), complex)
    error = max(offline.phase_error(offline.decode_matrix(blk["physical_unitary"]),
                                    big[blk["offset"]:blk["offset"] + 4,
                                        blk["offset"]:blk["offset"] + 4])
                for blk in design["blocks"])
    if error > TOLERANCE:
        raise ArithmeticError("Installed Perceval disagrees with the sealed block unitaries")
    experiment = pcvl.Experiment(m_circuit=circuit)
    experiment.with_input(pcvl.BasicState(design["physical_input"]))
    experiment.min_detected_photons_filter(plan["parameters"]["min_detected_photons"])
    return experiment, error


def preflight_all(manifest_path, output, *, runtime_factory=None):
    """Build every job offline (ccc-quantum): no QPU object, no submit."""
    manifest = read_manifest(manifest_path)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    if runtime_factory is None:
        import perceval as pcvl
        from perceval_interop import MyQLMHelper as helper
    else:
        pcvl, helper, _ = runtime_factory()
    worst = 0.0
    for e in manifest["entries"]:
        plan_path = Path(manifest_path).resolve().parent / e["plan"]
        plan = read_plan(plan_path)
        experiment, error = build_experiment(pcvl, plan)
        job = helper.make_job("sample_count", experiment, params=dict(plan["parameters"]),
                              max_shots=plan["max_shots"], max_samples=plan["max_samples"])
        folder = output / e["slot"]
        folder.mkdir()
        job.dump(str(folder / "request.job"))
        v1.write_json(folder / "preflight.json", {
            "plan_sha256": v1.sha(plan_path), "slot": e["slot"],
            "installed_unitary_error": error, "network_used": False, "submit_called": False,
            "provenance": c.metadata()})
        worst = max(worst, error)
    summary = {"manifest_sha256": v1.sha(manifest_path), "jobs": len(manifest["entries"]),
               "max_installed_unitary_error": worst,
               "verdict": "PASS" if worst <= TOLERANCE else "FAIL",
               "network_used": False, "submit_called": False}
    v1.write_json(output / "preflight-summary.json", summary)
    return summary


# ---------------------------------------------------------------- model
class Params:
    """Per-block efficiencies and input-survival ratios, x, stray clicks, job scales."""

    def __init__(self, x, d, tau_ratio, dark=1e-5, job_scale=None, noise=(0.0, 0.0)):
        self.x = np.atleast_1d(np.asarray(x, float))
        self.d = np.asarray(d, float).reshape(-1, 4)
        self.tau_ratio = np.asarray(tau_ratio, float).reshape(-1)
        self.dark = float(dark)
        self.job_scale = dict(job_scale or {})
        self.noise = tuple(float(v) for v in noise)

    def x_of(self, b):
        return float(self.x[b] if len(self.x) > 1 else self.x[0])

    def block_law(self, b, circuit_id, job=None, x=None):
        r = self.tau_ratio[b]
        tau = (1.0, r) if r <= 1 else (1 / r, 1.0)
        d = np.clip(self.d[b] * self.job_scale.get(job, 1.0), 0.0, 1.0)
        return m.click_law(m.logical_unitary(circuit_id), self.x_of(b) if x is None else x,
                           tau, d, self.dark, self.noise)

    def job_law(self, circuits, job=None):
        """Conditional law over all job patterns (for simulation)."""
        return m.conditional(m.multiplex_law(
            [self.block_law(b, cid, job) for b, cid in enumerate(circuits)]))

    def as_dict(self):
        return {"x": self.x.tolist(), "d": self.d.tolist(), "tau_ratio": self.tau_ratio.tolist(),
                "dark": self.dark, "job_scale": self.job_scale,
                "noise_photon_per_input": list(self.noise)}


def scenario(eta=0.0282, x=0.88, asymmetries=None, dark=1e-5, job_scale=None, blocks=3):
    asym = np.asarray(asymmetries if asymmetries is not None
                      else [(1.0, 1.13, 1.0, 1.0)] * blocks, float)
    return Params(x, eta * asym, np.ones(len(asym)), dark, job_scale)


def batch_laws(circuit_id, x, tau0, tau1, d, dark):
    """click_law for V parameter variants at once (no noise photon); shape (V, 16).

    Same formulas as p40_threshold.click_law, vectorized over the first axis.
    """
    direct, interference, bunched, cols = m._terms(np.asarray(m.logical_unitary(circuit_id)))
    x, tau0, tau1, dark = (np.asarray(v, float) for v in (x, tau0, tau1, dark))
    both = tau0 * tau1
    q = both[:, None, None] * (direct[None] + x[:, None, None] * interference[None])
    q[:, np.arange(4), np.arange(4)] = 0.0
    out = np.zeros((len(x), 16))
    iu, ju = m._UPPER
    out[:, m.PAIR_INDEX[iu, ju]] = q[:, iu, ju] * d[:, iu] * d[:, ju]
    one = np.einsum("vij,vj->vi", q, 1 - d) * d
    one += (both * (1 + x))[:, None] * bunched[None] * (1 - (1 - d) ** 2)
    one += ((tau0 * (1 - tau1))[:, None] * cols[None, :, 0]
            + (tau1 * (1 - tau0))[:, None] * cols[None, :, 1]) * d
    out[:, m.SINGLE_PATTERN] = one
    out[:, 0] = 1.0 - out[:, 1:].sum(axis=1)
    transfer = (m._SUBSET[None] * dark[:, None, None] ** m._ADDED[None]
                * (1 - dark[:, None, None]) ** m._ZEROS[None])
    return np.einsum("vnm,vm->vn", transfer, out)


def _is_p40(cid):
    return cid in m.P40_CIRCUITS


def _log_likelihood(params, item, stage1):
    laws = [params.block_law(b, cid, item["job"]) for b, cid in enumerate(item["circuits"])]
    pats, counts = item["patterns"], item["counts"]
    logp = np.zeros(len(counts))
    for b, law in enumerate(laws):
        logp += np.log(np.maximum(law[pats[:, b]], 1e-300))
    vacuum = math.prod(law[0] for law in laws)
    if not stage1:
        return float(np.dot(counts, logp) - counts.sum() * math.log(1 - vacuum))
    keep = np.ones(len(counts), bool)
    allowed = 1.0
    for b, cid in enumerate(item["circuits"]):
        if _is_p40(cid):
            keep &= LE1[pats[:, b]]
            allowed *= laws[b][LE1].sum()
    n = counts[keep]
    return float(np.dot(n, logp[keep]) - n.sum() * math.log(allowed - vacuum))


def _saturated(data, stage1):
    total = 0.0
    for item in data:
        n = item["counts"]
        if stage1:
            keep = np.ones(len(n), bool)
            for b, cid in enumerate(item["circuits"]):
                if _is_p40(cid):
                    keep &= LE1[item["patterns"][:, b]]
            n = n[keep]
        tot = n.sum()
        if tot:
            pos = n > 0
            total += float(np.dot(n[pos], np.log(n[pos] / tot)))
    return total


def _unpack(theta, nblocks, jobs, x_mode, fixed_x=None):
    k = 0
    if fixed_x is not None:
        x = fixed_x
    else:
        nx = nblocks if x_mode == "per_block" else 1
        x, k = theta[:nx], nx
    d = np.exp(theta[k:k + 4 * nblocks]).reshape(nblocks, 4)
    k += 4 * nblocks
    tau = np.exp(theta[k:k + nblocks])
    k += nblocks
    dark = math.exp(theta[k])
    scale = {j: math.exp(v) for j, v in zip(jobs[1:], theta[k + 1:])}
    return Params(x, d, tau, dark, scale)


def fit(data, *, stage1=True, x_mode="common", start=None, fixed_x=None):
    """Maximum likelihood over multiplexed captures; returns (Params, info)."""
    from scipy.optimize import minimize
    nblocks = len(BLOCK_LAYOUT)
    jobs = sorted({item["job"] for item in data})
    start = start or scenario()
    nx = nblocks if x_mode == "per_block" else 1
    sx = np.resize(start.x, nx)
    theta0 = ([] if fixed_x is not None else list(sx)) + list(np.log(start.d).reshape(-1)) + \
        list(np.log(start.tau_ratio)) + [math.log(max(start.dark, 1e-7))] + \
        [math.log(start.job_scale.get(j, 1.0)) for j in jobs[1:]]
    bounds = ([] if fixed_x is not None else [(0.0, 1.0)] * nx) + \
        [(math.log(1e-5), 0.0)] * (4 * nblocks) + [(math.log(0.05), math.log(20.0))] * nblocks + \
        [(math.log(1e-8), math.log(1e-2))] + [(math.log(0.2), math.log(5.0))] * (len(jobs) - 1)
    offset = _saturated(data, stage1)
    nx = 0 if fixed_x is not None else nx
    job_index = {j: i for i, j in enumerate(jobs)}

    def nll_variants(thetas):
        """NLL (minus saturated) for every row of ``thetas``; vectorized over rows."""
        k = nx
        xs = (np.full((len(thetas), 1), fixed_x) if fixed_x is not None else thetas[:, :nx])
        d = np.exp(thetas[:, k:k + 4 * nblocks]).reshape(len(thetas), nblocks, 4)
        k += 4 * nblocks
        r = np.exp(thetas[:, k:k + nblocks])
        dark = np.exp(thetas[:, k + nblocks])
        scales = np.ones((len(thetas), len(jobs)))
        scales[:, 1:] = np.exp(thetas[:, k + nblocks + 1:])
        tau0, tau1 = np.where(r <= 1, 1.0, 1 / r), np.where(r <= 1, r, 1.0)
        total = np.zeros(len(thetas))
        for item in data:
            j = job_index[item["job"]]
            laws = []
            for b, cid in enumerate(item["circuits"]):
                xb = xs[:, b] if xs.shape[1] > 1 else xs[:, 0]
                db = np.clip(d[:, b, :] * scales[:, j, None], 0.0, 1.0)
                laws.append(batch_laws(cid, xb, tau0[:, b], tau1[:, b], db, dark))
            pats, counts = item["patterns"], item["counts"]
            logp = sum(np.log(np.maximum(lw[:, pats[:, b]], 1e-300)) for b, lw in enumerate(laws))
            vacuum = np.prod([lw[:, 0] for lw in laws], axis=0)
            if stage1:
                keep = np.ones(len(counts), bool)
                allowed = np.ones(len(thetas))
                for b, cid in enumerate(item["circuits"]):
                    if _is_p40(cid):
                        keep &= LE1[pats[:, b]]
                        allowed = allowed * laws[b][:, LE1].sum(axis=1)
                n = counts[keep]
                total += logp[:, keep] @ n - n.sum() * np.log(allowed - vacuum)
            else:
                total += logp @ counts - counts.sum() * np.log(1 - vacuum)
        return -(total - offset)

    step = 1e-6

    def objective(theta):
        eye = np.eye(len(theta)) * step
        values = nll_variants(np.vstack([theta, theta + eye, theta - eye]))
        n = len(theta)
        return values[0], (values[1:n + 1] - values[n + 1:]) / (2 * step)
    options = {"ftol": 1e-13, "gtol": 1e-8, "maxiter": 5000}
    res = minimize(objective, np.array(theta0, float), jac=True, method="L-BFGS-B",
                   bounds=bounds, options=options)
    res = minimize(objective, res.x, jac=True, method="L-BFGS-B", bounds=bounds,
                   options=options)
    params = _unpack(res.x, nblocks, jobs, x_mode, fixed_x)
    params.job_scale = {jobs[0]: 1.0, **params.job_scale}
    return params, {"converged": bool(res.success), "nll_minus_saturated": float(res.fun),
                    "iterations": int(res.nit), "x_mode": x_mode, "stage1": stage1,
                    "jobs": jobs}


# ---------------------------------------------------------------- data
def to_item(slot, circuits, pattern_counts):
    """Dense item from {M-bit pattern string: count}."""
    modes = 4 * len(circuits)
    pats, counts = [], []
    for pattern, n in sorted(pattern_counts.items()):
        if len(pattern) != modes or set(pattern) - {"0", "1"}:
            raise ValueError(f"Unexpected pattern {pattern!r}")
        if pattern == "0" * modes:
            continue
        pats.append([int(pattern[4 * b:4 * b + 4], 2) for b in range(len(circuits))])
        counts.append(n)
    return {"job": slot, "slot": slot, "circuits": tuple(circuits),
            "patterns": np.array(pats, int).reshape(-1, len(circuits)),
            "counts": np.array(counts, float)}


def simulate(params, circuits, job, shots, rng):
    law = params.job_law(circuits, job)
    draws = rng.multinomial(int(shots), law)
    modes = 4 * len(circuits)
    return {format(i + 1, f"0{modes}b"): int(n) for i, n in enumerate(draws) if n}


def synthesize(manifest_path, output, *, seed=20261204, x=0.88, eta=0.0309,
               asymmetries=((1.0, 1.13, 1.0, 1.0), (1.0, 0.92, 1.05, 1.0),
                            (1.2, 1.0, 0.95, 1.0)), dark=1e-5, job_drift=0.97):
    """Labelled synthetic captures for every manifest job (never hardware evidence)."""
    manifest = read_manifest(manifest_path)
    slots = [e["slot"] for e in manifest["entries"]]
    truth = scenario(eta, x, asymmetries, dark, {s: job_drift ** i for i, s in enumerate(slots)})
    rng = np.random.default_rng(seed)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    for e in manifest["entries"]:
        counts = simulate(truth, e["circuits"], e["slot"], e["max_shots"], rng)
        folder = output / e["slot"]
        folder.mkdir()
        rows = [{"state": [int(ch) for ch in k], "count": n} for k, n in sorted(counts.items())]
        v1.write_json(folder / "threshold-counts.json", {
            "schema": COUNTS_SCHEMA, "evidence_kind": "local_synthetic",
            "circuits": e["circuits"], "modes": 4 * len(e["circuits"]), "rows": rows,
            "total": sum(counts.values()), "physical_attempts": None,
            "states_with_value_above_one": 0})
        v1.write_json(folder / "request.json", {"plan_sha256": e["plan_sha256"], "synthetic": True})
    v1.write_json(output / "synthetic-truth.json", {
        "evidence_kind": "local_synthetic", "seed": seed, "params": truth.as_dict(),
        "manifest_sha256": v1.sha(manifest_path), "warning": "synthetic; not QPU data"})
    return output


def load_captures(manifest_path, capture_dirs):
    manifest = read_manifest(manifest_path)
    by_sha = {e["plan_sha256"]: e for e in manifest["entries"]}
    data, sources = [], []
    for directory in capture_dirs:
        directory = Path(directory)
        meta = None
        for name in ("request.json", "fetch.json"):
            if (directory / name).is_file():
                meta = json.loads((directory / name).read_text())
                break
        if meta is None or meta.get("plan_sha256") not in by_sha:
            raise ValueError(f"Capture {directory} does not belong to this manifest")
        entry = by_sha[meta["plan_sha256"]]
        counts_path = directory / "threshold-counts.json"
        record = json.loads(counts_path.read_text())
        if record.get("schema") != COUNTS_SCHEMA or record["circuits"] != entry["circuits"]:
            raise ValueError(f"Counts in {directory} do not match their plan")
        if record.get("states_with_value_above_one"):
            raise ValueError("Non-threshold values in counts; refuse to relabel")
        patterns = {}
        for row in record["rows"]:
            if any(n not in (0, 1) for n in row["state"]):
                raise ValueError("Non-threshold value in a row; refuse to relabel")
            key = "".join(str(n) for n in row["state"])
            patterns[key] = patterns.get(key, 0) + row["count"]
        data.append(to_item(entry["slot"], entry["circuits"], patterns))
        sources.append({"slot": entry["slot"], "directory": str(directory),
                        "evidence_kind": record["evidence_kind"],
                        "threshold_counts_sha256": v1.sha(counts_path)})
    if len({s["slot"] for s in sources}) != len(sources):
        raise ValueError("The same manifest job was supplied twice")
    return manifest, data, sources


# ---------------------------------------------------------------- analysis
def _occurrences(data, cid):
    return [(item, b) for item in data for b, x in enumerate(item["circuits"]) if x == cid]


def measured_pairs(data, cid):
    """Pooled six-pattern two-click counts of a circuit over its blocks."""
    pairs = np.zeros(16)
    for item, b in _occurrences(data, cid):
        block = item["patterns"][:, b]
        np.add.at(pairs, block[TWO[block]], item["counts"][TWO[block]])
    return pairs


def predicted(params, data, cid, x=None):
    """Two-click law of a circuit, weighted by each occurrence's expected two-click count."""
    laws, weights = [], []
    for item, b in _occurrences(data, cid):
        laws_job = [params.block_law(bb, cc, item["job"]) for bb, cc in enumerate(item["circuits"])]
        law = params.block_law(b, cid, item["job"], x)
        vacuum = math.prod(lw[0] for lw in laws_job)
        weights.append(item["counts"].sum() * law[TWO].sum() / (1 - vacuum))
        laws.append(law * TWO / law[TWO].sum())
    pair = np.average(laws, axis=0, weights=weights)
    return {"success_fraction_given_two_clicks": float(pair[SUCCESS_IDX].sum()),
            "pair_pattern_law_given_two_clicks": {k: float(pair[int(k, 2)]) for k in m.PAIRS},
            "expected_two_click_events": float(sum(weights))}


def x_uniformity(data, start):
    """LR test of one common x against one x per block (HOM must run in several blocks)."""
    from scipy.stats import chi2
    hom_blocks = {b for item in data for b, cid in enumerate(item["circuits"]) if cid == "hom"}
    if len(hom_blocks) < 2:
        return None
    common, ic = fit(data, x_mode="common", start=start)
    per, ip = fit(data, x_mode="per_block", start=common)
    llr = 2 * (ic["nll_minus_saturated"] - ip["nll_minus_saturated"])
    dof = len(BLOCK_LAYOUT) - 1
    return {"x_common": common.x.tolist(), "x_per_block": per.x.tolist(), "lr_statistic": llr,
            "dof": dof, "p_value": float(chi2.sf(max(llr, 0.0), dof)),
            "hom_blocks": sorted(hom_blocks)}


def _profile_x_p40(params, data):
    """x from the P40 six-pattern laws alone (stage-1 nuisances fixed)."""
    from scipy.optimize import minimize_scalar
    p40 = [cid for cid in m.P40_CIRCUITS if _occurrences(data, cid)]
    obs = {cid: measured_pairs(data, cid) for cid in p40}

    def nll(x):
        total = 0.0
        for cid in p40:
            law = np.array([predicted(params, data, cid, x)["pair_pattern_law_given_two_clicks"][k]
                            for k in m.PAIRS])
            total -= float(np.dot(obs[cid][PAIR_IDX], np.log(np.maximum(law, 1e-300))))
        return total
    grid = np.linspace(0, 1, 101)
    values = np.array([nll(g) for g in grid])
    best = minimize_scalar(nll, bounds=(0, 1), method="bounded")
    low = float(min(best.fun, values.min()))
    inside = grid[values <= low + 1.920729]
    return {"estimate": float(best.x), "low": float(inside.min()), "high": float(inside.max()),
            "llr_x0": float(nll(0.0) - low),
            "method": "profile of the P40 two-click pattern laws, stage-1 nuisances fixed"}


def analyze_campaign(data, *, bootstrap=200, seed=20261204, x_mode="common"):
    from scipy.stats import binom, chi2
    rng = np.random.default_rng(seed)
    cal, info = fit(data, x_mode=x_mode)
    p40 = [cid for cid in m.P40_CIRCUITS if _occurrences(data, cid)]
    pred = {cid: predicted(cal, data, cid) for cid in p40}
    boot = []
    for _ in range(bootstrap):
        fake = [to_item(it["slot"], it["circuits"],
                        simulate(cal, it["circuits"], it["job"], it["counts"].sum(), rng))
                for it in data]
        pb, _ = fit(fake, x_mode=x_mode, start=cal)
        boot.append((pb.x.tolist(), {cid: predicted(pb, data, cid) for cid in p40}))
    rows, chi2_total, dof, excluded = {}, 0.0, 0, []
    for cid in p40:
        pairs = measured_pairs(data, cid)
        c2, k = int(pairs[PAIR_IDX].sum()), int(pairs[SUCCESS_IDX].sum())
        q = pred[cid]["success_fraction_given_two_clicks"]
        band = m._band([b[1][cid]["success_fraction_given_two_clicks"] for b in boot])
        lo, hi = m.clopper_pearson(k, c2)
        row = {"blocks": sorted({b for _, b in _occurrences(data, cid)}),
               "measured": {"two_click_events": c2, "success_two_click_events": k,
                            "success_fraction_given_two_clicks": {
                                "estimate": k / c2 if c2 else None, "low": lo, "high": hi},
                            "pair_patterns": {key: int(pairs[int(key, 2)]) for key in m.PAIRS}},
               "predicted": {"success_fraction_given_two_clicks": {"estimate": q, **band},
                             "pair_pattern_law_given_two_clicks":
                                 pred[cid]["pair_pattern_law_given_two_clicks"],
                             "expected_two_click_events": pred[cid]["expected_two_click_events"]}}
        if c2:
            var = q * (1 - q) / c2 + band["sd"] ** 2
            z = (k / c2 - q) / math.sqrt(var) if var > 0 else None
            row["comparison"] = {
                "z_success_fraction": z,
                "binomial_two_sided_p_ignoring_prediction_uncertainty": float(min(1.0, 2 * min(
                    binom.cdf(k, c2, q), binom.sf(k - 1, c2, q)))),
                "g_statistic_pair_law": m._g_stat(row["measured"]["pair_patterns"],
                                                  pred[cid]["pair_pattern_law_given_two_clicks"]),
                "distinguishable_x0_success_fraction": predicted(cal, data, cid, 0.0)[
                    "success_fraction_given_two_clicks"]}
            included = z is not None and m.in_global_test(c2, q)
            row["comparison"]["included_in_global_test"] = included
            if included:
                chi2_total, dof = chi2_total + z * z, dof + 1
            else:
                excluded.append(cid)
        rows[cid] = row
    return {
        "schema": ANALYSIS_SCHEMA,
        "stage1_calibration": {"params": cal.as_dict(), "fit": info,
                               "x_bootstrap": [m._band([b[0][i] for b in boot])
                                               for i in range(len(cal.x))]},
        "per_circuit": rows,
        "global_success_fraction_test": {
            "chi2": chi2_total, "dof": dof,
            "p_value": float(chi2.sf(chi2_total, dof)) if dof else None,
            "excluded_small_expected_counts": excluded,
            "min_expected_successes_and_failures": m.MIN_EXPECTED_FOR_Z,
            "note": "sum of per-circuit z^2 over circuits with >= 5 expected successes and "
                    "failures; correlations through shared calibration ignored"},
        "x_from_p40_only_profile": _profile_x_p40(cal, data) if p40 else None,
        "x_uniformity_across_input_pairs": x_uniformity(data, cal),
        "bootstrap": {"replicates": bootstrap, "seed": seed, "kind": "parametric, stage 1"},
        "model_assumptions": [*m.MODEL_ASSUMPTIONS,
                              "blocks independent: no crosstalk between blocks",
                              "one efficiency scale per job (drift between windows)"],
        "not_measurable_with_threshold_detection": m.UNMEASURABLE,
    }


def analyze(manifest_path, capture_dirs, output, *, bootstrap=200, seed=20261204,
            x_mode="common"):
    manifest, data, sources = load_captures(manifest_path, capture_dirs)
    kinds = sorted({s["evidence_kind"] for s in sources})
    hardware = kinds == ["hardware_threshold_capture"]
    result = analyze_campaign(data, bootstrap=bootstrap, seed=seed, x_mode=x_mode)
    missing = [e["slot"] for e in manifest["entries"]
               if e["slot"] not in {s["slot"] for s in sources}]
    report = {"schema": ANALYSIS_SCHEMA, "created_utc": _now(), "evidence_kinds": kinds,
              "label": "HARDWARE" if hardware else "SYNTHETIC OR MIXED: NOT QPU EVIDENCE",
              "manifest_sha256": v1.sha(manifest_path), "sources": sources,
              "missing_manifest_jobs": missing, "physical_attempts": None, "pnr": False,
              "analysis": result, "provenance": c.metadata()}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "analysis.json", report)
    (output / "table_p40_multiplex.md").write_text(markdown_table(report))
    return report


def markdown_table(report):
    a = report["analysis"]
    fmt = c._fmt
    out = [f"Evidence: **{report['label']}**", "",
           f"x (stage 1, {a['stage1_calibration']['fit']['x_mode']}): "
           + ", ".join(fmt(v) for v in a["stage1_calibration"]["params"]["x"]), "",
           "| circuit | blocks | C2 | q (x=0) | q predicted [95 %] | q measured [95 %] | z |",
           "|---|---|---|---|---|---|---|"]
    for cid, row in a["per_circuit"].items():
        qp, qm = row["predicted"]["success_fraction_given_two_clicks"], \
            row["measured"]["success_fraction_given_two_clicks"]
        comp = row.get("comparison", {})
        out.append(f"| {cid} | {row['blocks']} | {row['measured']['two_click_events']} | "
                   f"{fmt(comp.get('distinguishable_x0_success_fraction'))} | "
                   f"{c._interval(qp['estimate'], qp['low'], qp['high'])} | "
                   f"{c._interval(qm['estimate'], qm['low'], qm['high'])} | "
                   f"{fmt(comp.get('z_success_fraction'), 2)} |")
    xu = a.get("x_uniformity_across_input_pairs")
    if xu:
        out += ["", (f"x uniformity across input pairs: per block {[round(v, 3) for v in xu['x_per_block']]}"
                f", LR = {xu['lr_statistic']:.2f} ({xu['dof']} dof), p = {xu['p_value']:.3f}")]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- CLI
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="Seal all multiplexed jobs of a level and the manifest")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--level", choices=sorted(LEVELS), default="multiplex3")
    p.add_argument("--campaign-id", default="P40-MUX-TGCC-01")
    p = sub.add_parser("preflight", help="Build every job offline in ccc-quantum")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p = sub.add_parser("synthesize", help="Labelled synthetic captures (local, not QPU)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--seed", type=int, default=20261204)
    p = sub.add_parser("analyze", help="Analyze captures (local)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--capture", required=True, type=Path, action="append")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--bootstrap", type=int, default=200)
    p.add_argument("--x-mode", choices=("common", "per_block"), default="common")
    args = parser.parse_args(argv)
    if args.command == "plan":
        path = campaign_plan(args.output, args.level, args.campaign_id)
        result = {"manifest": str(path), "sha256": v1.sha(path),
                  "totals": json.loads(path.read_text())["totals"], "network_used": False}
    elif args.command == "preflight":
        result = preflight_all(args.manifest, args.output)
    elif args.command == "synthesize":
        result = {"synthetic_captures": str(synthesize(args.manifest, args.output,
                                                       seed=args.seed))}
    else:
        report = analyze(args.manifest, args.capture, args.output, bootstrap=args.bootstrap,
                         x_mode=args.x_mode)
        result = {"label": report["label"],
                  "x": report["analysis"]["stage1_calibration"]["params"]["x"]}
    print(json.dumps(result, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
