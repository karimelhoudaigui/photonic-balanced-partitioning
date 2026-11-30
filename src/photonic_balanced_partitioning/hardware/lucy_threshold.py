"""Lucy/TGCC pilot v2 for threshold detection and connected input modes.

Why a v2: the QuandelaQPU specs seen through TGCC (relevé 2026-11-19) announce
``detector: threshold`` and ``connected_input_modes`` [0, 2, 5, ...]. The v1
adapter (lucy_tgcc.py, unchanged) requires PNR and injects |1,1,0,0>.

This module keeps the sealed logical n4k2 circuits and changes only:

* physical input |1,0,1,0> followed by PERM(0,2,1,3): photon in mode 2 is
  routed to logical mode 1, so outputs keep the logical labels (exact);
* observables are threshold click patterns (0/1 per mode), never relabelled PNR;
* a pilot ledger caps acquisitions/shots across plans, counting interrupted ones;
* a ``fetch`` path retrieves an existing job by identifier, never resubmitting.

Planning/analysis never import a remote client. See docs/LUCY_TGCC_THRESHOLD.md.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
import re
from pathlib import Path
import sys

import numpy as np

from . import lucy_tgcc as v1
from . import offline

PLAN_SCHEMA = "pbp.lucy-plan.v2-threshold"
AUTH_SCHEMA = "pbp.lucy-authorization.v2-threshold"
LEDGER_SCHEMA = "pbp.lucy-pilot-ledger.v1"
COUNTS_SCHEMA = "pbp.threshold-counts.v1"
TARGET = "Lucy/TGCC"
ROUTE = "qlmaas.qpus.QuandelaQPU"
LOGICAL_INPUT = [1, 1, 0, 0]
PHYSICAL_INPUT = [1, 0, 1, 0]
INPUT_ROUTING = {"kind": "PERM", "permutation": [0, 2, 1, 3]}
PARAMETERS = {"min_detected_photons": 1, "use_photon_recycling": False,
              "final_mode_number": 4}
EXPECTED_DETECTOR = "threshold"
PILOT_LIMITS = {"max_acquisitions": 3, "max_shots_each": 1000,
                "max_samples_each": 1000, "max_total_shots": 3000}
CIRCUITS = ("identity", "hom", "pair_mixing")


def _now():
    return datetime.now(timezone.utc).isoformat()


def metadata():
    """v1 provenance plus this module's hash (v1's adapter_sha256 hashes lucy_tgcc.py)."""
    return v1.metadata() | {"threshold_module_sha256": v1.sha(__file__)}


def clicks(occupation):
    return tuple(int(n > 0) for n in occupation)


def physical_gates(logical_gates):
    return [dict(INPUT_ROUTING)] + [dict(g) for g in logical_gates]


def threshold_reference(states, probs):
    """Lossless click-pattern law obtained from a full Fock law (no renormalization)."""
    law = {}
    for state, p in zip(states, probs):
        key = "".join(map(str, clicks(state)))
        law[key] = law.get(key, 0.0) + float(p)
    return dict(sorted(law.items()))


def _sealed(circuit_id):
    circuits, circuits_sha = offline.read_bundle(v1.FROZEN / "circuits")
    reference, reference_sha = offline.read_bundle(v1.FROZEN / "reference")
    pick = lambda data: [c for c in data["circuits"] if c["circuit_id"] == circuit_id]
    found, ref = pick(circuits), pick(reference)
    if len(found) != 1 or len(ref) != 1:
        raise ValueError("Choose identity, hom or pair_mixing")
    return found[0], circuits_sha, ref[0], reference_sha


def physical_design(circuit_id):
    """Physical circuit and its local verification against the sealed reference."""
    record, circuits_sha, ref, reference_sha = _sealed(circuit_id)
    logical_u = offline.decode_matrix(record["unitary"])
    gates = physical_gates(record["gates"])
    u = offline.recipe_unitary(gates)
    p = offline.local_perceval()
    circuit = offline.compile_recipe(gates)
    compile_error = offline.phase_error(u, np.asarray(circuit.compute_unitary(), complex))
    routing = np.eye(4)[:, INPUT_ROUTING["permutation"]]
    composition_error = float(np.max(np.abs(u - logical_u @ routing)))
    backend = p.SLOSBackend()
    backend.set_circuit(circuit)
    backend.set_input_state(p.BasicState(PHYSICAL_INPUT))
    dist = backend.prob_distribution()
    states = ref["reference"]["states"]
    slos = [float(dist.get(p.BasicState(s), 0)) for s in states]
    law_error = float(np.max(np.abs(np.array(slos) - ref["reference"]["bosonic"])))
    if max(compile_error, composition_error, law_error) > 1e-10:
        raise ArithmeticError("Physical routing does not reproduce the sealed logical law")
    from perceval.serialization import serialize
    return {
        "circuit_id": circuit_id, "logical_input": LOGICAL_INPUT,
        "physical_input": PHYSICAL_INPUT, "input_routing": INPUT_ROUTING,
        "logical_gates": record["gates"], "physical_gates": gates,
        "physical_unitary": offline.encode_matrix(u),
        "perceval_serialized": serialize(circuit),
        "verification": {"compile_error_up_to_phase": compile_error,
                         "U_phys_minus_U_log_P": composition_error,
                         "slos_physical_vs_sealed_logical_law": law_error},
        "ideal_threshold_lossless": {
            "bosonic": threshold_reference(states, ref["reference"]["bosonic"]),
            "distinguishable": threshold_reference(states, ref["reference"]["distinguishable"])},
        "circuits_artifact_sha256": circuits_sha,
        "reference_artifact_sha256": reference_sha,
    }


def _check_budget(max_shots, max_samples, wall_seconds):
    v1.positive(max_shots, "max_shots", PILOT_LIMITS["max_shots_each"])
    v1.positive(max_samples, "max_samples", min(max_shots, PILOT_LIMITS["max_samples_each"]))
    v1.positive(wall_seconds, "wall_seconds", 3600)


def create_plan(output, circuit_id="identity", max_shots=1000, max_samples=1000,
                wall_seconds=1800):
    _check_budget(max_shots, max_samples, wall_seconds)
    design = physical_design(circuit_id)
    plan = {"schema": PLAN_SCHEMA, "target": TARGET, "route": ROUTE,
            "command": "sample_count", "design": design,
            "expected_detector": EXPECTED_DETECTOR, "parameters": dict(PARAMETERS),
            "max_jobs": 1, "max_shots": max_shots, "max_samples": max_samples,
            "wall_seconds": wall_seconds, "pilot_limits": dict(PILOT_LIMITS),
            "shot_unit": "provider nonempty detection event; not an emission attempt",
            "observable": "threshold click patterns on the 4 returned modes",
            "physical_attempts": None, "evidence_kind": "local_plan",
            "network_used": False, "authorization": False}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "plan.json", plan)
    v1.write_json(output / "provenance.json", metadata())
    return output / "plan.json"


def read_plan(path):
    plan = json.loads(Path(path).read_text())
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError("Not a v2 threshold plan")
    circuit_id = (plan.get("design") or {}).get("circuit_id")
    if circuit_id not in CIRCUITS:
        raise ValueError("Unknown circuit")
    fixed = {"target": TARGET, "route": ROUTE, "command": "sample_count",
             "design": physical_design(circuit_id), "expected_detector": EXPECTED_DETECTOR,
             "parameters": PARAMETERS, "max_jobs": 1, "pilot_limits": PILOT_LIMITS,
             "physical_attempts": None, "evidence_kind": "local_plan",
             "network_used": False, "authorization": False}
    for key, value in fixed.items():
        if key == "design":
            # Serialized strings may differ across Perceval versions; check physics fields.
            got = {k: v for k, v in plan["design"].items() if k != "perceval_serialized"}
            want = {k: v for k, v in value.items() if k != "perceval_serialized"}
            if offline.canonical(_rounded(got)) != offline.canonical(_rounded(want)):
                raise ValueError("Plan design differs from the sealed pilot")
        elif offline.canonical(plan.get(key)) != offline.canonical(value):
            raise ValueError(f"Unsupported or modified plan field: {key}")
    _check_budget(plan.get("max_shots"), plan.get("max_samples"), plan.get("wall_seconds"))
    return plan


def _rounded(obj):
    if isinstance(obj, float):
        return round(obj, 9) + 0.0
    if isinstance(obj, dict):
        return {k: _rounded(v) for k, v in obj.items() if k != "verification"}
    if isinstance(obj, list):
        return [_rounded(v) for v in obj]
    return obj


CONFIRMATIONS = ("calibration_reviewed", "detector_reviewed", "routing_reviewed",
                 "filtering_and_recycling_reviewed", "final_mode_filter_acknowledged")


def check_authorization(path, plan_path, plan):
    auth = json.loads(Path(path).read_text())
    if (auth.get("schema") != AUTH_SCHEMA or auth.get("authorized") is not True
            or auth.get("target") != TARGET or auth.get("plan_sha256") != v1.sha(plan_path)
            or type(auth.get("max_jobs")) is not int or auth["max_jobs"] != 1):
        raise ValueError("An explicit authorization for this exact plan is required")
    for key, limit in (("max_shots", PILOT_LIMITS["max_shots_each"]),
                       ("max_samples", PILOT_LIMITS["max_samples_each"])):
        v1.positive(auth.get(key), key, limit)
        if plan[key] > auth[key]:
            raise ValueError(f"Plan exceeds authorized {key}")
    if auth.get("expected_detector") != EXPECTED_DETECTOR:
        raise ValueError("Authorization must name the reviewed detector type")
    for key in CONFIRMATIONS:
        if auth.get(key) is not True:
            raise ValueError("Operator confirmation required: " + key)
    for key in ("operator", "approval_reference", "capability_evidence",
                "expected_provider_name", "pilot_ledger"):
        if not isinstance(auth.get(key), str) or not auth[key].strip() or "REPLACE" in auth[key]:
            raise ValueError("Specify " + key)
    return auth


# ---------------------------------------------------------------- ledger
def ledger_init(path):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)
    v1.write_json(path / "ledger.json", {"schema": LEDGER_SCHEMA, "limits": PILOT_LIMITS,
                                         "created_utc": _now()})
    return path


def ledger_entries(path):
    path = Path(path)
    header = json.loads((path / "ledger.json").read_text())
    if header.get("schema") != LEDGER_SCHEMA or header.get("limits") != PILOT_LIMITS:
        raise ValueError("Unexpected pilot ledger")
    return [json.loads(p.read_text()) for p in sorted(path.glob("entry-*.json"))]


def ledger_check(path, plan_sha, max_shots):
    entries = ledger_entries(path)
    if any(e["plan_sha256"] == plan_sha for e in entries):
        raise ValueError("This plan is already in the ledger; inspect its job, do not resubmit")
    if len(entries) >= PILOT_LIMITS["max_acquisitions"]:
        raise ValueError("Pilot acquisition limit reached")
    if sum(e["max_shots"] for e in entries) + max_shots > PILOT_LIMITS["max_total_shots"]:
        raise ValueError("Pilot cumulative shot limit would be exceeded")
    return entries


def ledger_claim(path, entry):
    """Exclusive creation: two concurrent runs cannot take the same slot."""
    entries = ledger_entries(path)
    target = Path(path) / f"entry-{len(entries) + 1:02d}.json"
    v1.write_json(target, entry)
    return target


# ---------------------------------------------------------------- checks
def live_snapshot(qpu, helper):
    """Specs as exposed by perceval-interop 1.2.5 (probe 2026-11-30).

    That MyQLMHelper has no retrieve_name: the provider identity is the
    ``processor_name`` field of the platform specs (e.g. ``qpu:bellatrix``).
    """
    hardware = qpu.get_specs()
    specs = helper.retrieve_specs(hardware)
    optional = {}
    for name in ("retrieve_status", "retrieve_job_in_queue", "retrieve_progress"):
        fn = getattr(helper, name, None)
        optional[name] = fn(hardware) if callable(fn) else None
    return {"specs": specs, "performances": helper.retrieve_perf(hardware),
            "provider_type": helper.retrieve_type(hardware),
            "provider_name": (specs or {}).get("processor_name"),
            "platform_status": optional["retrieve_status"],
            "waiting_jobs": optional["retrieve_job_in_queue"],
            "current_job_progress": optional["retrieve_progress"],
            "queried_utc": _now()}


def serializable_snapshot(snapshot):
    from perceval.serialization import serialize
    out = dict(snapshot)
    specs = dict(out.get("specs") or {})
    if "specific_circuit" in specs:
        try:
            specs["specific_circuit"] = serialize(specs["specific_circuit"])
        except Exception as exc:  # keep the record, flag the loss
            specs["specific_circuit"] = f"<not serializable: {type(exc).__name__}>"
    out["specs"] = specs
    return json.loads(json.dumps(out, default=repr))


def check_live(snapshot, auth):
    if str(snapshot.get("provider_type")).strip('"').lower() not in {"qpu", "physical"}:
        raise ValueError("Live provider does not identify a physical QPU")
    if snapshot.get("provider_name") != auth["expected_provider_name"]:
        raise ValueError("Live provider name differs from the authorized one")
    status = snapshot.get("platform_status")
    # Observed values: "available" (2026-11-19), "running" with progress 1.0 and
    # 0 waiting jobs (2026-11-30). Anything else (maintenance, down...) blocks.
    if status is not None and str(status).strip('"').lower() not in {"available", "running"}:
        raise ValueError(f"Live platform status is {status!r}, not available/running")
    specs = snapshot.get("specs") or {}
    if specs.get("detector") != EXPECTED_DETECTOR:
        raise ValueError(f"Live detector {specs.get('detector')!r} is not the reviewed one")
    connected = specs.get("connected_input_modes")
    needed = [i for i, n in enumerate(PHYSICAL_INPUT) if n]
    if not isinstance(connected, list) or not set(needed) <= set(connected):
        raise ValueError("Live connected_input_modes do not include the physical input modes")
    constraints = specs.get("constraints") or {}
    for label, value in (("mode", 4), ("photon", 2)):
        lo, hi = (constraints.get(f"{b}_{label}_count") for b in ("min", "max"))
        if type(lo) is not int or type(hi) is not int or not lo <= value <= hi:
            raise ValueError(f"Live {label} constraints do not admit this pilot")
    if constraints.get("support_multi_photon") is False and max(PHYSICAL_INPUT) > 1:
        raise ValueError("Multi-photon input mode not supported")


def build_experiment(pcvl, plan):
    design = plan["design"]
    circuit = pcvl.Circuit(4)
    for gate in design["physical_gates"]:
        if gate["kind"] == "BS_Rx":
            circuit.add(gate["mode"], pcvl.BS.Rx(theta=gate["theta"]))
        elif gate["kind"] == "PERM":
            circuit.add(0, pcvl.PERM(gate["permutation"]))
        else:
            raise ValueError("Unsupported optical gate")
    error = offline.phase_error(offline.decode_matrix(design["physical_unitary"]),
                                np.asarray(circuit.compute_unitary(), dtype=complex))
    if error > 1e-10:
        raise ArithmeticError("Installed Perceval disagrees with the sealed physical unitary")
    experiment = pcvl.Experiment(m_circuit=circuit)
    experiment.with_input(pcvl.BasicState(PHYSICAL_INPUT))
    experiment.min_detected_photons_filter(PARAMETERS["min_detected_photons"])
    return experiment, error


def threshold_counts(decoded, plan, *, evidence_kind):
    """Plain-JSON copy of returned states; no event is dropped or relabelled."""
    rows, seen = [], set()
    for state, count in decoded["results"].items():
        occupation = [int(n) for n in state]
        if tuple(occupation) in seen or int(count) != count or count < 0:
            raise ValueError("Malformed provider counts")
        seen.add(tuple(occupation))
        rows.append({"state": occupation, "count": int(count)})
    rows.sort(key=lambda r: r["state"])
    out_of_threshold = [r for r in rows if max(r["state"], default=0) > 1]
    return {"schema": COUNTS_SCHEMA, "evidence_kind": evidence_kind,
            "circuit_id": plan["design"]["circuit_id"],
            "physical_input": PHYSICAL_INPUT, "logical_input": LOGICAL_INPUT,
            "output_labels": "logical modes 0..3 (input routing applied before the circuit)",
            "detector_declared_by_provider": EXPECTED_DETECTOR,
            "filtering": {"min_detected_photons": 1, "final_mode_number": 4,
                          "discarded_events": None},
            "physical_attempts": None, "rows": rows,
            "states_with_value_above_one": len(out_of_threshold),
            "total": sum(r["count"] for r in rows)}


def _preserve_result(result, helper, plan, output, evidence_kind):
    from perceval.serialization import serialize
    result.dump(str(output / "vendor-result.res"))
    v1.write_json(output / "vendor-metadata.json",
                  json.loads(json.dumps(dict(result.meta_data or {}), default=str)))
    decoded = helper.retrieve_results(result)
    v1.write_json(output / "perceval-result.json", serialize(decoded))
    try:
        counts = threshold_counts(decoded, plan, evidence_kind=evidence_kind)
        v1.write_json(output / "threshold-counts.json", counts)
        status = "PASS"
    except (KeyError, ValueError, TypeError) as error:
        status = "FAIL: " + str(error)
    files = {p.name: v1.sha(p) for p in sorted(output.iterdir()) if p.is_file()}
    receipt = {"status": "CAPTURED", "evidence_kind": evidence_kind,
               "threshold_export": status, "files": files, "physical_attempts": None,
               "pnr": False, "physical_success_claim": False}
    v1.write_json(output / "receipt.json", receipt)
    return receipt


JOB_ID = re.compile(r"SJob\d+")


def extract_job_ids(listing):
    items = listing.values() if isinstance(listing, dict) else listing
    try:
        items = list(items)
    except TypeError:
        items = [listing]
    found = set()
    for item in items:
        for attr in ("id", "job_id"):
            value = getattr(item, attr, None)
            if isinstance(value, str):
                found.add(value)
        found.update(JOB_ID.findall(f"{item!r} {item!s}"))
    return sorted(found)


def qlmaas_job_ids():
    """Job ids visible to this account (best effort; never raises to the caller).

    With qlmaas 1.14.1, QuandelaQPU.submit() did not return for minutes after the
    job was listed (SJob105058, 2026-11-30), so ids are also taken from the
    account job list before submission and after an interruption.
    """
    try:
        from qat.qlmaas import QLMaaSConnection
        conn = QLMaaSConnection()
        # qlmaas 1.14.1: get_jobs() did not expose the ids (qpu_status, 2026-11-30);
        # get_jobs_info() returns JobInfo objects with an ``id`` attribute.
        for method in ("get_jobs_info", "get_jobs"):
            fn = getattr(conn, method, None)
            if not callable(fn):
                continue
            with v1.bounded_wait(60):
                listing = fn()
            ids = extract_job_ids(listing)
            if ids:
                return ids
        return []
    except Exception as exc:
        return {"error": type(exc).__name__}


def _jobs_record(output, name, lister, before=None):
    if lister is None:
        return None
    ids = lister()
    record = {"listed_utc": _now(), "job_ids": ids}
    if isinstance(before, list) and isinstance(ids, list):
        record["new_since_before_submit"] = sorted(set(ids) - set(before))
    try:
        v1.write_json(output / name, record)
    except OSError:
        pass
    return ids


def execute(plan_path, authorization, output, *, runtime_factory=v1.load_runtime,
            evidence_kind="hardware_threshold_capture", job_lister=None):
    plan_path = Path(plan_path).resolve()
    plan = read_plan(plan_path)
    auth = check_authorization(authorization, plan_path, plan)
    plan_sha = v1.sha(plan_path)
    ledger = Path(auth["pilot_ledger"])
    ledger_check(ledger, plan_sha, plan["max_shots"])
    claim_path = plan_path.parent / "submission-claim.json"
    if claim_path.exists():
        raise FileExistsError("Plan already claimed; inspect that job instead of resubmitting")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "request.json", {
        "plan": plan, "plan_sha256": plan_sha, "authorization_sha256": v1.sha(authorization),
        "operator": auth["operator"], "approval_reference": auth["approval_reference"],
        "capability_evidence": auth["capability_evidence"], "provenance": metadata()})
    stage = "before_remote_contact"
    try:
        with v1.bounded_wait(plan["wall_seconds"]):
            pcvl, helper, factory = runtime_factory()
            experiment, error = build_experiment(pcvl, plan)
            job = helper.make_job("sample_count", experiment, params=dict(PARAMETERS),
                                  max_shots=plan["max_shots"], max_samples=plan["max_samples"])
            job.dump(str(output / "request.job"))
            stage = "querying_live_specs"
            qpu = factory()
            snapshot = live_snapshot(qpu, helper)
            v1.write_json(output / "live-specs.json", serializable_snapshot(snapshot))
            check_live(snapshot, auth)
            ledger_check(ledger, plan_sha, plan["max_shots"])
            entry = {"plan_sha256": plan_sha, "circuit_id": plan["design"]["circuit_id"],
                     "max_shots": plan["max_shots"], "max_samples": plan["max_samples"],
                     "output": str(output), "created_utc": _now(),
                     "status": "submission_may_have_occurred_do_not_retry"}
            v1.write_json(claim_path, entry)
            entry_path = ledger_claim(ledger, entry)
            before = _jobs_record(output, "jobs-before-submit.json", job_lister)
            stage = "submission_may_have_occurred"
            pending = qpu.submit(job)  # The only hardware submission in this module.
            identifiers = job_identifiers(pending)
            v1.write_json(output / "job-identifiers.json",
                          identifiers | {"ledger_entry": entry_path.name})
            # Visible immediately, so an interrupted wait can still be fetched by id.
            print("SUBMITTED job identifiers: " + json.dumps(identifiers),
                  file=sys.stderr, flush=True)
            stage = "waiting_for_existing_job"
            result = pending.join() if callable(getattr(pending, "join", None)) else pending
            stage = "preserving_native_result"
            return _preserve_result(result, helper, plan, output, evidence_kind)
    except BaseException as exc:
        if stage in ("submission_may_have_occurred", "waiting_for_existing_job"):
            _jobs_record(output, "jobs-after-interruption.json", job_lister,
                         before=locals().get("before"))
        v1.write_json(output / "interruption.json", {
            "stage": stage, "exception_type": type(exc).__name__,
            "message": str(exc)[:500], "automatic_retry": False, "created_utc": _now(),
            "instruction": "Use `fetch` with the job id; never infer that no job was submitted"})
        raise


def job_identifiers(pending):
    found = {}
    for source, obj in (("async", pending), ("info", None)):
        if source == "info":
            getter = getattr(pending, "get_info", None)
            if not callable(getter):
                continue
            try:
                obj = getter()
            except Exception as exc:
                found["info_error"] = type(exc).__name__
                continue
        for name in ("id", "job_id", "uid"):
            value = getattr(obj, name, None)
            if value is not None and not callable(value):
                found[f"{source}.{name}"] = str(value)
    return found


def preflight(plan_path, output, *, runtime_factory=None):
    """Build the exact job in the TGCC container, offline: no QPU object, no submit."""
    plan = read_plan(plan_path)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    if runtime_factory is None:
        import perceval as pcvl
        from perceval_interop import MyQLMHelper as helper
    else:
        pcvl, helper, _ = runtime_factory()
    experiment, error = build_experiment(pcvl, plan)
    job = helper.make_job("sample_count", experiment, params=dict(PARAMETERS),
                          max_shots=plan["max_shots"], max_samples=plan["max_samples"])
    job.dump(str(output / "request.job"))
    payload = None
    parse = getattr(helper, "parse_meta_data", None)
    if callable(parse):
        payload = parse(job, getattr(helper, "PAYLOAD_KEY", "perceval_payload"))
    report = {"plan_sha256": v1.sha(plan_path), "installed_unitary_error": error,
              "input_state": [int(n) for n in experiment.input_state],
              "payload_keys": sorted((payload or {}).get("payload", {}).keys()),
              "payload_parameters": (payload or {}).get("payload", {}).get("parameters"),
              "payload_max_shots": (payload or {}).get("payload", {}).get("max_shots"),
              "payload_max_samples": (payload or {}).get("payload", {}).get("max_samples"),
              "network_used": False, "submit_called": False, "provenance": metadata()}
    v1.write_json(output / "preflight.json", report)
    return report


def live_check(authorization, output, *, runtime_factory=v1.load_runtime):
    """Query live specs and apply the pre-submission checks; never submits."""
    auth = json.loads(Path(authorization).read_text())
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    _, helper, factory = runtime_factory()
    with v1.bounded_wait(120):
        snapshot = live_snapshot(factory(), helper)
    v1.write_json(output / "live-specs.json", serializable_snapshot(snapshot))
    try:
        check_live(snapshot, auth)
        verdict = "PASS"
    except ValueError as error:
        verdict = "BLOCK: " + str(error)
    report = {"verdict": verdict, "platform_status": snapshot.get("platform_status"),
              "waiting_jobs": snapshot.get("waiting_jobs"),
              "performances": snapshot.get("performances"),
              "provider_name": snapshot.get("provider_name"),
              "queried_utc": snapshot["queried_utc"], "submit_called": False}
    v1.write_json(output / "live-check.json", report)
    return report


def job_status(job_id, *, connection_factory=None):
    if connection_factory is None:
        from qat.qlmaas import QLMaaSConnection as connection_factory
    return str(connection_factory().get_status(job_id))


def fetch(job_id, plan_path, output, *, connection_factory=None, helper=None,
          evidence_kind="hardware_threshold_capture"):
    """Retrieve an already submitted job's result; never submits."""
    plan = read_plan(plan_path)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "fetch.json", {"job_id": job_id, "plan_sha256": v1.sha(plan_path),
                                          "fetched_utc": _now(), "provenance": metadata()})
    if connection_factory is None:
        from qat.qlmaas import QLMaaSConnection as connection_factory
    if helper is None:
        from perceval_interop import MyQLMHelper as helper
    result = connection_factory().get_result(job_id)
    return _preserve_result(result, helper, plan, output, evidence_kind)


