"""Justified shot budget for the Lucy/TGCC P40 campaign (offline, no network).

Asymptotic (Fisher) precision of the pre-registered analysis for each level and
transmittance scenario, plus an optional Monte Carlo validation that runs the
actual analysis on synthetic campaigns (consistent truth, and a truth where the
P40 interferometer sees a lower overlap than HOM).

    PYTHONPATH=src python scripts/lucy_p40_budget.py --output results/qpu/<fresh> [--mc 100]
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from photonic_balanced_partitioning.hardware import lucy_p40 as c
from photonic_balanced_partitioning.hardware import p40_threshold as m

ETAS = (0.0282, 0.0225, 0.0125)  # provider-declared transmittance on 2026-11-30
X_TRUE = 0.88                    # declared HOM 89.7-91.6 %, pilot V = 0.86
ASYMMETRY = (1.0, 1.13, 1.0, 1.0)  # mode 1 / mode 0 single-click ratio of the pilot
DARK = 1e-5                      # 2 stray clicks in mode 2 over 1000 HOM shots, order of magnitude
SEED = 20261201
# Observed on 2026-11-30 (qlmaas JobInfo): execution 14 s (SJob105058) and 400 s
# (SJob105078) for 1000 shots; waits before execution 29 min and 13 min.
EXEC_SECONDS_PER_1000 = (14, 400)
WAIT_MINUTES_PER_JOB = (13, 29)


def allocation(blocks):
    alloc = {}
    for block in blocks:
        for job in block:
            alloc[job["circuit_id"]] = alloc.get(job["circuit_id"], 0) + job["max_shots"]
    return alloc


LEVELS = {"naive_5x1000_plus_calibration": [[
    {"circuit_id": cid, "max_shots": 1000} for cid in c.CIRCUITS]], **c.LEVELS}


def base(eta):
    return m.scenario(eta=eta, x=X_TRUE, asymmetry=ASYMMETRY, dark=DARK)


def asymptotic():
    out = {}
    for name, blocks in LEVELS.items():
        alloc = allocation(blocks)
        jobs = sum(len(b) for b in blocks)
        shots = sum(alloc.values())
        out[name] = {"jobs": jobs, "shots": shots, "allocation": alloc,
                     "time_estimate": {
                         "execution_minutes": [shots / 1000 * s / 60
                                               for s in EXEC_SECONDS_PER_1000],
                         "queue_and_calibration_wait_hours": [
                             jobs * w / 60 for w in WAIT_MINUTES_PER_JOB],
                         "basis": "two pilot jobs only; TGCC accounting unit not known"},
                     "scenarios": {f"eta={eta}": m.power_summary(base(eta), alloc)
                                   for eta in ETAS}}
    return out


def _campaign(blocks, truth, rng, x_p40=None):
    data = []
    for b, block in enumerate(blocks, start=1):
        for job in block:
            cid = job["circuit_id"]
            x = x_p40 if (x_p40 is not None and cid in m.P40_CIRCUITS) else None
            law = m.conditional(truth.law(cid, f"B{b}", x=x))
            data.append({"circuit_id": cid, "block": f"B{b}",
                         "counts": rng.multinomial(job["max_shots"], law).astype(float)})
    return data


def monte_carlo(reps, levels=("minimal", "recommended"), eta=0.0282, shifted_x=0.70):
    rng = np.random.default_rng(SEED)
    out = {}
    for name in levels:
        blocks = LEVELS[name]
        drift = {f"B{b}": 0.9 ** (b - 1) for b in range(1, len(blocks) + 1)}
        truth = m.scenario(eta=eta, x=X_TRUE, asymmetry=ASYMMETRY, dark=DARK,
                           block_scale=drift)
        res = {}
        for label, x_p40 in (("consistent", None), (f"p40_overlap_{shifted_x}", shifted_x)):
            xs, z13, z15, glob_p, llr0 = [], [], [], [], []
            started = time.process_time()
            for _ in range(reps):
                a = m.analyze_campaign(_campaign(blocks, truth, rng, x_p40), bootstrap=0,
                                       global_fit=False)
                xs.append(a["stage1_calibration"]["params"]["x"])
                per = a["per_circuit"]
                z13.append(per["p40_r1_3"]["comparison"]["z_success_fraction"])
                z15.append(per["p40_r1_5"]["comparison"]["z_success_fraction"])
                glob_p.append(a["global_success_fraction_test"]["p_value"])
                llr0.append(a["x_from_p40_only_profile"]["llr_x0"])
            z13, z15 = np.array(z13, float), np.array(z15, float)
            res[label] = {
                "replicates": reps, "x_true_hom": X_TRUE, "x_true_p40": x_p40 or X_TRUE,
                "x_calibration_mean": float(np.mean(xs)), "x_calibration_sd": float(np.std(xs)),
                "z_r1_3_mean_sd": [float(np.mean(z13)), float(np.std(z13))],
                "z_r1_5_mean_sd": [float(np.mean(z15)), float(np.std(z15))],
                "fraction_global_p_below_0.05": float(np.mean(np.array(glob_p) < 0.05)),
                "fraction_abs_z_r1_3_above_1.96": float(np.mean(abs(z13) > 1.96)),
                "fraction_abs_z_r1_5_above_1.96": float(np.mean(abs(z15) > 1.96)),
                "fraction_x0_rejected_llr_above_1.92": float(np.mean(np.array(llr0) > 1.920729)),
                "cpu_seconds": time.process_time() - started,
                "note": "bootstrap off: z uses measurement variance only; block drift 0.9"}
        out[name] = res
    return {"eta": eta, "seed": SEED, "levels": out}


def markdown(report):
    lines = ["# Budget P40 — sortie de scripts/lucy_p40_budget.py", "",
             (f"Créé {report['created_utc']}. Hypothèses : x = {X_TRUE}, "
             f"asymétrie {ASYMMETRY}, dark {DARK}, transmittances déclarées {ETAS}."), ""]
    for name, lvl in report["asymptotic"].items():
        lines += [f"## {name} — {lvl['shots']} tirs, {lvl['jobs']} jobs", "",
                  ("| η | σ_x calib | σ_x P40 seul | σ_x global | C2 r=1/3 | sép. r=1/3 | "
                  "C2 r=1/5 | sép. r=1/5 | écart min. détectable r=1/5 |"),
                  "|---|---|---|---|---|---|---|---|---|"]
        for sc, s in lvl["scenarios"].items():
            r3, r5 = s["circuits"].get("p40_r1_3", {}), s["circuits"].get("p40_r1_5", {})
            f = lambda v, d=3: "--" if v is None else f"{v:.{d}f}"
            lines.append(
                f"| {sc} | {f(s['sigma_x_calibration_stage'])} | "
                f"{f(s['sigma_x_p40_only_nuisances_fixed'])} | {f(s['sigma_x_global'])} | "
                f"{f(r3.get('expected_two_click_events'), 0)} | "
                f"{f(r3.get('separation_from_x0_in_sigma'), 1)} σ | "
                f"{f(r5.get('expected_two_click_events'), 0)} | "
                f"{f(r5.get('separation_from_x0_in_sigma'), 1)} σ | "
                f"{f(r5.get('min_detectable_deviation_80pct'))} |")
        t = lvl["time_estimate"]
        lines += ["", (f"Temps d'exécution estimé : {t['execution_minutes'][0]:.0f}–"
                      f"{t['execution_minutes'][1]:.0f} min ; attentes : "
                      f"{t['queue_and_calibration_wait_hours'][0]:.1f}–"
                      f"{t['queue_and_calibration_wait_hours'][1]:.1f} h (deux jobs observés)."),
                  ""]
    if report.get("monte_carlo"):
        lines += ["## Validation Monte-Carlo (η = 2,82 %)", "",
                  ("| niveau | vérité | σ(x̂) | z r=1/3 (moy, sd) | P(\\|z\\|>1,96) r=1/3 | "
                  "P(\\|z\\|>1,96) r=1/5 | P(test global p<0,05) |"), "|---|---|---|---|---|---|---|"]
        for name, res in report["monte_carlo"]["levels"].items():
            for label, r in res.items():
                lines.append(
                    f"| {name} | {label} | {r['x_calibration_sd']:.3f} | "
                    f"{r['z_r1_3_mean_sd'][0]:.2f}, {r['z_r1_3_mean_sd'][1]:.2f} | "
                    f"{r['fraction_abs_z_r1_3_above_1.96']:.2f} | "
                    f"{r['fraction_abs_z_r1_5_above_1.96']:.2f} | "
                    f"{r['fraction_global_p_below_0.05']:.2f} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mc", type=int, default=0, help="Monte Carlo replicates per case")
    args = parser.parse_args(argv)
    if args.output.exists():
        raise FileExistsError(f"Output must be fresh: {args.output}")
    report = {"schema": "pbp.lucy-p40-budget.v1",
              "created_utc": datetime.now(UTC).isoformat(),
              "assumptions": {"x_true": X_TRUE, "asymmetry": ASYMMETRY, "dark": DARK,
                              "etas_declared": ETAS, "model": list(m.MODEL_ASSUMPTIONS)},
              "asymptotic": asymptotic(),
              "monte_carlo": monte_carlo(args.mc) if args.mc else None,
              "network_used": False, "provenance": c.metadata()}
    args.output.mkdir(parents=True)
    with (args.output / "budget.json").open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True, allow_nan=False, default=float)
    (args.output / "budget.md").write_text(markdown(report))
    print(markdown(report))
    return report


if __name__ == "__main__":
    main()

