"""Systematics of the pre-registered Lucy/TGCC P40 analysis (offline, no network).

1. Asymptotic bias ("Asimov" data = expected counts, no shot noise) of the
   pre-registered analysis (noise photons fixed to 0) when the truth has
   * multiphoton noise photons (g2): eps per input in {0.005, 0.01, 0.02},
     eps = g2/2 at unit brightness, so the declared g2 = 1.9-2.2 % gives
     eps <= 0.011;
   * detector dead time / saturation: circuit-dependent efficiency loss
     d_i -> d_i (1 - D n_i), n_i = mean photon number reaching mode i
     (1 for modes 0, 1 in identity/HOM, ~0.5 in P40), D in {0.01, 0.03, 0.1}.
   Each bias on q_r is expressed in units of the measurement sigma of q_r.
   The sensitivity analysis (noise fixed to the true eps) is checked to remove
   the g2 bias.
2. Monte Carlo of the full analysis *with* the parametric bootstrap, to check
   that z has unit spread once prediction uncertainty is included.

    PYTHONPATH=src python scripts/lucy_p40_systematics.py --output <fresh> \
        [--mc 100 --boot 100 --workers 8]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lucy_p40_budget as budget

from photonic_balanced_partitioning.hardware import lucy_p40 as c
from photonic_balanced_partitioning.hardware import p40_threshold as m

SEED = 20261202
ETA = 0.0282
EPS_VALUES = (0.005, 0.01, 0.02)
DEAD_VALUES = (0.01, 0.03, 0.1)
KEY = "success_fraction_given_two_clicks"


class DeadTimeTruth(m.Params):
    """Truth whose efficiencies drop with the mean photon flux of each mode."""

    def __init__(self, base, dead):
        super().__init__(base.x, base.d, base.tau_ratio, base.dark, base.block_scale,
                         base.noise)
        self.dead = dead

    def law(self, circuit_id, block=None, x=None):
        u = m.logical_unitary(circuit_id)
        flux = np.abs(u[:, 0]) ** 2 + np.abs(u[:, 1]) ** 2
        d = self.efficiencies(block) * (1 - self.dead * flux)
        return m.click_law(u, self.x if x is None else x, self.tau, d, self.dark, self.noise)


def truth_params(level, *, noise=(0.0, 0.0)):
    blocks = budget.LEVELS[level]
    drift = {f"B{b}": 0.9 ** (b - 1) for b in range(1, len(blocks) + 1)}
    return m.scenario(eta=ETA, x=budget.X_TRUE, asymmetry=budget.ASYMMETRY, dark=budget.DARK,
                      block_scale=drift, noise=noise)


def asimov(level, truth):
    data = []
    for b, block in enumerate(budget.LEVELS[level], start=1):
        for job in block:
            law = m.conditional(truth.law(job["circuit_id"], f"B{b}"))
            data.append({"circuit_id": job["circuit_id"], "block": f"B{b}",
                         "counts": job["max_shots"] * law})
    return data


def bias_case(level, truth, analysis_noise=(0.0, 0.0)):
    """Fit stage 1 on expected counts; compare predicted with true observables."""
    data = asimov(level, truth)
    cal, info = m.fit(data, use=m.stage1_use, noise=analysis_noise)
    pred = m.predict_campaign(cal, data)
    true = m.predict_campaign(truth, data)
    rows = {}
    for cid in m.P40_CIRCUITS:
        c2 = sum(it["counts"][[m.NONEMPTY.index(k) for k in m.PAIRS]].sum()
                 for it in data if it["circuit_id"] == cid)
        q_true, q_pred = true[cid][KEY], pred[cid][KEY]
        sigma = np.sqrt(q_true * (1 - q_true) / c2) if c2 else None
        rows[cid] = {"q_true": q_true, "q_predicted": q_pred, "bias": q_pred - q_true,
                     "expected_two_click_events": float(c2), "sigma_q_measurement": sigma,
                     "bias_in_sigma": (q_pred - q_true) / sigma if sigma else None,
                     "coincidence_ratio_true": true[cid].get("coincidence_ratio_to_r0"),
                     "coincidence_ratio_predicted": pred[cid].get("coincidence_ratio_to_r0")}
    return {"x_hom_fitted": cal.x, "x_true": truth.x, "fit_converged": info["converged"],
            "analysis_noise_fixed": list(analysis_noise), "circuits": rows}


def asymptotic(levels=("minimal", "recommended")):
    out = {}
    for level in levels:
        res = {"reference_no_systematic": bias_case(level, truth_params(level))}
        for eps in EPS_VALUES:
            truth = truth_params(level, noise=(eps, eps))
            res[f"g2_eps={eps}"] = bias_case(level, truth)
            res[f"g2_eps={eps}_sensitivity_analysis"] = bias_case(level, truth, (eps, eps))
        for dead in DEAD_VALUES:
            res[f"dead_time_D={dead}"] = bias_case(level, DeadTimeTruth(truth_params(level), dead))
        out[level] = res
    return out


def _one_replicate(args):
    level, eps, boot, seed = args
    rng = np.random.default_rng(seed)
    truth = truth_params(level, noise=(eps, eps))
    data = budget._campaign(budget.LEVELS[level], truth, rng)
    a = m.analyze_campaign(data, bootstrap=boot, seed=seed + 1, global_fit=False)
    per = a["per_circuit"]
    return {"x": a["stage1_calibration"]["params"]["x"],
            "z": {cid: per[cid]["comparison"]["z_success_fraction"]
                  for cid in m.P40_CIRCUITS if "comparison" in per[cid]},
            "global_p": a["global_success_fraction_test"]["p_value"],
            "llr_x0": a["x_from_p40_only_profile"]["llr_x0"]}


def monte_carlo(reps, boot, workers, cases=(("recommended", 0.0), ("minimal", 0.0),
                                            ("recommended", 0.01))):
    out = {}
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    for n, (level, eps) in enumerate(cases):
        started = time.time()
        jobs = [(level, eps, boot, SEED + 1000 * n + 7 * r) for r in range(reps)]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            res = list(pool.map(_one_replicate, jobs))
        z = {cid: np.array([r["z"].get(cid) for r in res], float) for cid in m.P40_CIRCUITS}
        out[f"{level}_eps={eps}"] = {
            "level": level, "truth_noise_eps": eps, "replicates": reps,
            "bootstrap_replicates": boot,
            "x_hom_mean_sd": [float(np.mean([r["x"] for r in res])),
                              float(np.std([r["x"] for r in res]))],
            "z_mean_sd": {cid: [float(np.nanmean(v)), float(np.nanstd(v))]
                          for cid, v in z.items()},
            "fraction_abs_z_above_1.96": {cid: float(np.nanmean(np.abs(v) > 1.96))
                                          for cid, v in z.items()},
            "fraction_global_p_below_0.05": float(np.mean(
                [r["global_p"] < 0.05 for r in res if r["global_p"] is not None])),
            "fraction_x0_rejected": float(np.mean([r["llr_x0"] > 1.920729 for r in res])),
            "wall_seconds": time.time() - started,
            "seeds": [j[3] for j in jobs]}
    return out


def markdown(report):
    lines = ["# Systématiques P40 — sortie de scripts/lucy_p40_systematics.py", "",
             (f"Créé {report['created_utc']}, η = {ETA}, x = {budget.X_TRUE}, "
             f"asymétrie {budget.ASYMMETRY}, dérive 0,9 par bloc. Données attendues "
             "(sans bruit de tir) ; biais en unités de σ_mes(q)."), ""]
    for level, res in report["asymptotic"].items():
        lines += [f"## Biais asymptotiques — niveau {level}", "",
                  ("| cas | x_HOM ajusté | biais q r=1/3 (σ) | biais q r=1/5 (σ) | "
                  "biais q r=1/10 (σ) | biais q r=0 |"), "|---|---|---|---|---|---|"]
        for name, case in res.items():
            cc = case["circuits"]
            cell = lambda cid, cc=cc: (
                f"{cc[cid]['bias']:+.4f} ({cc[cid]['bias_in_sigma']:+.2f})"
                if cc[cid]["bias_in_sigma"] is not None else "--")
            lines.append(f"| {name} | {case['x_hom_fitted']:.4f} | {cell('p40_r1_3')} | "
                         f"{cell('p40_r1_5')} | {cell('p40_r1_10')} | "
                         f"{cc['p40_r0']['bias']:+.4f} |")
        lines.append("")
    if report.get("monte_carlo"):
        lines += ["## Monte-Carlo avec bootstrap", "",
                  ("| cas | réplicats × bootstrap | σ(x̂) | z r=1/3 moy, sd | z r=1/5 moy, sd | "
                  "P(\\|z\\|>1,96) r=1/3 | P(\\|z\\|>1,96) r=1/5 | P(global p<0,05) |"),
                  "|---|---|---|---|---|---|---|---|"]
        for name, r in report["monte_carlo"].items():
            z3, z5 = r["z_mean_sd"]["p40_r1_3"], r["z_mean_sd"]["p40_r1_5"]
            fz = r["fraction_abs_z_above_1.96"]
            lines.append(
                f"| {name} | {r['replicates']} × {r['bootstrap_replicates']} | "
                f"{r['x_hom_mean_sd'][1]:.3f} | {z3[0]:+.2f}, {z3[1]:.2f} | "
                f"{z5[0]:+.2f}, {z5[1]:.2f} | {fz['p40_r1_3']:.2f} | {fz['p40_r1_5']:.2f} | "
                f"{r['fraction_global_p_below_0.05']:.2f} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mc", type=int, default=0, help="Monte Carlo replicates per case")
    parser.add_argument("--boot", type=int, default=100, help="bootstrap replicates per analysis")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise FileExistsError(f"Output must be fresh: {args.output}")
    args.output.mkdir(parents=True)
    report = {"schema": "pbp.lucy-p40-systematics.v1",
              "created_utc": datetime.now(UTC).isoformat(), "seed": SEED,
              "assumptions": {"eta": ETA, "x_true": budget.X_TRUE,
                              "asymmetry": budget.ASYMMETRY, "dark": budget.DARK,
                              "eps_values": EPS_VALUES, "dead_values": DEAD_VALUES,
                              "noise_photon": "fully distinguishable from both signal photons",
                              "dead_time": "d_i (1 - D n_i), n_i mean photon number in mode i"},
              "asymptotic": asymptotic(),
              "monte_carlo": monte_carlo(args.mc, args.boot, args.workers) if args.mc else None,
              "evidence_kind": "local_synthetic", "network_used": False,
              "provenance": c.metadata()}
    with (args.output / "systematics.json").open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True, allow_nan=False, default=float)
    (args.output / "systematics.md").write_text(markdown(report))
    print(markdown(report))
    return report


if __name__ == "__main__":
    main()