# ---------------------------------------------------------------- analysis
def wilson(k, n, z=1.959963984540054):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"estimate": p, "low": max(0.0, centre - half), "high": min(1.0, centre + half),
            "successes": k, "trials": n}


def summarize(counts):
    if counts.get("schema") != COUNTS_SCHEMA:
        raise ValueError("Expected threshold counts")
    total = counts["total"]
    by_k = {}
    patterns = {}
    for row in counts["rows"]:
        key = "".join(map(str, clicks(row["state"])))
        patterns[key] = patterns.get(key, 0) + row["count"]
        k = sum(clicks(row["state"]))
        by_k[k] = by_k.get(k, 0) + row["count"]
    marginals = {i: sum(c for p, c in patterns.items() if p[i] == "1") for i in range(4)}
    two = by_k.get(2, 0)
    return {"circuit_id": counts["circuit_id"], "nonempty_events": total,
            "clicks_histogram": dict(sorted(by_k.items())),
            "patterns": dict(sorted(patterns.items())),
            "mode_click_fraction": {i: wilson(m, total) for i, m in marginals.items()},
            "coincidence_fraction": wilson(two, total),
            "more_than_two_clicks": by_k.get(3, 0) + by_k.get(4, 0)}


def _support(summary, keys, k=None):
    pats = {p: c for p, c in summary["patterns"].items()
            if k is None or p.count("1") == k}
    n = sum(pats.values())
    return wilson(sum(pats.get(p, 0) for p in keys), n)


