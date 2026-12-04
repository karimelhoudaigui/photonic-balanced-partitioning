"""One Bellatrix acquisition with identity and HOM on disjoint modes."""

import argparse
import json
from pathlib import Path

import perceval as pcvl
from perceval.serialization import serialize

from photonic_balanced_partitioning.hardware import lucy_tgcc as tgcc
from photonic_balanced_partitioning.hardware import lucy_threshold as threshold

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/qpu/lucy-multiplex-mini-20261203-repeat-01"
INPUT = [1, 0, 1, 0, 0, 1, 0, 1]
MODES = {"identity": [0, 2], "hom": [5, 7]}
TARGET = "qpu:bellatrix"
SHOTS = 1000
PARAMETERS = dict(threshold.PARAMETERS, final_mode_number=len(INPUT))


def build():
    circuit = pcvl.Circuit(len(INPUT))
    circuit.add((5, 6), pcvl.PERM([1, 0]))
    circuit.add((6, 7), pcvl.BS.H())
    circuit.add((5, 6), pcvl.PERM([1, 0]))
    state = pcvl.BasicState(INPUT)
    backend = pcvl.SLOSBackend()
    backend.set_circuit(circuit)
    backend.set_input_state(state)
    law = {
        "".join(map(str, threshold.clicks(s))): float(p)
        for s, p in backend.prob_distribution().items()
        if p > 1e-12
    }
    expected = {"10100001", "10100100"}
    if law.keys() != expected or any(abs(p - 0.5) > 1e-12 for p in law.values()):
        raise ValueError(f"Unexpected ideal threshold law: {law}")
    experiment = pcvl.Experiment(m_circuit=circuit)
    experiment.with_input(state)
    experiment.min_detected_photons_filter(1)
    return experiment, law


def run(experiment, report):
    _, helper, factory = tgcc.load_runtime()
    job = helper.make_job(
        "sample_count", experiment, params=dict(PARAMETERS),
        max_shots=SHOTS, max_samples=SHOTS,
    )
    qpu = factory()
    snapshot = threshold.live_snapshot(qpu, helper)
    if snapshot["provider_name"] != TARGET:
        raise ValueError("Unexpected provider")
    if str(snapshot["provider_type"]).strip('"').lower() not in {"qpu", "physical"}:
        raise ValueError("Provider is not a physical QPU")
    if str(snapshot["platform_status"]).strip('"').lower() not in {"available", "running"}:
        raise ValueError(f"Platform status: {snapshot['platform_status']}")
    specs = snapshot["specs"]
    if specs.get("detector") != "threshold" or "sample_count" not in specs.get("available_commands", []):
        raise ValueError("Expected threshold detector and sample_count")
    inputs = {i for i, n in enumerate(INPUT) if n}
    if not inputs <= set(specs.get("connected_input_modes", [])):
        raise ValueError("Required input modes are disconnected")
    constraints = specs["constraints"]
    for label, count in (("mode", len(INPUT)), ("photon", sum(INPUT))):
        if not constraints[f"min_{label}_count"] <= count <= constraints[f"max_{label}_count"]:
            raise ValueError(f"Unsupported {label} count")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    tgcc.write_json(OUTPUT / "live-specs.json", threshold.serializable_snapshot(snapshot))
    job.dump(str(OUTPUT / "request.job"))
    provenance = threshold.metadata() | {"runner_sha256": tgcc.sha(__file__)}
    stamp = ROOT / ".tgcc-sync-stamp"
    if stamp.is_file():
        provenance["tgcc_sync_stamp"] = stamp.read_text().strip()
    tgcc.write_json(OUTPUT / "request.json", report | {
        "project_confirmed_by_operator": "qss", "cost_eur": 0,
        "approval_reference": "2026-12-03 session: one repeat of SJob105479",
        "request_sha256": tgcc.sha(OUTPUT / "request.job"),
        "provenance": provenance,
    })
    tgcc.write_json(OUTPUT / "submission-claim.json", {
        "status": "submission_may_have_occurred_do_not_retry",
    })
    print(f"Soumission unique en cours. Captures : {OUTPUT}", flush=True)
    pending = qpu.submit(job)
    tgcc.write_json(OUTPUT / "job-identifiers.json", threshold.job_identifiers(pending))
    result = pending.join() if callable(getattr(pending, "join", None)) else pending
    result.dump(str(OUTPUT / "vendor-result.res"))
    tgcc.write_json(OUTPUT / "vendor-metadata.json",
                    json.loads(json.dumps(dict(result.meta_data or {}), default=str)))
    decoded = helper.retrieve_results(result)
    tgcc.write_json(OUTPUT / "perceval-result.json", serialize(decoded))
    if "results" not in decoded:
        failure = {
            "status": "NO_COUNTS_RETURNED",
            "provider_error": decoded.get("error"),
            "provider_details": decoded.get("details"),
            "physical_attempts": None,
        }
        tgcc.write_json(OUTPUT / "receipt.json", failure)
        raise SystemExit(json.dumps(failure, indent=2))
    counts = {}
    for state, count in decoded["results"].items():
        occupation = tuple(state)
        if len(occupation) != len(INPUT) or set(occupation) - {0, 1}:
            raise ValueError(f"Unexpected threshold state: {state}")
        counts["".join(map(str, occupation))] = int(count)
    summary = {
        "threshold_counts": counts,
        "block_click_events": {
            name: sum(n for state, n in counts.items() if any(state[m] == "1" for m in modes))
            for name, modes in MODES.items()
        },
        "physical_attempts": None,
        "files": {p.name: tgcc.sha(p) for p in OUTPUT.iterdir() if p.is_file()},
    }
    tgcc.write_json(OUTPUT / "receipt.json", summary)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute-qpu", action="store_true")
    parser.add_argument("--authorized-project", choices=["qss"])
    args = parser.parse_args()
    if args.execute_qpu and args.authorized_project != "qss":
        parser.error("--execute-qpu requires --authorized-project qss")
    experiment, law = build()
    report = {
        "target": TARGET, "input_state": INPUT, "blocks": MODES,
        "ideal_lossless_threshold_law": law, "parameters": PARAMETERS,
        "max_shots": SHOTS, "max_samples": SHOTS,
        "shot_unit": "provider nonempty detections",
        "scientific_clearance": False,
    }
    if args.execute_qpu:
        run(experiment, report)
    else:
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
