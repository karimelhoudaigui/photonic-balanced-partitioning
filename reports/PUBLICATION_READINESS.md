# Publication readiness — 24 November 2026

**Update, 2 December 2026.** The revised English manuscript includes the three TGCC threshold acquisitions and explains the limits of their nonempty-event denominators and calibration changes. The prepared P40 protocol has been checked locally and its hardware acquisition is pending. The assessment below records the 24 November manuscript and its validation. [Current manuscript](../paper/main.pdf) · [Reproducibility supplement](../paper/appendices/reproducibility.tex)

**A coherent, internally checked research draft is delivered. Submission readiness is not certified.** The original optimization-benefit goal remains open.

Primary thesis: density-qualified replacement of the full photonic output law by independent particles, with explicit resource accounting. The manuscript contains the exact bound/proof and its limitations, a source-selection theorem under loss, the full negative E05b comparison, physical noise assumptions and a prospective QPU pilot.

| Requirement | Current status | Evidence / limit |
| --- | --- | --- |
| Precise mathematical model and definitions | PASS within stated scope | Full Fock law, repeated-row factorials, distinct inputs, collisions/pairs, row-intensity floor, absolute TV and all loss denominators explicit |
| P33 exact certificate | Internally checked | Complete proof; earlier independently reviewed exact statement; fresh mathematical reconstruction of rewritten source. Fixed c and the small-root branch are essential |
| P37 resource theorem | Internally checked | Complete finite/source/root/asymptotic proof plus prior independent review and exact finite comparisons; known Haar law acknowledged |
| Correct primary numerical tables | PASS | All756 E05b runs reconstructed; exact selected probabilities and heldout sample rates distinct; seven arms and penalty settings retained |
| Fairness of advantage claims | No advantage claimed | No matched wall-clock speedup, graph-population inference or unrecorded first-shot curve; every run already finds an optimum during training |
| Noise/physical scenarios | PASS for bounded model | Pure internal-state Gram, loss sectors/vacuum, Perceval controls;45 P40 local predictions. No calibrated device parameters |
| Archive preservation | PASS |602 pre-existing experiment/result/theory/research files match the initial snapshot, with zero missing or changed files |
| Clean environment | PASS | New Python3.11.15 venv resolves all37 pinned dependencies, pip check and484 release tests pass |
| Figure/table integrity | PASS | Single publication manifest, input/generator/output SHA checks, deterministic PDFs and corruption tests |
| PDF / citations / layout | PASS |16 pages,14 cited bibliography keys, no undefined references or significant overfull boxes. Tectonic0.16.9, PDF inspected |
| Critical source reviews | Repairs completed | Three actual agent-reader perspectives;11 raw findings reduce to7 distinct local repairs. Prior involvement/self-authorship disclosed. Final v3 local corrections confirmed |
| Whole-paper final synthesis | Complete internal self-review | Source SHA98bf647e4f180cd2a1628106f5c621fa5d02ceebf33036317fb8e5cec4e27b7e; unchanged proof reuse and refreshed notation/claims/exposition disclosed |
| Complete originality/significance | OPEN, material submission limitation | N1/cycle/rounding/impurity/low-rank ingredients known. Bounded source checks do not establish novelty of the full composition |
| External scientific review | NOT OBTAINED | Agent reports are not human peer review or an uninvolved external literature assessment |
| Author metadata / venue | PENDING | No invented author list, affiliation, coauthor or external submission |
| QPU results | ABSENT | Offline preparation works; actual backend/compiler/detector/calibration and execution authorization remain unverified |
| Remote CI | Configuration supplied, not executed here | Local commands/checks ran; no remote pipeline success is asserted |

## What is scientifically supported

The exact P33 implication is defensible under its hypotheses; its balanced sharpness family and low-collision counterexample delimit the statement. The P37 source optimum depends on whether attempts or photons are charged. E05b supports a negative result on the recorded grid and budgets: it does not demonstrate the sought bosonic optimization benefit.

The prospective physical experiment is quantitative, with local laws/circuits/denominators and an explicitly optically prepared control distinguished from a purely classical sampler. It is not evidence of device agreement.

The article is [paper/main.pdf](../paper/main.pdf). Detailed source-review provenance, responses and remaining questions are in [the final referee synthesis](manuscript_review_2026-11-24/v3/report.md).

## What must happen before a strong submission

Obtain an independent exact-source comparison and assessment of the complete composition's originality and significance. If already known or too elementary for the target venue, recalibrate the article as a methodology/reproducibility study or establish a genuinely new result; do not assert priority by default. Confirm author metadata and venue fit before circulation.

Finite-data inference for M and the minimum positive intensity remains open. The current floating functions do not perform outward-rounded certification. A useful new optimization mechanism needs prospective, optimum-blind total-cost/holdout controls. Neither more oracle preparation nor more favorable graph selection solves this.

Hardware execution is a separate decision with explicit authorization after compatibility/calibration/attempt-count review. No QPU, hardware credit, article submission or message to Laurent occurred.