def ratio_bounds(a, b, z=2.241402727604947):
    """Conservative ratio interval from two simultaneous 97.5% Wilson intervals."""
    if not a or not b:
        return None
    wa, wb = wilson(a["successes"], a["trials"], z), wilson(b["successes"], b["trials"], z)
    est = a["estimate"] / b["estimate"] if b["estimate"] > 0 else None
    return {"estimate": est, "low": wa["low"] / wb["high"] if wb["high"] > 0 else None,
            "high": wa["high"] / wb["low"] if wb["low"] > 0 else None,
            "upper_unbounded": wb["low"] == 0, "confidence": ">=0.95 simultaneous (Bonferroni)"}


def single_photon_marginal(circuit_id):
    """Ideal output-mode law of one detected photon, equal input transmissions.

    With Fock inputs there is no first-order interference: the law is the mean
    of |U_i,a|^2 over the two physical input columns. It probes splitting ratios
    and routing, not two-photon interference.
    """
    u = offline.decode_matrix(physical_design(circuit_id)["physical_unitary"])
    cols = [i for i, n in enumerate(PHYSICAL_INPUT) if n]
    return [float(np.mean([abs(u[i, c]) ** 2 for c in cols])) for i in range(4)]


def single_click_check(summary):
    ideal = single_photon_marginal(summary["circuit_id"])
    singles = {p: c for p, c in summary["patterns"].items() if p.count("1") == 1}
    n = sum(singles.values())
    observed = {i: wilson(singles.get("".join("1" if j == i else "0" for j in range(4)), 0), n)
                for i in range(4)}
    deviation = (max(abs(observed[i]["estimate"] - ideal[i]) for i in range(4))
                 if n else None)
    return {"single_click_events": n, "ideal_lossless_equal_transmission": ideal,
            "observed": observed, "max_abs_deviation": deviation,
            "assumption": "equal transmission of both inputs; bunched pairs give one click"}


