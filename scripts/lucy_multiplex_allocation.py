"""Optimized shot allocation for the multiplexed P40 campaign (offline, < 1 min, one core).

Model and stage-1 definition as scripts/lucy_multiplex_fisher.py (3 blocks,
x common to all input pairs, drift not modelled). Fisher information is
additive over jobs, so the per-shot information of every ordered job
composition (6 circuits, 216 triples) is computed once; designs are then sums.

Design rules: job 1 is HOM | HOM | HOM (x per input pair, efficiencies); every
job has at least one HOM block (x tracked in every calibration window); r = 0,
1/10 and 1/20 keep at least one block-slot each (consistency checks); identity
is not used (redundant once cross-block coincidences fix the efficiencies).

1. At 7 jobs x 8000 shots: local search minimizing the minimal detectable
   deviation (80 % power, 5 % two-sided) on q(r = 1/5), subject to a
   separation >= 6 sigma from x = 0 at r = 1/3.
2. Smallest number of shots reaching the targets of the recommended
   single-block plan (r = 1/5 at >= 5 sigma from x = 0, minimal detectable
   deviation on q(r = 1/5) <= 0.09) and r = 1/3 at >= 5 sigma, for 4 to 12
   jobs of at most 10 000 shots, with and without a HOM block in every job.

    PYTHONPATH=src python scripts/lucy_multiplex_allocation.py --output <fresh dir>
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lucy_multiplex_fisher as fx

from photonic_balanced_partitioning.hardware import lucy_p40 as c
from photonic_balanced_partitioning.hardware import p40_threshold as m

H, R3, R5, R0, R10, R20 = "hom", "p40_r1_3", "p40_r1_5", "p40_r0", "p40_r1_10", "p40_r1_20"
CHOICES = (H, R3, R5, R0, R10, R20)
CHECKS = (R0, R10, R20)
SEED = 20261204
TARGET_SEP_R5, TARGET_MDD_R5, MIN_SEP_R3, TARGET_SEP_R3 = 5.0, 0.09, 6.0, 5.0
STEP = 1e-6


class Bricks:
    """Per-shot stage-1 information and per-occurrence q data for every triple."""

    def __init__(self, eta):
        self.model = fx.Model(3, "common", eta)
        th = self.model.theta0
        self.info, self.occ = {}, {}
        for triple in itertools.product(CHOICES, repeat=3):
            self.info[triple] = fx.fisher(self.model, [[triple, 1]], True)
            full = self.model.job_law(th, triple, False).reshape(16, 16, 16)
            for b, cid in enumerate(triple):
                if cid not in m.P40_CIRCUITS:
                    continue
                axes = tuple(a for a in range(3) if a != b)
                c2 = float(full.sum(axis=axes)[fx.TWO].sum())

                def q_of(theta, x=None, b=b, cid=cid):
                    law = self.model.block_law(theta, b, cid, x)
                    return float(law[fx.SUCCESS].sum() / law[fx.TWO].sum())
                grad = np.array([(q_of(th + STEP * e) - q_of(th - STEP * e)) / (2 * STEP)
                                 for e in np.eye(len(th))])
                self.occ[(triple, b)] = {"c2": c2, "q": q_of(th), "q0": q_of(th, 0.0),
                                         "grad": grad, "cid": cid}

    def evaluate(self, jobs):
        """jobs: list of (triple, shots). Returns per-circuit metrics and sigma_x."""
        info = sum(shots * self.info[tr] for tr, shots in jobs)
        cov = np.linalg.pinv(info)
        out = {"sigma_x_calibration": float(math.sqrt(cov[0, 0])), "circuits": {}}
        for cid in m.P40_CIRCUITS:
            rows = [(shots, self.occ[(tr, b)]) for tr, shots in jobs for b, x in enumerate(tr)
                    if x == cid]
            if not rows:
                continue
            w = np.array([s * o["c2"] for s, o in rows])
            q = float(np.dot(w, [o["q"] for _, o in rows]) / w.sum())
            q0 = float(np.dot(w, [o["q0"] for _, o in rows]) / w.sum())
            g = np.sum([wi * o["grad"] for wi, (_, o) in zip(w, rows)], axis=0) / w.sum()
            s_meas = math.sqrt(q * (1 - q) / w.sum())
            s_pred = math.sqrt(max(g @ cov @ g, 0.0))
            out["circuits"][cid] = {"slots": len(rows), "expected_two_click_events": float(w.sum()),
                                    "q": q, "q_if_x0": q0, "sigma_q_measurement": s_meas,
                                    "sigma_q_prediction": s_pred,
                                    "separation_from_x0_in_sigma": (q - q0) / s_meas,
                                    "min_detectable_deviation_80pct":
                                        2.8016 * math.hypot(s_meas, s_pred)}
        return out


def valid(design, hom_each_job=True):
    slots = [cid for tr in design for cid in tr]
    return ((not hom_each_job or all(H in tr for tr in design))
            and all(slots.count(k) >= 1 for k in CHECKS)
            and slots.count(R5) >= 1 and slots.count(R3) >= 1)


def score(bricks, design, n_job, hom_each_job=True):
    jobs = [((H, H, H), n_job)] + [(tr, n_job) for tr in design]
    ev = bricks.evaluate(jobs)
    r3, r5 = ev["circuits"].get(R3), ev["circuits"].get(R5)
    if not valid(design, hom_each_job) or r3 is None or r5 is None:
        return math.inf, ev
    penalty = 10.0 * max(0.0, MIN_SEP_R3 - r3["separation_from_x0_in_sigma"])
    return r5["min_detectable_deviation_80pct"] + penalty, ev


def local_search(bricks, start, n_job, rng, rounds=60, hom_each_job=True):
    best = [tuple(tr) for tr in start]
    best_score, best_ev = score(bricks, best, n_job, hom_each_job)
    for _ in range(rounds):
        improved = False
        moves = [(j, b, cid) for j in range(len(best)) for b in range(3) for cid in CHOICES]
        rng.shuffle(moves)
        for j, b, cid in moves:
            if best[j][b] == cid:
                continue
            cand = [list(tr) for tr in best]
            cand[j][b] = cid
            cand = [tuple(tr) for tr in cand]
            s, ev = score(bricks, cand, n_job, hom_each_job)
            if s < best_score - 1e-12:
                best, best_score, best_ev, improved = cand, s, ev, True
        if not improved:
            break
    return best, best_score, best_ev


def balance_blocks(design):
    """Rotate each job so that every P40 circuit visits as many blocks as possible."""
    seen = {cid: set() for cid in CHOICES}
    out = []
    for tr in design:
        best = max(set(itertools.permutations(tr)),
                   key=lambda p: (sum(b not in seen[cid] for b, cid in enumerate(p)), p))
        for b, cid in enumerate(best):
            seen[cid].add(b)
        out.append(best)
    return out


def frugal(bricks, design):
    """Smallest equal job size reaching the recommended-plan targets with this composition."""
    jobs_n = len(design) + 1
    base = bricks.evaluate([((H, H, H), 1000)] + [(tr, 1000) for tr in design])
    r3, r5 = base["circuits"][R3], base["circuits"][R5]
    need = {"separation r=1/5": 1000 * (TARGET_SEP_R5 / r5["separation_from_x0_in_sigma"]) ** 2,
            "MDD r=1/5": 1000 * (r5["min_detectable_deviation_80pct"] / TARGET_MDD_R5) ** 2,
            "separation r=1/3": 1000 * (TARGET_SEP_R3 / r3["separation_from_x0_in_sigma"]) ** 2}
    binding = max(need, key=need.get)
    n_job = int(math.ceil(need[binding] / 100.0) * 100)
    ev = bricks.evaluate([((H, H, H), n_job)] + [(tr, n_job) for tr in design])
    return {"jobs": jobs_n, "shots_per_job": n_job, "total_shots": jobs_n * n_job,
            "binding_target": binding,
            "metrics": ev}


def starts_for(jobs):
    """Valid starting designs with ``jobs`` - 1 mixed jobs."""
    k = jobs - 1
    base = [(H, R5, R3), (H, R5, R0), (H, R10, R20), (H, R5, R5), (H, R5, R3), (H, R3, R5),
            (H, R5, R5)] * 2
    a = base[:k] if k >= 2 else [(H, R5, R3)]
    if k == 2:
        a = [(R5, R3, R0), (R5, R10, R20)]
    b = [(R5, R3, R5)] * max(k - 1, 1)
    b[-1] = (R0, R10, R20) if k > 1 else (R5, R3, R0)
    return [a, b]


def search_frugal(bricks, rng, hom_each_job, job_counts=range(4, 13), max_each=10000):
    """For each job count: optimize the composition, then the smallest equal job size."""
    rows = []
    for jobs in job_counts:
        found = []
        for start in starts_for(jobs):
            for hom in ((True,) if hom_each_job else (False,)):
                d, sc, _ = local_search(bricks, start, 8000, rng, hom_each_job=hom)
                if math.isfinite(sc):
                    found.append((sc, d))
        if not found:
            continue
        design = balance_blocks(min(found)[1])
        fr = frugal(bricks, design)
        rows.append({"jobs": jobs, "design": [list(t) for t in [(H, H, H), *design]],
                     "shots_per_job": fr["shots_per_job"], "total_shots": fr["total_shots"],
                     "within_job_ceiling": fr["shots_per_job"] <= max_each,
                     "binding_target": fr["binding_target"], "metrics": fr["metrics"]})
    feasible = [r for r in rows if r["within_job_ceiling"]]
    return {"by_job_count": rows,
            "best": min(feasible, key=lambda r: r["total_shots"]) if feasible else None}


def run(eta):
    bricks = Bricks(eta)
    rng = np.random.default_rng(SEED)
    ref_design = [tr for tr, _ in fx.DESIGNS["multiplex3_no_identity"]["jobs"][1:]]
    ref = bricks.evaluate([((H, H, H), 8000)] + [(tr, 8000) for tr in ref_design])
    starts = [ref_design, [(H, R5, R3)] * 3 + [(H, R5, R0), (H, R10, R20), (H, R5, R5)]]
    results = [local_search(bricks, s, 8000, rng) for s in starts]
    design, _best_score, ev = min(results, key=lambda r: r[1])
    design = balance_blocks(design)
    ev = bricks.evaluate([((H, H, H), 8000)] + [(tr, 8000) for tr in design])
    slots = [cid for tr in design for cid in tr] + [H, H, H]
    return {"eta": eta,
            "reference_fisher_design_7x8000": {"jobs": [[list(t), 8000] for t in
                                                        [(H, H, H), *ref_design]],
                                               "metrics": ref},
            "optimized_7x8000": {"jobs": [[list(t), 8000] for t in [(H, H, H), *design]],
                                 "block_slots": {k: slots.count(k) for k in CHOICES},
                                 "metrics": ev},
            "frugal_same_targets_as_recommended": frugal(bricks, design),
            "frugal_search_hom_each_job": search_frugal(bricks, rng, True),
            "frugal_search_free": search_frugal(bricks, rng, False),
            "single_block_recommended": {
                "jobs": 20, "total_shots": 56000,
                "metrics": fx.evaluate("single", fx.DESIGNS["single_block_recommended"], eta)}}


def _row(name, jobs, shots, ev):
    r3, r5 = ev["circuits"]["p40_r1_3"], ev["circuits"]["p40_r1_5"]
    return (f"| {name} | {jobs} | {shots} | {ev['sigma_x_calibration'][0] if isinstance(ev['sigma_x_calibration'], list) else ev['sigma_x_calibration']:.3f} | "
            f"{r3['separation_from_x0_in_sigma']:.1f} σ | {r5['separation_from_x0_in_sigma']:.1f} σ | "
            f"{r5['min_detectable_deviation_80pct']:.3f} | {r3['expected_two_click_events']:.0f} | "
            f"{r5['expected_two_click_events']:.0f} |")


def markdown(report):
    lines = ["# Répartition optimisée des tirs — campagne P40 multiplexée", "",
             f"Créé {report['created_utc']}. Hors ligne ; x commun, dérive non modélisée.", ""]
    for res in report["results"]:
        lines += [f"## η = {res['eta']}", "",
                  ("| plan | jobs | tirs | σ(x) calib | sép. r=1/3 | sép. r=1/5 | écart min. r=1/5 | "
                  "C2 r=1/3 | C2 r=1/5 |"), "|---|---|---|---|---|---|---|---|---|"]
        sb = res["single_block_recommended"]
        lines.append(_row("plan simple recommandé", 20, 56000, sb["metrics"]))
        lines.append(_row("multiplexé (Fisher du 4/12)", 7, 56000,
                          res["reference_fisher_design_7x8000"]["metrics"]))
        lines.append(_row("multiplexé optimisé", 7, 56000, res["optimized_7x8000"]["metrics"]))
        fr = res["frugal_same_targets_as_recommended"]
        lines.append(_row(f"multiplexé optimisé, minimal ({fr['binding_target']})", fr["jobs"],
                          fr["total_shots"], fr["metrics"]))
        for key, label in (("frugal_search_hom_each_job", "minimal, HOM dans chaque job"),
                           ("frugal_search_free", "minimal, sans contrainte HOM par job")):
            best = res[key]["best"]
            if best:
                lines.append(_row(f"{label} ({best['binding_target']})", best["jobs"],
                                  best["total_shots"], best["metrics"]))
        lines += [""]
        for key, label in (("frugal_search_hom_each_job", "HOM dans chaque job"),
                           ("frugal_search_free", "sans contrainte HOM par job")):
            lines.append(f"Tirs minimaux par nombre de jobs ({label}) : " + ", ".join(
                f"{r['jobs']} jobs → {r['total_shots']}"
                + ("" if r["within_job_ceiling"] else " (> 10 000/job)")
                for r in res[key]["by_job_count"]))
            if res[key]["best"]:
                lines.append("  Composition retenue : " + " ; ".join(
                    " | ".join(t) for t in res[key]["best"]["design"]))
        lines += ["", "Jobs optimisés à 7 × 8 000 (blocs A | B | C) : "
                  + " ; ".join(" | ".join(t) for t, _ in res["optimized_7x8000"]["jobs"]), ""]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.output.exists():
        raise FileExistsError(f"Output must be fresh: {args.output}")
    report = {"schema": "pbp.lucy-multiplex-allocation.v1",
              "created_utc": datetime.now(UTC).isoformat(), "seed": SEED,
              "targets": {"separation_r1_5": TARGET_SEP_R5, "mdd_r1_5": TARGET_MDD_R5,
                          "min_separation_r1_3": MIN_SEP_R3},
              "rules": ["job 1 = HOM|HOM|HOM", "HOM in every job", "r0, r1/10, r1/20 >= 1 slot",
                        "no identity", "x common", "drift not modelled"],
              "results": [run(eta) for eta in fx.ETAS],
              "evidence_kind": "local planning calculation", "network_used": False,
              "provenance": c.metadata()}
    args.output.mkdir(parents=True)
    with (args.output / "multiplex-allocation.json").open("x") as fh:
        json.dump(report, fh, indent=2, sort_keys=True, allow_nan=False, default=float)
    (args.output / "multiplex-allocation.md").write_text(markdown(report))
    print(markdown(report))


if __name__ == "__main__":
    main()
