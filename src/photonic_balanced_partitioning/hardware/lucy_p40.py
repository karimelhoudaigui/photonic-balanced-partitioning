"""Lucy/TGCC P40 campaign: five sealed P40 circuits + interleaved calibrations.

Threshold detection, connected inputs |1,0,1,0> + PERM(0,2,1,3), exactly as the
2026-11-30 pilot (``lucy_threshold``, unchanged and reused read-only). New here:

* five P40 circuits (Rx(4 atan r) / PERM / two Rx(pi/2)), physical unitary =
  sealed logical unitary x P, SLOS law checked against the sealed P40 archive;
* a campaign manifest: ordered, interleaved jobs (identity, HOM, P40, HOM,
  identity per calibration block), each job a sealed plan;
* one campaign authorization naming the manifest SHA, the TGCC project, the
  shot ceiling and the cost estimate; a campaign ledger (separate from the
  exhausted pilot ledger) enforcing the manifest order and ceilings, counting
  interrupted submissions;
* analysis of captures against the threshold predictions (``p40_threshold``),
  with LaTeX table and figure; ``synthesize`` makes labelled synthetic captures.

Only ``run`` submits. ``plan``, ``preflight``, ``ledger-*``, ``next``,
``synthesize``, ``predict``, ``checkpoint`` and ``analyze`` open no connection; ``live-check``,
``status`` and ``fetch`` read without submitting. See docs/LUCY_P40_CAMPAIGN.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import numpy as np

from . import lucy_tgcc as v1
from . import lucy_threshold as t
from . import offline
from . import p40_threshold as m

PLAN_SCHEMA = "pbp.lucy-plan.v3-p40-campaign"
MANIFEST_SCHEMA = "pbp.lucy-p40-manifest.v1"
AUTH_SCHEMA = "pbp.lucy-p40-authorization.v1"
LEDGER_SCHEMA = "pbp.lucy-p40-ledger.v1"
ANALYSIS_SCHEMA = "pbp.lucy-p40-campaign-analysis.v1"
CIRCUITS = m.CALIBRATION_CIRCUITS + m.P40_CIRCUITS
# Code ceilings; the binding ceilings are the authorization's and the manifest's.
HARD_LIMITS = {"max_shots_each": 10_000, "max_total_shots": 150_000, "max_jobs": 60}
MAX_WALL_SECONDS = 3600


def _block(*jobs):
    return [{"circuit_id": c, "max_shots": n} for c, n in jobs]


# Justification: scripts/lucy_p40_budget.py and docs/LUCY_P40_CAMPAIGN.md section 5.
LEVELS = {
    "minimal": [
        _block(("identity", 1000), ("hom", 3000), ("p40_r1_3", 3000), ("p40_r1_5", 4000),
               ("p40_r0", 2000), ("p40_r1_10", 1000), ("p40_r1_20", 1000),
               ("p40_r1_5", 4000), ("p40_r1_3", 3000), ("hom", 3000), ("identity", 1000)),
    ],
    "recommended": [
        _block(("identity", 1500), ("hom", 2500), ("p40_r1_3", 5000), ("p40_r1_5", 5000),
               ("p40_r0", 2000), ("p40_r1_10", 2000), ("p40_r1_20", 1000),
               ("p40_r1_5", 5000), ("hom", 2500), ("identity", 1500)),
    ] * 2,
}


def _now():
    return datetime.now(UTC).isoformat()


STAMP = v1.ROOT / ".tgcc-sync-stamp"


def sync_stamp(path=None):
    """Parse the tgcc-sync stamp ``<commit>|<date>|<host>[|+N non commité(s)]``.

    At TGCC the code arrives by ``tgcc-sync push`` and git is not used there, so
    a ``.git`` left in the copy has a stale HEAD. When the stamp exists, its
    commit is the source revision.
    """
    path = Path(STAMP if path is None else path)
    if not path.is_file():
        return None
    first = path.read_text(errors="replace")[:500].splitlines()[:1]
    fields = first[0].split("|") if first else []
    commit = fields[0].strip() if fields else ""
    if len(commit) != 40 or any(ch not in "0123456789abcdef" for ch in commit):
        return {"raw": first[0] if first else "", "valid": False}
    return {"commit": commit, "pushed": fields[1].strip() if len(fields) > 1 else None,
            "from_host": fields[2].strip() if len(fields) > 2 else None,
            "uncommitted": fields[3].strip() if len(fields) > 3 else None, "valid": True}


def metadata():
    base = t.metadata()
    stamp = sync_stamp()
    if stamp is not None:
        base = base | {"git_commit_of_local_repository_ignored": base.get("git_commit"),
                       "tgcc_sync_stamp": stamp}
        if stamp["valid"]:
            base |= {"git_commit": stamp["commit"],
                     "git_commit_source": ".tgcc-sync-stamp (code pushed by tgcc-sync"
                     + (", with uncommitted files" if stamp["uncommitted"] else "") + ")"}
        else:
            base |= {"git_commit": None, "git_commit_source": "invalid .tgcc-sync-stamp"}
    return base | {"p40_campaign_module_sha256": v1.sha(__file__),
                   "p40_threshold_module_sha256": v1.sha(m.__file__)}


# ---------------------------------------------------------------- design
def _p40_design(circuit_id):
    sealed = m.sealed_p40_circuits()[circuit_id]
    rec, logical_u = sealed["record"], sealed["unitary"]
    logical_gates = m.p40_logical_gates(sealed["r"])
    gates = t.physical_gates(logical_gates)
    u = offline.recipe_unitary(gates)
    p = offline.local_perceval()
    circuit = offline.compile_recipe(gates)
    compile_error = offline.phase_error(u, np.asarray(circuit.compute_unitary(), complex))
    routing = np.eye(4)[:, t.INPUT_ROUTING["permutation"]]
    composition_error = float(np.max(np.abs(u - logical_u @ routing)))
    backend = p.SLOSBackend()
    backend.set_circuit(circuit)
    backend.set_input_state(p.BasicState(t.PHYSICAL_INPUT))
    dist = backend.prob_distribution()
    ideal = {tuple(r["occupation"]): float(r["probability"]) for r in rec["ideal_bosonic_law"]}
    dist_law = {tuple(r["occupation"]): float(r["probability"])
                for r in rec["ideal_distinguishable_pair_law"]}
    law_error = max(abs(float(dist.get(p.BasicState(list(s)), 0)) - v) for s, v in ideal.items())
    if max(compile_error, composition_error, law_error) > 1e-10:
        raise ArithmeticError("Physical routing does not reproduce the sealed P40 law")
    from perceval.serialization import serialize
    to_rows = lambda law: [{"occupation": list(s), "probability": v} for s, v in law.items()]
    return {
        "circuit_id": circuit_id, "family": "P40", "r": sealed["r"],
        "M_ideal_exact": rec["M_ideal_exact"],
        "logical_input": t.LOGICAL_INPUT, "physical_input": t.PHYSICAL_INPUT,
        "input_routing": t.INPUT_ROUTING, "logical_gates": logical_gates,
        "physical_gates": gates, "physical_unitary": offline.encode_matrix(u),
        "perceval_serialized": serialize(circuit),
        "verification": {"compile_error_up_to_phase": compile_error,
                         "U_phys_minus_U_log_P": composition_error,
                         "slos_physical_vs_sealed_P40_law": law_error},
        "ideal_threshold_lossless": {
            "bosonic": dict(sorted(m.fock_to_clicks(to_rows(ideal)).items())),
            "distinguishable": dict(sorted(m.fock_to_clicks(to_rows(dist_law)).items()))},
        "p40_sealed_sha256": dict(m.P40_HASHES),
    }


def physical_design(circuit_id):
    if circuit_id in m.P40_CIRCUITS:
        return _p40_design(circuit_id)
    if circuit_id in m.CALIBRATION_CIRCUITS:
        return t.physical_design(circuit_id) | {"family": "calibration"}
    raise ValueError(f"Choose one of {CIRCUITS}")


# ---------------------------------------------------------------- plans
def _check_job(max_shots, wall_seconds):
    v1.positive(max_shots, "max_shots", HARD_LIMITS["max_shots_each"])
    v1.positive(wall_seconds, "wall_seconds", MAX_WALL_SECONDS)


def _plan(design, slot, campaign, max_shots, wall_seconds):
    return {"schema": PLAN_SCHEMA, "target": t.TARGET, "route": t.ROUTE,
            "command": "sample_count", "campaign": campaign | {"slot": slot},
            "design": design, "expected_detector": t.EXPECTED_DETECTOR,
            "parameters": dict(t.PARAMETERS), "max_jobs": 1, "max_shots": max_shots,
            "max_samples": max_shots, "wall_seconds": wall_seconds,
            "shot_unit": "provider nonempty detection event; not an emission attempt",
            "observable": "threshold click patterns on the 4 returned modes",
            "physical_attempts": None, "evidence_kind": "local_plan",
            "network_used": False, "authorization": False}


def campaign_plan(output, level="recommended", campaign_id="P40-TGCC-01",
                  wall_seconds=MAX_WALL_SECONDS):
    """Seal every job of a level and the ordered manifest (local, no network)."""
    if level not in LEVELS:
        raise ValueError(f"Level must be one of {sorted(LEVELS)}")
    blocks = LEVELS[level]
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    designs = {cid: physical_design(cid) for cid in CIRCUITS}
    entries, position = [], 0
    for b, block in enumerate(blocks, start=1):
        for job in block:
            position += 1
            _check_job(job["max_shots"], wall_seconds)
            slot = f"{position:02d}-B{b}-{job['circuit_id']}"
            plan = _plan(designs[job["circuit_id"]], slot,
                         {"campaign_id": campaign_id, "level": level, "block": f"B{b}",
                          "position": position}, job["max_shots"], wall_seconds)
            folder = output / "plans" / slot
            folder.mkdir(parents=True)
            v1.write_json(folder / "plan.json", plan)
            entries.append({"position": position, "slot": slot, "block": f"B{b}",
                            "circuit_id": job["circuit_id"], "max_shots": job["max_shots"],
                            "plan": f"plans/{slot}/plan.json",
                            "plan_sha256": v1.sha(folder / "plan.json")})
    totals = {"jobs": len(entries), "shots": sum(e["max_shots"] for e in entries),
              "shots_by_circuit": {c: sum(e["max_shots"] for e in entries
                                          if e["circuit_id"] == c) for c in CIRCUITS},
              "max_shots_each": max(e["max_shots"] for e in entries)}
    if totals["shots"] > HARD_LIMITS["max_total_shots"] or totals["jobs"] > HARD_LIMITS["max_jobs"]:
        raise ValueError("Level exceeds the code ceilings")
    manifest = {"schema": MANIFEST_SCHEMA, "campaign_id": campaign_id, "level": level,
                "target": t.TARGET, "order": "strict: jobs are submitted in position order",
                "entries": entries, "totals": totals, "wall_seconds_each": wall_seconds,
                "network_used": False, "authorization": False, "created_utc": _now()}
    v1.write_json(output / "manifest.json", manifest)
    v1.write_json(output / "provenance.json", metadata())
    return output / "manifest.json"


def read_manifest(path):
    path = Path(path).resolve()
    manifest = json.loads(path.read_text())
    if manifest.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("Not a P40 campaign manifest")
    for e in manifest["entries"]:
        if v1.sha(path.parent / e["plan"]) != e["plan_sha256"]:
            raise ValueError(f"Plan file changed after sealing: {e['slot']}")
    return manifest


def _rounded(obj):
    if isinstance(obj, float):
        return round(obj, 9) + 0.0
    if isinstance(obj, dict):
        return {k: _rounded(v) for k, v in obj.items()
                if k not in ("verification", "perceval_serialized")}
    if isinstance(obj, list):
        return [_rounded(v) for v in obj]
    return obj


def read_plan(path):
    plan = json.loads(Path(path).read_text())
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError("Not a P40 campaign plan")
    cid = (plan.get("design") or {}).get("circuit_id")
    if cid not in CIRCUITS:
        raise ValueError("Unknown circuit")
    fixed = {"target": t.TARGET, "route": t.ROUTE, "command": "sample_count",
             "expected_detector": t.EXPECTED_DETECTOR, "parameters": t.PARAMETERS,
             "max_jobs": 1, "physical_attempts": None, "evidence_kind": "local_plan",
             "network_used": False, "authorization": False}
    for key, value in fixed.items():
        if offline.canonical(plan.get(key)) != offline.canonical(value):
            raise ValueError(f"Unsupported or modified plan field: {key}")
    if offline.canonical(_rounded(plan["design"])) != offline.canonical(
            _rounded(physical_design(cid))):
        raise ValueError("Plan design differs from the sealed circuit")
    _check_job(plan.get("max_shots"), plan.get("wall_seconds"))
    if plan.get("max_samples") != plan["max_shots"]:
        raise ValueError("max_samples must equal max_shots")
    return plan


# ---------------------------------------------------------------- authorization
CONFIRMATIONS = t.CONFIRMATIONS + ("interleaving_order_reviewed", "budget_justification_reviewed",
                                   "cost_reviewed")
AUTH_TEXT = ("operator", "approval_reference", "capability_evidence", "expected_provider_name",
             "campaign_ledger", "tgcc_project", "cost_estimate")


def check_authorization(path, manifest_path):
    auth = json.loads(Path(path).read_text())
    manifest = read_manifest(manifest_path)
    if (auth.get("schema") != AUTH_SCHEMA or auth.get("authorized") is not True
            or auth.get("target") != t.TARGET
            or auth.get("manifest_sha256") != v1.sha(manifest_path)):
        raise ValueError("An explicit authorization for this exact campaign manifest is required")
    for key in ("max_total_shots", "max_jobs", "max_shots_each"):
        v1.positive(auth.get(key), key, HARD_LIMITS[key])
    if authorized_prefix(auth, manifest)["through_position"] == 0:
        raise ValueError("Authorization ceilings cover no manifest job")
    if auth.get("expected_detector") != t.EXPECTED_DETECTOR:
        raise ValueError("Authorization must name the reviewed detector type")
    for key in CONFIRMATIONS:
        if auth.get(key) is not True:
            raise ValueError("Operator confirmation required: " + key)
    for key in AUTH_TEXT:
        if not isinstance(auth.get(key), str) or not auth[key].strip() or "REPLACE" in auth[key]:
            raise ValueError("Specify " + key)
    return auth, manifest


def authorized_prefix(auth, manifest):
    """Longest manifest prefix within the authorization ceilings (staged campaigns).

    An authorization may cover only the first block(s): jobs are strictly
    ordered, so the authorized jobs are positions 1..k. Extending the campaign
    needs a new authorization file with higher ceilings (its SHA is recorded
    with every submission).
    """
    shots = jobs = 0
    blocks = []
    for e in manifest["entries"]:
        if (jobs + 1 > auth["max_jobs"] or e["max_shots"] > auth["max_shots_each"]
                or shots + e["max_shots"] > auth["max_total_shots"]):
            break
        shots, jobs = shots + e["max_shots"], jobs + 1
        blocks.append(e["block"])
    entries = manifest["entries"]
    on_boundary = jobs in (0, len(entries)) or entries[jobs]["block"] != entries[jobs - 1]["block"]
    return {"through_position": jobs, "shots": shots, "complete": jobs == len(entries),
            "ends_on_block_boundary": on_boundary, "blocks": sorted(set(blocks))}


# ---------------------------------------------------------------- ledger
def ledger_init(path, manifest_path):
    manifest = read_manifest(manifest_path)
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)
    v1.write_json(path / "ledger.json", {
        "schema": LEDGER_SCHEMA, "manifest_sha256": v1.sha(manifest_path),
        "campaign_id": manifest["campaign_id"],
        "limits": {"max_jobs": manifest["totals"]["jobs"],
                   "max_total_shots": manifest["totals"]["shots"]},
        "created_utc": _now()})
    return path


def ledger_entries(path, manifest_sha=None):
    header = json.loads((Path(path) / "ledger.json").read_text())
    if header.get("schema") != LEDGER_SCHEMA:
        raise ValueError("Unexpected campaign ledger (the pilot ledger cannot be reused)")
    if manifest_sha is not None and header["manifest_sha256"] != manifest_sha:
        raise ValueError("Ledger belongs to another manifest")
    entries = [json.loads(p.read_text()) for p in sorted(Path(path).glob("entry-*.json"))]
    return header, entries


def next_entry(manifest, entries):
    done = {e["plan_sha256"] for e in entries}
    for e in manifest["entries"]:
        if e["plan_sha256"] not in done:
            return e
    return None


def ledger_check(path, manifest, manifest_sha, plan_sha, max_shots):
    header, entries = ledger_entries(path, manifest_sha)
    if any(e["plan_sha256"] == plan_sha for e in entries):
        raise ValueError("This plan is already in the ledger; inspect its job, do not resubmit")
    expected = next_entry(manifest, entries)
    if expected is None or expected["plan_sha256"] != plan_sha:
        raise ValueError("Out of order: next manifest job is "
                         + (expected["slot"] if expected else "none (campaign complete)"))
    if len(entries) >= header["limits"]["max_jobs"]:
        raise ValueError("Campaign job limit reached")
    if sum(e["max_shots"] for e in entries) + max_shots > header["limits"]["max_total_shots"]:
        raise ValueError("Campaign cumulative shot limit would be exceeded")
    return entries


def ledger_claim(path, entry):
    _, entries = ledger_entries(path)
    target = Path(path) / f"entry-{len(entries) + 1:02d}.json"
    v1.write_json(target, entry)
    return target


# ---------------------------------------------------------------- remote paths
def execute(plan_path, authorization, manifest_path, output, *,
            runtime_factory=v1.load_runtime, evidence_kind="hardware_threshold_capture",
            job_lister=None):
    """One authorized job of the manifest. The only submission in this module."""
    plan_path, manifest_path = Path(plan_path).resolve(), Path(manifest_path).resolve()
    plan = read_plan(plan_path)
    auth, manifest = check_authorization(authorization, manifest_path)
    plan_sha, manifest_sha = v1.sha(plan_path), v1.sha(manifest_path)
    if plan_sha not in {e["plan_sha256"] for e in manifest["entries"]}:
        raise ValueError("Plan is not in the authorized manifest")
    prefix = authorized_prefix(auth, manifest)
    if plan["campaign"]["position"] > prefix["through_position"]:
        raise ValueError("Job beyond the authorized prefix (positions 1.."
                         f"{prefix['through_position']}); a new authorization is required")
    ledger = Path(auth["campaign_ledger"])
    ledger_check(ledger, manifest, manifest_sha, plan_sha, plan["max_shots"])
    claim_path = plan_path.parent / "submission-claim.json"
    if claim_path.exists():
        raise FileExistsError("Plan already claimed; inspect that job instead of resubmitting")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "request.json", {
        "plan": plan, "plan_sha256": plan_sha, "manifest_sha256": manifest_sha,
        "authorization_sha256": v1.sha(authorization), "operator": auth["operator"],
        "approval_reference": auth["approval_reference"], "tgcc_project": auth["tgcc_project"],
        "capability_evidence": auth["capability_evidence"], "provenance": metadata()})
    stage, before = "before_remote_contact", None
    try:
        with v1.bounded_wait(plan["wall_seconds"]):
            pcvl, helper, factory = runtime_factory()
            experiment, _ = t.build_experiment(pcvl, plan)
            job = helper.make_job("sample_count", experiment, params=dict(t.PARAMETERS),
                                  max_shots=plan["max_shots"], max_samples=plan["max_samples"])
            job.dump(str(output / "request.job"))
            stage = "querying_live_specs"
            qpu = factory()
            snapshot = t.live_snapshot(qpu, helper)
            v1.write_json(output / "live-specs.json", t.serializable_snapshot(snapshot))
            t.check_live(snapshot, auth)
            ledger_check(ledger, manifest, manifest_sha, plan_sha, plan["max_shots"])
            entry = {"plan_sha256": plan_sha, "slot": plan["campaign"]["slot"],
                     "circuit_id": plan["design"]["circuit_id"], "max_shots": plan["max_shots"],
                     "output": str(output), "created_utc": _now(),
                     "status": "submission_may_have_occurred_do_not_retry"}
            v1.write_json(claim_path, entry)
            entry_path = ledger_claim(ledger, entry)
            before = t._jobs_record(output, "jobs-before-submit.json", job_lister)
            stage = "submission_may_have_occurred"
            pending = qpu.submit(job)  # The only hardware submission in this module.
            identifiers = t.job_identifiers(pending)
            v1.write_json(output / "job-identifiers.json",
                          identifiers | {"ledger_entry": entry_path.name})
            print("SUBMITTED job identifiers: " + json.dumps(identifiers),
                  file=sys.stderr, flush=True)
            stage = "waiting_for_existing_job"
            result = pending.join() if callable(getattr(pending, "join", None)) else pending
            stage = "preserving_native_result"
            return t._preserve_result(result, helper, plan, output, evidence_kind)
    except BaseException as exc:
        if stage in ("submission_may_have_occurred", "waiting_for_existing_job"):
            t._jobs_record(output, "jobs-after-interruption.json", job_lister, before=before)
        v1.write_json(output / "interruption.json", {
            "stage": stage, "exception_type": type(exc).__name__,
            "message": str(exc)[:500], "automatic_retry": False, "created_utc": _now(),
            "instruction": "Use `fetch` with the job id; never infer that no job was submitted"})
        raise


def preflight(plan_path, output, *, runtime_factory=None):
    """Build the exact job offline (ccc-quantum): no QPU object, no submit."""
    plan = read_plan(plan_path)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    if runtime_factory is None:
        import perceval as pcvl
        from perceval_interop import MyQLMHelper as helper
    else:
        pcvl, helper, _ = runtime_factory()
    experiment, error = t.build_experiment(pcvl, plan)
    job = helper.make_job("sample_count", experiment, params=dict(t.PARAMETERS),
                          max_shots=plan["max_shots"], max_samples=plan["max_samples"])
    job.dump(str(output / "request.job"))
    report = {"plan_sha256": v1.sha(plan_path), "slot": plan["campaign"]["slot"],
              "installed_unitary_error": error,
              "input_state": [int(n) for n in experiment.input_state],
              "network_used": False, "submit_called": False, "provenance": metadata()}
    v1.write_json(output / "preflight.json", report)
    return report


def preflight_all(manifest_path, output, *, runtime_factory=None):
    manifest = read_manifest(manifest_path)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    reports = [preflight(Path(manifest_path).resolve().parent / e["plan"], output / e["slot"],
                         runtime_factory=runtime_factory) for e in manifest["entries"]]
    worst = max(r["installed_unitary_error"] for r in reports)
    summary = {"manifest_sha256": v1.sha(manifest_path), "jobs": len(reports),
               "max_installed_unitary_error": worst,
               "verdict": "PASS" if worst <= 1e-10 else "FAIL",
               "network_used": False, "submit_called": False}
    v1.write_json(output / "preflight-summary.json", summary)
    return summary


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
    return t._preserve_result(result, helper, plan, output, evidence_kind)


# ---------------------------------------------------------------- synthetic data
def synthesize(manifest_path, output, *, seed=20261201, x=0.88, eta=0.0282,
               asymmetry=(1.0, 1.13, 1.0, 1.0), tau_ratio=1.0, dark=1e-4,
               block_drift=0.9):
    """Labelled synthetic captures for every manifest job (never hardware evidence)."""
    manifest = read_manifest(manifest_path)
    blocks = sorted({e["block"] for e in manifest["entries"]})
    truth = m.scenario(eta, x, asymmetry, tau_ratio, dark,
                       {b: block_drift ** i for i, b in enumerate(blocks)})
    rng = np.random.default_rng(seed)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    for e in manifest["entries"]:
        counts = m.simulate_counts(truth, e["circuit_id"], e["block"], e["max_shots"], rng)
        rows = [{"state": [int(ch) for ch in k], "count": int(c)}
                for k, c in zip(m.NONEMPTY, counts) if c]
        folder = output / e["slot"]
        folder.mkdir()
        v1.write_json(folder / "threshold-counts.json", {
            "schema": t.COUNTS_SCHEMA, "evidence_kind": "local_synthetic",
            "circuit_id": e["circuit_id"], "physical_input": t.PHYSICAL_INPUT,
            "logical_input": t.LOGICAL_INPUT, "rows": rows, "total": int(counts.sum()),
            "physical_attempts": None, "states_with_value_above_one": 0})
        v1.write_json(folder / "request.json", {"plan_sha256": e["plan_sha256"],
                                                "synthetic": True})
    v1.write_json(output / "synthetic-truth.json", {
        "evidence_kind": "local_synthetic", "seed": seed, "params": truth.as_dict(),
        "manifest_sha256": v1.sha(manifest_path), "warning": "synthetic; not QPU data"})
    return output


# ---------------------------------------------------------------- checkpoint
# Technical go/no-go between jobs, fixed before the campaign (docs/LUCY_P40_READINESS.md).
# It never looks at the P40 two-click success fraction q, so stopping on it cannot
# bias the pre-registered test (no optional stopping on the outcome).
CHECKPOINT_RULES = {
    "min_declared_transmittance_percent": 2.0,     # below: shots needed x 2.82/eta, stop
    "max_crosstalk_fraction_calibration": 0.01,    # clicks on modes 2/3 for identity/HOM
    "min_identity_two_click_on_1100": 0.8,         # when >= 10 two-click events
    "min_single_share_p40_mode": 0.05,             # every mode must receive singles
    "coincidence_ratio_to_declared": (0.4, 2.5),   # c / (eta/(2-eta)): outside -> CHECK
    "hom_dip_p_value": 0.05,                       # one-sided, HOM vs identity
}


def _declared_transmittance(directory):
    path = Path(directory) / "live-specs.json"
    if not path.is_file():
        return None
    perf = json.loads(path.read_text()).get("performances") or {}
    value = perf.get("Transmittance (%)")
    return float(value) if isinstance(value, (int, float)) else None


def _declared_g2(directory):
    path = Path(directory) / "live-specs.json"
    if not path.is_file():
        return None
    value = (json.loads(path.read_text()).get("performances") or {}).get("g2 (%)")
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) \
        else None


def noise_setting(sources, *, g2_sensitivity=False, epsilon=None):
    """Noise photon per input for the analysis, with its justification.

    Primary pre-registered analysis: 0. Secondary g2 sensitivity analysis
    (docs/LUCY_P40_CAMPAIGN.md §4): epsilon = mean declared g2 / 2 over the
    analysed jobs, read from each capture's live-specs.json. An explicit
    epsilon overrides (stated as such in the report).
    """
    declared = {s["slot"]: _declared_g2(s["directory"]) for s in sources}
    if epsilon is not None and g2_sensitivity:
        raise ValueError("Choose either --g2-sensitivity or --noise-epsilon")
    if epsilon is not None:
        eps, role = float(epsilon), "secondary: explicit noise photon probability"
    elif g2_sensitivity:
        values = [v for v in declared.values() if v is not None]
        if len(values) != len(declared):
            raise ValueError("g2 sensitivity needs a declared g2 for every analysed job")
        eps, role = sum(values) / len(values) / 200.0, \
            "secondary: g2 sensitivity, epsilon = mean declared g2 / 2"
    else:
        eps, role = 0.0, "primary: pre-registered, no noise photon"
    if not 0.0 <= eps < 0.1:
        raise ValueError(f"Noise photon probability {eps} outside [0, 0.1)")
    return (eps, eps), {"analysis_role": role, "noise_photon_per_input": eps,
                        "declared_g2_percent_by_job": declared}


def checkpoint(manifest_path, capture_dirs, *, rules=CHECKPOINT_RULES):
    """Per-job technical checks on the captures so far: GO, CHECK or STOP (local).

    STOP: declared transmittance below the floor, calibration crosstalk, broken
    identity routing, a P40 mode receiving no singles. CHECK (human look, may
    continue): coincidence rate far from the declared transmittance, HOM dip not
    yet significant. The P40 success fraction q is deliberately not inspected.
    """
    from scipy.stats import binom
    _, data, sources = load_captures(manifest_path, capture_dirs)
    jobs = []
    identity = [it["counts"] for it in data if it["circuit_id"] == "identity"]
    identity_n = float(sum(c.sum() for c in identity))
    identity_c2 = float(sum(c[[m.NONEMPTY.index(k) for k in m.PAIRS]].sum() for c in identity))
    for item, src in zip(data, sources):
        law = m.law_dict(item["counts"])
        n = float(item["counts"].sum())
        c2 = sum(law[k] for k in m.PAIRS)
        singles = [law[k] for k in ("1000", "0100", "0010", "0001")]
        eta = _declared_transmittance(src["directory"])
        stop, check = [], []
        if eta is not None and eta < rules["min_declared_transmittance_percent"]:
            stop.append(f"declared transmittance {eta} % < "
                        f"{rules['min_declared_transmittance_percent']} %")
        cid = item["circuit_id"]
        if cid in m.CALIBRATION_CIRCUITS:
            stray = sum(v for k, v in law.items() if k[2] == "1" or k[3] == "1") / n
            if stray > rules["max_crosstalk_fraction_calibration"]:
                stop.append(f"{stray:.3%} of events click modes 2/3 (calibration circuit)")
        if (cid == "identity" and c2 >= 10
                and law["1100"] / c2 < rules["min_identity_two_click_on_1100"]):
            stop.append(f"identity: only {law['1100']:.0f}/{c2:.0f} two-click events on 1100")
        if cid in m.P40_CIRCUITS and sum(singles):
            low = [i for i, s in enumerate(singles) if s / sum(singles)
                   < rules["min_single_share_p40_mode"]]
            if low:
                stop.append(f"P40 routing: modes {low} receive < "
                            f"{rules['min_single_share_p40_mode']:.0%} of singles")
        if eta is not None and n:
            e = eta / 100
            ratio = (c2 / n) / (e / (2 - e))
            lo, hi = rules["coincidence_ratio_to_declared"]
            if cid in ("identity", "p40_r0") and not lo <= ratio <= hi:
                check.append(f"coincidence fraction {c2 / n:.4f} is {ratio:.2f} x eta/(2-eta)")
        if cid == "hom" and identity_c2:
            # Distinguishable photons: HOM coincidence rate = identity rate / 2.
            # Given the total, C_hom ~ Binomial(total, (n/2) / (n/2 + n_identity)).
            share = (n / 2) / (n / 2 + identity_n)
            p_dip = float(binom.cdf(int(c2), int(c2 + identity_c2), share))
            if p_dip > rules["hom_dip_p_value"]:
                check.append(f"HOM dip not significant yet (p = {p_dip:.3f})")
        jobs.append({"slot": item["slot"], "circuit_id": cid, "nonempty_events": int(n),
                     "two_click_events": int(c2),
                     "single_click_shares": [round(s / sum(singles), 4) if sum(singles) else None
                                             for s in singles],
                     "declared_transmittance_percent": eta,
                     "verdict": "STOP" if stop else "CHECK" if check else "GO",
                     "reasons": stop + check})
    worst = ("STOP" if any(j["verdict"] == "STOP" for j in jobs) else
             "CHECK" if any(j["verdict"] == "CHECK" for j in jobs) else "GO")
    return {"verdict": worst, "jobs": jobs, "rules": rules,
            "inspects_p40_success_fraction": False, "network_used": False}


# ---------------------------------------------------------------- analysis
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
        counts = json.loads(counts_path.read_text())
        if counts.get("schema") != t.COUNTS_SCHEMA or counts["circuit_id"] != entry["circuit_id"]:
            raise ValueError(f"Counts in {directory} do not match their plan")
        if counts.get("states_with_value_above_one"):
            raise ValueError("Non-threshold values in counts; refuse to relabel")
        patterns = {}
        for row in counts["rows"]:
            key = "".join(map(str, t.clicks(row["state"])))
            if key != "0000":
                patterns[key] = patterns.get(key, 0) + row["count"]
        data.append({"circuit_id": entry["circuit_id"], "block": entry["block"],
                     "slot": entry["slot"], "counts": m.capture_counts(patterns)})
        sources.append({"slot": entry["slot"], "directory": str(directory),
                        "evidence_kind": counts["evidence_kind"],
                        "threshold_counts_sha256": v1.sha(counts_path)})
    if len({s["slot"] for s in sources}) != len(sources):
        raise ValueError("The same manifest job was supplied twice")
    return manifest, data, sources


def analyze(manifest_path, capture_dirs, output, *, bootstrap=200, seed=20261201,
            figure=True, g2_sensitivity=False, epsilon=None):
    manifest, data, sources = load_captures(manifest_path, capture_dirs)
    kinds = sorted({s["evidence_kind"] for s in sources})
    hardware = kinds == ["hardware_threshold_capture"]
    noise, role = noise_setting(sources, g2_sensitivity=g2_sensitivity, epsilon=epsilon)
    result = m.analyze_campaign(data, bootstrap=bootstrap, seed=seed, noise=noise)
    missing = [e["slot"] for e in manifest["entries"]
               if e["slot"] not in {s["slot"] for s in sources}]
    report = {"schema": ANALYSIS_SCHEMA, "created_utc": _now(),
              "evidence_kinds": kinds,
              "label": "HARDWARE" if hardware else "SYNTHETIC OR MIXED: NOT QPU EVIDENCE",
              "manifest_sha256": v1.sha(manifest_path), "sources": sources,
              "missing_manifest_jobs": missing, "physical_attempts": None, "pnr": False,
              "analysis_setting": role, "analysis": result, "provenance": metadata()}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "analysis.json", report)
    (output / "table_p40_qpu.tex").write_text(latex_table(report))
    (output / "table_p40_qpu.md").write_text(markdown_table(report))
    if figure:
        try:
            make_figure(report, output / "fig_p40_qpu.pdf")
            make_figure(report, output / "fig_p40_qpu.png")
        except ImportError as exc:  # ccc-quantum may lack matplotlib
            (output / "figure-skipped.txt").write_text(f"matplotlib unavailable: {exc}\n")
    return report


def _fmt(v, digits=3):
    return "--" if v is None else f"{v:.{digits}f}"


def table_rows(report):
    rows = []
    per = report["analysis"]["per_circuit"]
    for cid in m.P40_CIRCUITS:
        if cid not in per:
            continue
        row = per[cid]
        meas, pred = row["measured"], row["predicted"]
        q_m, q_p = meas["success_fraction_given_two_clicks"], pred[
            "success_fraction_given_two_clicks"]
        rho_m = meas.get("coincidence_ratio_to_r0", {})
        rho_p = pred.get("coincidence_ratio_to_r0", {})
        comp = row.get("comparison", {})
        rows.append({"circuit": cid, "r": m.P40_R[cid], "M": float(m.m_ideal(m.P40_R[cid])),
                     "N": meas["nonempty_events"], "C2": meas["two_click_events"],
                     "q_pred": q_p["estimate"], "q_pred_low": q_p["low"],
                     "q_pred_high": q_p["high"], "q_meas": q_m["estimate"],
                     "q_meas_low": q_m["low"], "q_meas_high": q_m["high"],
                     "q_x0": comp.get("distinguishable_x0_success_fraction"),
                     "rho_pred": rho_p.get("estimate"), "rho_pred_low": rho_p.get("low"),
                     "rho_pred_high": rho_p.get("high"), "rho_meas": rho_m.get("estimate"),
                     "rho_meas_low": rho_m.get("low"), "rho_meas_high": rho_m.get("high"),
                     "z": comp.get("z_success_fraction")})
    return rows


def _interval(est, lo, hi, digits=3):
    return f"{_fmt(est, digits)} [{_fmt(lo, digits)}, {_fmt(hi, digits)}]"


def latex_table(report):
    a = report["analysis"]
    x_hom = a["stage1_calibration"]
    xb = x_hom["x_hom_bootstrap"]
    xp = a["x_from_p40_only_profile"] or {}
    lines = [
        "% Generated by lucy_p40 analyze; do not edit by hand.",
        f"% Evidence: {report['label']} ({', '.join(report['evidence_kinds'])})",
        "\\begin{table}[t]\\centering\\small",
        "\\begin{tabular}{lrrrcccr}", "\\hline",
        ("$r$ & $N$ & $C_2$ & $q_{x=0}$ & $q$ predicted & $q$ measured & "
         "$c_r/c_0$ measured & $z$\\\\"), "\\hline"]
    for row in table_rows(report):
        lines.append(" & ".join([
            f"${row['r']}$", str(row["N"]), str(row["C2"]), _fmt(row["q_x0"]),
            _interval(row["q_pred"], row["q_pred_low"], row["q_pred_high"]),
            _interval(row["q_meas"], row["q_meas_low"], row["q_meas_high"]),
            _interval(row["rho_meas"], row["rho_meas_low"], row["rho_meas_high"], 2),
            _fmt(row["z"], 2)]) + "\\\\")
    glob = a["global_success_fraction_test"]
    label = "" if report["label"] == "HARDWARE" else " \\textbf{Synthetic data, not QPU.}"
    lines += ["\\hline", "\\end{tabular}",
              "\\caption{P40 circuits on the TGCC photonic QPU, threshold detection." + label
              + " $N$: nonempty events; $C_2$: two-click events; $q$: fraction of two-click "
              "events on the optimal patterns 1100/0011. Predictions use only the "
              f"calibration stage ($x_{{\\rm HOM}}={_fmt(x_hom['params']['x'], 2)}$, 95\\,\\% "
              f"bootstrap [{_fmt(xb['low'], 2)}, {_fmt(xb['high'], 2)}]) and per-mode "
              "efficiencies from single clicks; brackets are 95\\,\\% bootstrap bands "
              "(prediction) and Clopper--Pearson intervals (measurement). "
              f"$x$ fitted on P40 alone: {_fmt(xp.get('estimate'), 2)} "
              f"[{_fmt(xp.get('low'), 2)}, {_fmt(xp.get('high'), 2)}]. "
              f"Global $\\chi^2={_fmt(glob['chi2'], 2)}$ for {glob['dof']} dof.}}",
              "\\label{tab:p40qpu}", "\\end{table}", ""]
    return "\n".join(lines)


def markdown_table(report):
    out = [f"Evidence: **{report['label']}**", "",
           ("| r | N | C2 | q (x=0) | q predicted [95 %] | q measured [95 %] | "
            "c_r/c_0 predicted | c_r/c_0 measured [95 %] | z |"),
           "|---|---|---|---|---|---|---|---|---|"]
    for row in table_rows(report):
        out.append(f"| {row['r']} | {row['N']} | {row['C2']} | {_fmt(row['q_x0'])} | "
                   f"{_interval(row['q_pred'], row['q_pred_low'], row['q_pred_high'])} | "
                   f"{_interval(row['q_meas'], row['q_meas_low'], row['q_meas_high'])} | "
                   f"{_fmt(row['rho_pred'], 2)} | "
                   f"{_interval(row['rho_meas'], row['rho_meas_low'], row['rho_meas_high'], 2)} "
                   f"| {_fmt(row['z'], 2)} |")
    return "\n".join(out) + "\n"


PRED, MEAS, REF = "#257de0", "#f47230", "#666666"


def make_figure(report, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = table_rows(report)
    params = report["analysis"]["stage1_calibration"]["params"]
    base = m.Params(params["x"], params["d"], params["tau_ratio_input1_over_input0"],
                    params["dark"])
    grid = np.linspace(0, 1 / 3, 61)
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), constrained_layout=True)
    for ax, key, ylabel in ((axes[0], "q", "two-click success fraction $q$"),
                            (axes[1], "rho", "coincidence ratio $c_r/c_0$")):
        for xv, style, lab in ((0.0, "--", "$x=0$"), (1.0, ":", "$x=1$")):
            curve = []
            ref = m.observables_from_law(m.conditional(
                base.law(m.REFERENCE_CIRCUIT, x=xv)))["coincidence_fraction"]
            for r in grid:
                u = m.gates_unitary(m.p40_logical_gates(r))
                o = m.observables_from_law(m.conditional(
                    m.click_law(u, xv, base.tau, base.d, base.dark)))
                curve.append(o["success_fraction_given_two_clicks"] if key == "q"
                             else o["coincidence_fraction"] / ref)
            ax.plot([float(m.m_ideal(r)) for r in grid], curve, style, color=REF, lw=1.2,
                    label=lab)
        xs = [row["M"] for row in rows]
        for color, kind, marker, offset in ((PRED, "pred", "o", -0.004), (MEAS, "meas", "s",
                                                                           0.004)):
            ys = [row[f"{key}_{kind}"] for row in rows]
            pts = [(x + offset, y, row[f"{key}_{kind}_low"], row[f"{key}_{kind}_high"])
                   for x, y, row in zip(xs, ys, rows) if y is not None]
            if not pts:
                continue
            px, py, lo, hi = map(np.array, zip(*[(a, b, c if c is not None else b,
                                                   d if d is not None else b)
                                                  for a, b, c, d in pts]))
            lo, hi = np.minimum(lo, py), np.maximum(hi, py)  # percentile band may miss y
            ax.errorbar(px, py, yerr=[py - lo, hi - py], fmt=marker, ms=6, color=color,
                        lw=2, capsize=0, label="prediction" if kind == "pred" else "measured")
        ax.set_xlabel(r"$M_{\rm ideal}=2c^2s^2$")
        ax.set_ylabel(ylabel)
        ax.grid(alpha=0.25, lw=0.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].legend(frameon=False, fontsize=8)
    if report["label"] != "HARDWARE":
        fig.suptitle("SYNTHETIC DATA - NOT QPU EVIDENCE", fontsize=9, color=REF)
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- predictions
def predictions(output, x_values=(0.0, 0.5, 0.85, 0.9, 1.0)):
    """Planning predictions in click patterns for the five circuits (local)."""
    table = m.prediction_table(x_values)
    sealed = []
    circuits = m.sealed_p40_circuits()
    for cell in m.sealed_p40_cells():
        cid = next(k for k, v in m.P40_R.items() if v == cell["r"])
        eta, x = float(Fraction(cell["eta"])), float(Fraction(cell["x"]))
        model = m.click_law(circuits[cid]["unitary"], x, (1, 1), [eta] * 4)
        archived = m.fock_to_clicks(cell["noisy_partial_law"])
        err = max(abs(model[int(k, 2)] - archived.get(k, 0.0)) for k in m.PATTERNS)
        sealed.append({"cell_id": cell["cell_id"], "circuit_id": cid,
                       "max_abs_error_model_vs_archived_click_map": err,
                       "archived_click_law": archived,
                       "sealed_predictions": cell["predictions_exact"],
                       "measurable_with_threshold": m.observables_from_law(
                           {k: archived.get(k, 0.0) / (1 - archived.get("0000", 0.0))
                            for k in m.NONEMPTY}) if archived.get("0000", 0.0) < 1 else None})
    worst = max(s["max_abs_error_model_vs_archived_click_map"] for s in sealed)
    if worst > 1e-10:
        raise ArithmeticError("Click model disagrees with the sealed P40 laws")
    out = {"schema": "pbp.lucy-p40-threshold-predictions.v1", "created_utc": _now(),
           "sealed_cells_mapped_to_clicks": sealed, "max_sealed_error": worst,
           "planning_scenarios": table, "model_assumptions": list(m.MODEL_ASSUMPTIONS),
           "not_measurable_with_threshold_detection": m.UNMEASURABLE,
           "status": "predictions; no measurement", "provenance": metadata()}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    v1.write_json(output / "predictions.json", out)
    return out


# ---------------------------------------------------------------- CLI
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="Seal all jobs of a level and the manifest (local)")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--level", choices=sorted(LEVELS), default="recommended")
    p.add_argument("--campaign-id", default="P40-TGCC-01")
    p.add_argument("--wall-seconds", type=int, default=MAX_WALL_SECONDS)
    p = sub.add_parser("predict", help="Threshold predictions from the sealed laws (local)")
    p.add_argument("--output", required=True, type=Path)
    p = sub.add_parser("preflight", help="Build every job offline in ccc-quantum")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p = sub.add_parser("ledger-init", help="Create the campaign ledger (local)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p = sub.add_parser("next", help="Next job to run and ledger totals (local)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--ledger", required=True, type=Path)
    p = sub.add_parser("check-authorization", help="Validate the authorization (local)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--authorization", required=True, type=Path)
    p = sub.add_parser("live-check", help="Live specs + pre-submission checks; never submits")
    p.add_argument("--authorization", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p = sub.add_parser("run", help="Submit ONE authorized manifest job to the QPU")
    p.add_argument("--execute-qpu", required=True, action="store_true")
    p.add_argument("--plan", required=True, type=Path)
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--authorization", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p = sub.add_parser("status", help="Status of an existing job; never submits")
    p.add_argument("--job-id", required=True)
    p = sub.add_parser("fetch", help="Retrieve an existing job's result; never submits")
    p.add_argument("--job-id", required=True)
    p.add_argument("--plan", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p = sub.add_parser("synthesize", help="Labelled synthetic captures (local, not QPU)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--seed", type=int, default=20261201)
    p.add_argument("--x", type=float, default=0.88)
    p = sub.add_parser("checkpoint", help="Technical GO/CHECK/STOP on captures so far (local)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--capture", required=True, type=Path, action="append")
    p = sub.add_parser("analyze", help="Analyze captures: JSON, LaTeX table, figure (local)")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--capture", required=True, type=Path, action="append")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--bootstrap", type=int, default=200)
    p.add_argument("--no-figure", action="store_true")
    p.add_argument("--g2-sensitivity", action="store_true",
                   help="secondary analysis: noise photon = mean declared g2 / 2")
    p.add_argument("--noise-epsilon", type=float, default=None,
                   help="secondary analysis with an explicit noise photon probability")
    args = parser.parse_args(argv)
    if args.command == "plan":
        path = campaign_plan(args.output, args.level, args.campaign_id, args.wall_seconds)
        result = {"manifest": str(path), "sha256": v1.sha(path),
                  "totals": json.loads(path.read_text())["totals"], "network_used": False}
    elif args.command == "predict":
        result = {"max_sealed_error": predictions(args.output)["max_sealed_error"]}
    elif args.command == "preflight":
        result = preflight_all(args.manifest, args.output)
    elif args.command == "ledger-init":
        result = {"ledger": str(ledger_init(args.output, args.manifest))}
    elif args.command == "next":
        manifest = read_manifest(args.manifest)
        header, entries = ledger_entries(args.ledger, v1.sha(args.manifest))
        nxt = next_entry(manifest, entries)
        result = {"next": nxt, "jobs_claimed": len(entries),
                  "shots_reserved": sum(e["max_shots"] for e in entries),
                  "limits": header["limits"]}
    elif args.command == "check-authorization":
        auth, manifest = check_authorization(args.authorization, args.manifest)
        result = {"verdict": "PASS", "totals": manifest["totals"],
                  "authorized_prefix": authorized_prefix(auth, manifest),
                  "tgcc_project": auth["tgcc_project"], "cost_estimate": auth["cost_estimate"]}
    elif args.command == "live-check":
        result = t.live_check(args.authorization, args.output)
    elif args.command == "run":
        result = execute(args.plan, args.authorization, args.manifest, args.output,
                         job_lister=t.qlmaas_job_ids)
    elif args.command == "status":
        result = {"job_id": args.job_id, "status": t.job_status(args.job_id)}
    elif args.command == "fetch":
        result = fetch(args.job_id, args.plan, args.output)
    elif args.command == "synthesize":
        result = {"synthetic_captures": str(synthesize(args.manifest, args.output,
                                                       seed=args.seed, x=args.x))}
    elif args.command == "checkpoint":
        result = checkpoint(args.manifest, args.capture)
    else:
        report = analyze(args.manifest, args.capture, args.output, bootstrap=args.bootstrap,
                         figure=not args.no_figure, g2_sensitivity=args.g2_sensitivity,
                         epsilon=args.noise_epsilon)
        result = {"label": report["label"], "setting": report["analysis_setting"],
                  "rows": table_rows(report),
                  "x_hom": report["analysis"]["stage1_calibration"]["params"]["x"]}
    print(json.dumps(result, indent=2, sort_keys=True, default=str))


if __name__ == "__main__":
    main()