def hom_visibility(hom, reference, extra=()):
    """r = c_hom / c_ref with a reference of ideal coincidence probability 1."""
    r = ratio_bounds(hom["coincidence_fraction"], reference["coincidence_fraction"])
    vis = None
    if r and r["estimate"] is not None:
        vis = {"estimate": 1 - 2 * r["estimate"],
               "low": None if r["high"] is None else 1 - 2 * r["high"],
               "high": None if r["low"] is None else 1 - 2 * r["low"]}
    return {"reference": reference["circuit_id"], "ratio": r, "visibility_1_minus_2r": vis,
            "ideal": "ratio 0 (indistinguishable), 1/2 (distinguishable)",
            "assumptions": ["equal transmission for both photons and detectors used",
                            "threshold detectors; nonempty-event rate independent of bunching",
                            "multiphoton (g2) and dark counts neglected",
                            "same source/calibration state between the two jobs", *extra]}


def hom_conditional_test(hom, references, eta=None, r0=0.5):
    """Exact conditional test of the HOM coincidence rate against references.

    Coincidences are treated as Poisson counts on N nonempty events each. Given
    the total C = C_hom + C_ref, C_hom ~ Binomial(C, p) with
    p = r N_hom / (r N_hom + w N_ref), r the HOM/reference rate ratio and w the
    reference rate scale (1, or the declared-eta factor for the sensitivity
    variant). One-sided p-value against distinguishable photons (r0 = 1/2) and
    a 95 % Clopper-Pearson interval for r, mapped to V = 1 - 2r.
    """
    from scipy.stats import beta, binom
    c_hom = hom["coincidence_fraction"]["successes"]
    n_hom = hom["coincidence_fraction"]["trials"]
    c_ref = sum(r["coincidence_fraction"]["successes"] for r in references)
    weight = 0.0
    for ref in references:
        scale = 1.0
        if eta is not None:
            e_ref, e_hom = eta[ref["circuit_id"]], eta["hom"]
            scale = (e_ref / (2 - e_ref)) / (e_hom / (2 - e_hom))
        weight += scale * ref["coincidence_fraction"]["trials"]
    total = c_hom + c_ref
    if total == 0:
        return None
    to_ratio = lambda q: (q / (1 - q)) * weight / n_hom if q < 1 else None
    p0 = r0 * n_hom / (r0 * n_hom + weight)
    lo = beta.ppf(0.025, c_hom, total - c_hom + 1) if c_hom > 0 else 0.0
    hi = beta.ppf(0.975, c_hom + 1, total - c_hom) if c_hom < total else 1.0
    r = {"estimate": to_ratio(c_hom / total), "low": to_ratio(lo), "high": to_ratio(hi)}
    return {"references": [ref["circuit_id"] for ref in references],
            "hom_coincidences": c_hom, "reference_coincidences": c_ref,
            "eta_correction": "provider-declared transmittance (sensitivity)" if eta else None,
            "p_value_vs_distinguishable_r_half": float(binom.cdf(c_hom, total, p0)),
            "ratio_95_clopper_pearson": r,
            "visibility_1_minus_2r": {
                "estimate": None if r["estimate"] is None else 1 - 2 * r["estimate"],
                "low": None if r["high"] is None else 1 - 2 * r["high"],
                "high": None if r["low"] is None else 1 - 2 * r["low"]},
            "assumptions": "Poisson coincidences, equal efficiencies within each job, "
                           "no drift inside a job, g2/dark counts neglected"}


