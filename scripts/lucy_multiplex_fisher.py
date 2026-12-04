"""Fisher comparison: multiplexed P40 campaign vs the current single-block plan.

Offline, seconds on one core, no network. Same planning assumptions as
scripts/lucy_p40_budget.py (x = 0.88, mode-1 asymmetry 1.13, dark 1e-5,
declared transmittance 2.82 % and 1.25 %), same total shots (56 000).

Stage-1 (calibration) information, as in the pre-registered analysis: blocks
running identity/HOM are used in full; for blocks running a P40 circuit, events
where that block shows two clicks or more are discarded (the law is
conditioned on at most one click in every P40 block), so no two-photon P40
information enters the calibration. With one block this is exactly the
single-click mode law of p40_threshold.power_summary (checked below).

Each block has its own efficiencies d_b (4) and input-survival ratio tau_b;
x is common to all input pairs ("x common") or one per block ("x per block").

    PYTHONPATH=src python scripts/lucy_multiplex_fisher.py --output <fresh dir>
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lucy_p40_budget as budget

from photonic_balanced_partitioning.hardware import lucy_p40 as c
from photonic_balanced_partitioning.hardware import p40_threshold as m

ETAS = (0.0282, 0.0125)
X_TRUE, ASYM, DARK = budget.X_TRUE, budget.ASYMMETRY, budget.DARK
POP = np.array([i.bit_count() for i in range(16)])
TWO = POP == 2
SUCCESS = np.array([i in (int("1100", 2), int("0011", 2)) for i in range(16)])
STEP = 1e-6


def single_block_jobs():
    return [[(job["circuit_id"],), job["max_shots"]]
            for block in c.LEVELS["recommended"] for job in block]


H, I = "hom", "identity"
R3, R5, R0, R10, R20 = "p40_r1_3", "p40_r1_5", "p40_r0", "p40_r1_10", "p40_r1_20"
N_JOB = 8000
DESIGNS = {
    "single_block_recommended": {"blocks": 1, "x": "common", "jobs": single_block_jobs()},
    "multiplex3_no_identity": {"blocks": 3, "x": "common", "jobs": [
        [(H, H, H), N_JOB], [(H, R5, R3), N_JOB], [(R3, R5, R5), N_JOB], [(R5, R3, R0), N_JOB],
        [(R5, R0, R3), N_JOB], [(R10, R5, R3), N_JOB], [(R5, R20, R5), N_JOB]]},
    "multiplex3_with_identity": {"blocks": 3, "x": "common", "jobs": [
        [(H, H, H), N_JOB], [(H, R5, R3), N_JOB], [(R3, R5, I), N_JOB], [(R5, R3, R0), N_JOB],
        [(R5, R0, R3), N_JOB], [(R10, R5, R3), N_JOB], [(R5, R20, I), N_JOB]]},
    "multiplex3_no_identity_x_per_block": {"blocks": 3, "x": "per_block", "jobs": [
        [(H, H, H), N_JOB], [(H, R5, R3), N_JOB], [(R3, R5, R5), N_JOB], [(R5, R3, R0), N_JOB],
        [(R5, R0, R3), N_JOB], [(R10, R5, R3), N_JOB], [(R5, R20, R5), N_JOB]]},
}


class Model:
    """theta = [x (1 or B)] + per block [ln d0..d3, ln tau_ratio]."""

    def __init__(self, blocks, x_mode, eta):
        self.blocks, self.x_mode = blocks, x_mode
        self.nx = blocks if x_mode == "per_block" else 1
        d = np.log(eta * np.asarray(ASYM, float))
        self.theta0 = np.array([X_TRUE] * self.nx + [*d, 0.0] * blocks)

    def block_params(self, theta, b):
        x = theta[b if self.x_mode == "per_block" else 0]
        base = self.nx + 5 * b
        d = np.exp(theta[base:base + 4])
        tr = math.exp(theta[base + 4])
        tau = (1.0, tr) if tr <= 1 else (1 / tr, 1.0)
        return x, tau, d

    def block_law(self, theta, b, cid, x=None):
        bx, tau, d = self.block_params(theta, b)
        return m.click_law(m.logical_unitary(cid), bx if x is None else x, tau, d, DARK)

    def job_law(self, theta, circuits, stage1):
        laws = [self.block_law(theta, b, cid) for b, cid in enumerate(circuits)]
        joint = m.multiplex_law(laws).reshape([16] * len(circuits))
        joint = joint.copy()
        joint[(0,) * len(circuits)] = 0.0                       # provider events are nonempty
        if stage1:
            for b, cid in enumerate(circuits):
                if cid in m.P40_CIRCUITS:
                    idx = [slice(None)] * len(circuits)
                    idx[b] = POP >= 2
                    joint[tuple(idx)] = 0.0                     # no two-photon P40 information
        flat = joint.reshape(-1)
        return flat / flat.sum()


def fisher(model, jobs, stage1):
    info = np.zeros((len(model.theta0),) * 2)
    for circuits, shots in jobs:
        p0 = model.job_law(model.theta0, circuits, stage1)
        keep = p0 > 1e-300
        jac = []
        for k in range(len(model.theta0)):
            h = np.zeros_like(model.theta0)
            h[k] = STEP
            jac.append((model.job_law(model.theta0 + h, circuits, stage1)[keep]
                        - model.job_law(model.theta0 - h, circuits, stage1)[keep]) / (2 * STEP))
        jac = np.array(jac)
        n_obs = shots
        if stage1:   # observed events = those not discarded
            full = model.job_law(model.theta0, circuits, False).reshape([16] * len(circuits))
            kept = full.copy()
            for b, cid in enumerate(circuits):
                if cid in m.P40_CIRCUITS:
                    idx = [slice(None)] * len(circuits)
                    idx[b] = POP >= 2
                    kept[tuple(idx)] = 0.0
            n_obs = shots * kept.sum()
        info += n_obs * (jac / p0[keep]) @ jac.T
    return info


def per_circuit(model, jobs, cov1):
    """Pooled q, C2, measurement and prediction sigma per P40 circuit."""
    out = {}
    for cid in m.P40_CIRCUITS:
        entries = []
        for circuits, shots in jobs:
            full = model.job_law(model.theta0, circuits, False).reshape([16] * len(circuits))
            for b, cc in enumerate(circuits):
                if cc != cid:
                    continue
                axes = tuple(a for a in range(len(circuits)) if a != b)
                block_marg = full.sum(axis=axes) if axes else full
                c2 = shots * block_marg[TWO].sum()
                entries.append((b, c2))
        if not entries:
            continue
        c2_tot = sum(e[1] for e in entries)

        def pooled_q(theta, x=None, entries=entries, c2_tot=c2_tot, cid=cid):
            qs = []
            for b, w in entries:
                law = model.block_law(theta, b, cid, x)
                qs.append(w * law[SUCCESS].sum() / law[TWO].sum())
            return sum(qs) / c2_tot

        q = pooled_q(model.theta0)
        q0 = pooled_q(model.theta0, x=0.0)
        grad = []
        for k in range(len(model.theta0)):
            h = np.zeros_like(model.theta0)
            h[k] = STEP
            grad.append((pooled_q(model.theta0 + h) - pooled_q(model.theta0 - h)) / (2 * STEP))
        grad = np.array(grad)
        s_pred = math.sqrt(max(grad @ cov1 @ grad, 0.0))
        s_meas = math.sqrt(q * (1 - q) / c2_tot)
        out[cid] = {"blocks_used": sorted({e[0] for e in entries}),
                    "expected_two_click_events": c2_tot, "q": q, "q_if_x0": q0,
                    "sigma_q_measurement": s_meas, "sigma_q_prediction": s_pred,
                    "separation_from_x0_in_sigma": (q - q0) / s_meas,
                    "min_detectable_deviation_80pct": 2.8016 * math.hypot(s_meas, s_pred)}
    return out


def evaluate(name, design, eta):
    model = Model(design["blocks"], design["x"], eta)
    jobs = design["jobs"]
    i1, ifull = fisher(model, jobs, True), fisher(model, jobs, False)
    cov1 = np.linalg.pinv(i1)
    covf = np.linalg.pinv(ifull)
    nx = model.nx
    return {"design": name, "eta": eta, "blocks": design["blocks"], "x_mode": design["x"],
            "jobs": len(jobs), "total_shots": int(sum(s for _, s in jobs)),
            "sigma_x_calibration": [float(math.sqrt(cov1[k, k])) for k in range(nx)],
            "sigma_x_global": [float(math.sqrt(covf[k, k])) for k in range(nx)],
            "circuits": per_circuit(model, jobs, cov1),
            "job_list": [[list(cc), s] for cc, s in jobs]}


def check_against_power_summary(eta=0.0282):
    """With one block the stage-1 definition must equal p40_threshold.power_summary."""
    alloc = budget.allocation(c.LEVELS["recommended"])
    ref = m.power_summary(budget.base(eta), alloc)
    mine = evaluate("check", DESIGNS["single_block_recommended"], eta)
    return {"sigma_x_calibration_power_summary": ref["sigma_x_calibration_stage"],
            "sigma_x_calibration_this_script": mine["sigma_x_calibration"][0],
            "sep_r1_5_power_summary": ref["circuits"]["p40_r1_5"]["separation_from_x0_in_sigma"],
            "sep_r1_5_this_script": mine["circuits"]["p40_r1_5"]["separation_from_x0_in_sigma"]}


def markdown(report):
    lines = ["# Fisher : campagne P40 multiplexée contre plan actuel", "",
             f"Créé {report['created_utc']}. Hors ligne ; mêmes hypothèses que le budget P40.", "",
             f"Contrôle (un bloc) : {report['check']}", ""]
    for eta in ETAS:
        lines += [f"## η = {eta}", "",
                  ("| plan | jobs | tirs | σ(x) calib | σ(x) global | sép. r=1/3 | sép. r=1/5 | "
                  "σ_q préd. r=1/5 | écart min. r=1/5 | C2 r=1/3 | C2 r=1/5 |"),
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in report["results"]:
            if r["eta"] != eta:
                continue
            c3, c5 = r["circuits"]["p40_r1_3"], r["circuits"]["p40_r1_5"]
            sx = "/".join(f"{v:.3f}" for v in r["sigma_x_calibration"])
            sg = "/".join(f"{v:.3f}" for v in r["sigma_x_global"])
            lines.append(
                f"| {r['design']} | {r['jobs']} | {r['total_shots']} | {sx} | {sg} | "
                f"{c3['separation_from_x0_in_sigma']:.1f} σ | {c5['separation_from_x0_in_sigma']:.1f} σ"
                f" | {c5['sigma_q_prediction']:.3f} | {c5['min_detectable_deviation_80pct']:.3f} | "
                f"{c3['expected_two_click_events']:.0f} | {c5['expected_two_click_events']:.0f} |")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise FileExistsError(f"Output must be fresh: {args.output}")
    report = {"schema": "pbp.lucy-multiplex-fisher.v1", "created_utc": datetime.now(UTC).isoformat(),
              "assumptions": {"x": X_TRUE, "asymmetry_per_block": ASYM, "dark": DARK,
                              "etas": ETAS, "drift": "not modelled (as in the Fisher budget)"},
              "check": check_against_power_summary(),
              "results": [evaluate(n, d, eta) for eta in ETAS for n, d in DESIGNS.items()],
              "evidence_kind": "local planning calculation", "network_used": False,
              "provenance": c.metadata()}
    args.output.mkdir(parents=True)
    with (args.output / "multiplex-fisher.json").open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True, allow_nan=False, default=float)
    (args.output / "multiplex-fisher.md").write_text(markdown(report))
    print(markdown(report))


if __name__ == "__main__":
    main()
