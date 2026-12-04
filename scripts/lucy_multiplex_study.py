"""Multiplexed Lucy/TGCC jobs: model check on SJob105597 and per-shot accounting.

Offline, seconds on one core, no network.

1. Fit the multiplexed threshold model (product of independent 4-mode blocks,
   conditioned on a nonempty event) to the 8-mode mini-test SJob105597
   (identity on modes 0,2; HOM on modes 5,7): per-mode efficiencies and the HOM
   overlap x. Compare expected and observed counts per pattern class.
2. Per-shot accounting for B blocks of 2 photons (B = 1, 2, 3, 6): fraction of
   provider events that carry a two-click event inside a block, between blocks,
   or three clicks or more. Shows whether multiplexing changes the shot budget.

    PYTHONPATH=src python scripts/lucy_multiplex_study.py --output <fresh dir>
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.stats import chi2

from photonic_balanced_partitioning.hardware import lucy_p40 as c
from photonic_balanced_partitioning.hardware import p40_threshold as m

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "qpu/tgcc/acquisitions/05-multiplex-mini-repeat-SJob105597.json"
SQ = 1 / math.sqrt(2)
# Block isometries (columns = the two occupied inputs, rows = the 4 block modes).
U_IDENTITY_0_2 = np.array([[1, 0], [0, 0], [0, 1], [0, 0]], complex)        # inputs 0, 2
U_HOM_1_3 = np.array([[0, 0], [SQ, SQ], [0, 0], [SQ, -SQ]], complex)        # inputs 5, 7
UNUSED = 0.5   # efficiency of a mode that no amplitude reaches (irrelevant)


def mini_law(params):
    d0, d2, d5, d7, x = params
    a = m.click_law(U_IDENTITY_0_2, 0.0, d=(d0, UNUSED, d2, UNUSED))
    b = m.click_law(U_HOM_1_3, x, d=(UNUSED, d5, UNUSED, d7))
    return m.conditional(m.multiplex_law([a, b]))


def mini_counts():
    record = json.loads(RECORD.read_text())
    counts = np.zeros(255)
    for pattern, n in record["threshold_counts"].items():
        counts[int(pattern, 2) - 1] += n
    return record, counts


def nll(params, counts):
    return -float(np.dot(counts, np.log(np.maximum(mini_law(params), 1e-300))))


def fit_mini():
    record, counts = mini_counts()
    def objective(theta):
        return nll([*np.exp(theta[:4]), theta[4]], counts)
    theta0 = [math.log(0.03)] * 4 + [0.8]
    bounds = [(math.log(1e-4), 0.0)] * 4 + [(0.0, 1.0)]
    res = minimize(objective, theta0, method="L-BFGS-B", bounds=bounds,
                   options={"ftol": 1e-14, "gtol": 1e-10})
    params = [*np.exp(res.x[:4]), res.x[4]]
    best = nll(params, counts)
    def profile(x):
        r = minimize(lambda t: nll([*np.exp(t), x], counts), res.x[:4], method="L-BFGS-B",
                     bounds=bounds[:4], options={"ftol": 1e-14})
        return r.fun - best
    grid = np.linspace(0, 1, 101)
    prof = np.array([profile(x) for x in grid])
    inside = grid[prof <= 1.920729]
    expected = mini_law(params) * counts.sum()
    classes = {
        "singles identity (0, 2)": ["10000000", "00100000"],
        "singles HOM (5, 7)": ["00000100", "00000001"],
        "two-click identity 0+2": ["10100000"],
        "two-click HOM 5+7": ["00000101"],
        "two-click cross-block": ["10000100", "10000001", "00100100", "00100001"],
    }
    rows = {}
    for name, pats in classes.items():
        idx = [int(p, 2) - 1 for p in pats]
        rows[name] = {"observed": int(counts[idx].sum()), "expected": float(expected[idx].sum())}
    used = [i for i in range(255) if expected[i] > 1e-9]
    other = float(expected.sum() - sum(r["expected"] for r in rows.values()))
    rows["other patterns (3+ clicks, bunched HOM unseen as 2)"] = {
        "observed": int(counts.sum() - sum(r["observed"] for r in rows.values())),
        "expected": other}
    g = 2 * sum(o * math.log(o / e) for o, e in ((counts[i], expected[i]) for i in used) if o > 0)
    dof = len([r for r in rows.values() if r["expected"] > 0.5]) - 1 - 5
    return {"job": record["job_id"], "params": {"d0": params[0], "d2": params[1],
                                                 "d5": params[2], "d7": params[3],
                                                 "x_hom": params[4]},
            "x_profile_95": [float(inside.min()), float(inside.max())],
            "llr_x0": float(profile(0.0)), "classes": rows,
            "g_statistic_classes": {"G": g, "dof_approx": dof,
                                    "p_value": float(chi2.sf(g, dof)) if dof > 0 else None},
            "declared": record["provider_declared_at_submission"],
            "converged": bool(res.success)}


def accounting(eta=0.0309, blocks=(1, 2, 3, 6)):
    """Fractions of provider events for B identical blocks of 2 photons (identity circuit)."""
    law = m.scenario(eta=eta, asymmetry=(1, 1, 1, 1)).law("identity")
    pop = np.array([(i).bit_count() for i in range(16)])
    v, s, t = law[0], law[pop == 1].sum(), law[pop == 2].sum()
    out = {}
    for b in blocks:
        nonempty = 1 - v ** b
        per_block_two = t / nonempty                     # block shows 2 clicks (any others)
        cross_only = math.comb(b, 2) * s * s * v ** (b - 2) / nonempty if b > 1 else 0.0
        intra_only = b * t * v ** (b - 1) / nonempty
        out[str(b)] = {"photons": 2 * b, "modes": 4 * b,
                       "nonempty_per_pulse_relative_to_B1": nonempty / (1 - v),
                       "two_click_in_a_given_block_per_event": per_block_two,
                       "two_click_in_any_block_per_event_sum": b * per_block_two,
                       "exactly_two_clicks_both_in_one_block": intra_only,
                       "exactly_two_clicks_in_two_blocks": cross_only,
                       "three_or_more_clicks": max(0.0, 1 - (b * s * v ** (b - 1) / nonempty)
                                                   - intra_only - cross_only)}
    return {"eta": eta, "circuit": "identity in every block, uniform efficiency",
            "blocks": out}


def markdown(report):
    f = report["mini_fit"]
    lines = ["# Étude du multiplexage — sortie de scripts/lucy_multiplex_study.py", "",
             f"Créé {report['created_utc']}. Hors ligne.", "",
             f"## Ajustement sur {f['job']} (identity 0,2 + HOM 5,7)", "",
             "| classe | observé | attendu |", "|---|---|---|"]
    for name, r in f["classes"].items():
        lines.append(f"| {name} | {r['observed']} | {r['expected']:.1f} |")
    p = f["params"]
    lines += ["", (f"Efficacités ajustées : d0 = {p['d0']:.4f}, d2 = {p['d2']:.4f}, "
                   f"d5 = {p['d5']:.4f}, d7 = {p['d7']:.4f} ; x_HOM = {p['x_hom']:.2f}, "
                   f"IC 95 % (profil) [{f['x_profile_95'][0]:.2f}, {f['x_profile_95'][1]:.2f}], "
                   f"LLR(x = 0) = {f['llr_x0']:.2f}. Déclaré : {f['declared']}."), "",
              ("## Bilan par événement fournisseur (identity partout, η = "
              f"{report['accounting']['eta']})"), "",
              ("| blocs B | photons | événements / impulsion (× B=1) | 2 clics dans un bloc donné "
              "| somme sur les blocs | 2 clics entre blocs | ≥ 3 clics |"),
              "|---|---|---|---|---|---|---|"]
    for b, r in report["accounting"]["blocks"].items():
        lines.append(f"| {b} | {r['photons']} | {r['nonempty_per_pulse_relative_to_B1']:.2f} | "
                     f"{r['two_click_in_a_given_block_per_event']:.4f} | "
                     f"{r['two_click_in_any_block_per_event_sum']:.4f} | "
                     f"{r['exactly_two_clicks_in_two_blocks']:.4f} | "
                     f"{r['three_or_more_clicks']:.5f} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise FileExistsError(f"Output must be fresh: {args.output}")
    report = {"schema": "pbp.lucy-multiplex-study.v1", "created_utc": datetime.now(UTC).isoformat(),
              "mini_fit": fit_mini(), "accounting": accounting(),
              "evidence_kind": "analysis of SJob105597 counts + local model", "network_used": False,
              "provenance": c.metadata()}
    args.output.mkdir(parents=True)
    with (args.output / "multiplex-study.json").open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True, allow_nan=False, default=float)
    (args.output / "multiplex-study.md").write_text(markdown(report))
    print(markdown(report))


if __name__ == "__main__":
    main()