def calibration_sensitivity(summaries):
    """Declared transmittance at each submission; c ~ eta/(2-eta) makes r scale with it.

    Sensitivity only: provider-declared values, not measured here, and the job may
    run after a later calibration (identity SJob105058 waited ~29 min).
    """
    eta = {}
    for cid, s in summaries.items():
        perf = (s.get("declared_at_submission") or {}).get("performances") or {}
        value = perf.get("Transmittance (%)")
        if isinstance(value, (int, float)):
            eta[cid] = value / 100
    out = {"declared_transmittance_at_submission": eta, "corrected_ratios": {}}
    hom = summaries.get("hom")
    for ref in ("identity", "pair_mixing"):
        if ref in summaries and "hom" in eta and ref in eta:
            factor = (eta[ref] / (2 - eta[ref])) / (eta["hom"] / (2 - eta["hom"]))
            raw = hom["coincidence_fraction"]["estimate"] / \
                summaries[ref]["coincidence_fraction"]["estimate"] \
                if summaries[ref]["coincidence_fraction"]["estimate"] else None
            out["corrected_ratios"][ref] = {
                "raw_ratio": raw, "declared_eta_correction_factor": factor,
                "corrected_ratio": raw * factor if raw is not None else None,
                "corrected_visibility": 1 - 2 * raw * factor if raw is not None else None}
    out["status"] = "sensitivity analysis on provider-declared values; not a measurement"
    return out


def analyze(capture_dirs, output):
    """Separate analysis of preserved threshold captures; writes a fresh directory."""
    summaries, sources = {}, {}
    for directory in capture_dirs:
        path = Path(directory) / "threshold-counts.json"
        counts = json.loads(path.read_text())
        s = summarize(counts)
        s["evidence_kind"] = counts["evidence_kind"]
        summaries[s["circuit_id"]] = s
        sources[s["circuit_id"]] = {"file": str(path), "sha256": v1.sha(path)}
        live = Path(directory) / "live-specs.json"
        if live.is_file():
            snapshot = json.loads(live.read_text())
            s["declared_at_submission"] = {"queried_utc": snapshot.get("queried_utc"),
                                           "performances": snapshot.get("performances")}
    checks = {"single_click_mode_distribution": {
        cid: single_click_check(s) for cid, s in summaries.items()}}
    ident = summaries.get("identity")
    if ident:
        checks["identity_routing"] = {
            "two_click_on_expected_pattern_1100": _support(ident, ["1100"], k=2),
            "single_click_in_modes_0_1": _support(ident, ["1000", "0100"], k=1),
            "ideal": "1 and 1 (lossless, threshold)"}
    hom = summaries.get("hom")
    if hom:
        checks["hom_two_click_on_1100"] = _support(hom, ["1100"], k=2)
    if hom and ident:
        checks["hom_coincidence_ratio_vs_identity"] = hom_visibility(hom, ident)
    mix = summaries.get("pair_mixing")
    if mix:
        checks["pair_mixing_two_click_support"] = _support(
            mix, ["1100", "1001", "0110", "0011"], k=2)
        two = {p: c for p, c in mix["patterns"].items() if p.count("1") == 2}
        n = sum(two.values())
        checks["pair_mixing_pattern_fractions"] = {
            p: wilson(two.get(p, 0), n) for p in ("1100", "1001", "0110", "0011")}
        if ident:
            checks["pair_mixing_coincidence_ratio_vs_identity"] = ratio_bounds(
                mix["coincidence_fraction"], ident["coincidence_fraction"])
    if hom and mix:
        checks["hom_coincidence_ratio_vs_pair_mixing"] = hom_visibility(
            hom, mix, extra=["pair_mixing coincidences use all 4 detectors, HOM only modes 0/1"])
    if hom:
        checks["calibration_sensitivity"] = calibration_sensitivity(summaries)
        eta = checks["calibration_sensitivity"]["declared_transmittance_at_submission"]
        refs = [summaries[c] for c in ("identity", "pair_mixing") if c in summaries]
        tests = {}
        for label, group in [(r["circuit_id"], [r]) for r in refs] + (
                [("identity+pair_mixing", refs)] if len(refs) == 2 else []):
            tests[label] = hom_conditional_test(hom, group)
            if all(g["circuit_id"] in eta for g in group) and "hom" in eta:
                tests[label + " (declared-eta corrected)"] = hom_conditional_test(hom, group, eta)
        checks["hom_exact_conditional_tests"] = tests
    report = {"schema": "pbp.lucy-threshold-analysis.v1", "created_utc": _now(),
              "sources": sources, "summaries": summaries, "checks": checks,
              "physical_attempts": None, "pnr": False,
              "limits": ["shots are provider nonempty detections, not emission attempts",
                         "no unconditional/physical TV or per-attempt rate is computed",
                         "events with photons on omitted modes are discarded by the provider",
                         "Wilson intervals assume iid Bernoulli; no drift correction",
                         "calibrations may change between acquisitions (declared values recorded)"],
              "provenance": metadata()}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "analysis.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="Seal one circuit (local, no network)")
    plan.add_argument("--output", required=True, type=Path)
    plan.add_argument("--circuit", choices=CIRCUITS, default="identity")
    plan.add_argument("--max-shots", type=int, default=1000)
    plan.add_argument("--max-samples", type=int, default=1000)
    plan.add_argument("--wall-seconds", type=int, default=1800)
    led = sub.add_parser("ledger-init", help="Create the pilot ledger (local)")
    led.add_argument("--output", required=True, type=Path)
    show = sub.add_parser("ledger-show", help="Print ledger entries (local)")
    show.add_argument("--ledger", required=True, type=Path)
    run = sub.add_parser("run", help="One authorized physical QPU job")
    run.add_argument("--execute-qpu", required=True, action="store_true")
    run.add_argument("--plan", required=True, type=Path)
    run.add_argument("--authorization", required=True, type=Path)
    run.add_argument("--output", required=True, type=Path)
    fet = sub.add_parser("fetch", help="Retrieve an existing job's result; never submits")
    fet.add_argument("--job-id", required=True)
    fet.add_argument("--plan", required=True, type=Path)
    fet.add_argument("--output", required=True, type=Path)
    pre = sub.add_parser("preflight", help="Build the exact job offline in ccc-quantum")
    pre.add_argument("--plan", required=True, type=Path)
    pre.add_argument("--output", required=True, type=Path)
    chk = sub.add_parser("live-check", help="Live specs + pre-submission checks; never submits")
    chk.add_argument("--authorization", required=True, type=Path)
    chk.add_argument("--output", required=True, type=Path)
    sta = sub.add_parser("status", help="Status of an existing job; never submits")
    sta.add_argument("--job-id", required=True)
    ana = sub.add_parser("analyze", help="Analyze preserved captures (local)")
    ana.add_argument("--capture", required=True, type=Path, action="append")
    ana.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    if args.command == "plan":
        path = create_plan(args.output, args.circuit, args.max_shots, args.max_samples,
                           args.wall_seconds)
        result = {"plan": str(path), "sha256": v1.sha(path), "network_used": False}
    elif args.command == "ledger-init":
        result = {"ledger": str(ledger_init(args.output))}
    elif args.command == "ledger-show":
        entries = ledger_entries(args.ledger)
        result = {"entries": entries, "acquisitions": len(entries),
                  "shots_reserved": sum(e["max_shots"] for e in entries)}
    elif args.command == "run":
        result = execute(args.plan, args.authorization, args.output,
                         job_lister=qlmaas_job_ids)
    elif args.command == "fetch":
        result = fetch(args.job_id, args.plan, args.output)
    elif args.command == "preflight":
        result = preflight(args.plan, args.output)
    elif args.command == "live-check":
        result = live_check(args.authorization, args.output)
    elif args.command == "status":
        result = {"job_id": args.job_id, "status": job_status(args.job_id)}
    else:
        result = analyze(args.capture, args.output)["checks"]
    print(json.dumps(result, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()
