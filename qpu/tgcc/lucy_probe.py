"""Read-only Lucy/TGCC probe: versions, interfaces and (opt-in) live specs.

Never calls submit(). Standalone: needs only the ccc-quantum container's own
packages, no import of this repository. Writes a fresh output directory.

    python3 qpu/tgcc/lucy_probe.py --output results/qpu/lucy-probe-01
    python3 qpu/tgcc/lucy_probe.py --output results/qpu/lucy-probe-02 --allow-remote-query

No credential, environment variable value or token is read or recorded.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.metadata as md
import inspect
import json
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PATTERN = re.compile(r"perceval|qlm|qat|myqlm|exqalibur|numpy|scipy", re.I)
GREP = ("connected_input_modes", "final_mode_number", "use_photon_recycling",
        "min_detected_photons", "detector", "max_shots", "max_samples")


def safe(fn, *args, **kwargs):
    try:
        return {"ok": True, "value": fn(*args, **kwargs)}
    except BaseException as error:  # record, never hide
        return {"ok": False, "error": f"{type(error).__name__}: {error}"[:2000]}


def jsonable(obj, depth=0):
    if depth > 12:
        return repr(obj)[:500]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    if isinstance(obj, dict):
        return {str(k): jsonable(v, depth + 1) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [jsonable(v, depth + 1) for v in obj]
    return repr(obj)[:4000]


def signatures(obj):
    out = {}
    for name in sorted(dir(obj)):
        if name.startswith("_") and name != "__init__":
            continue
        member = getattr(obj, name, None)
        if callable(member):
            try:
                out[name] = str(inspect.signature(member))
            except (TypeError, ValueError):
                out[name] = "<no signature>"
    return out


def grep_package(module_name, terms, context=6, limit=40):
    module = importlib.import_module(module_name)
    root = Path(module.__file__).parent
    hits = []
    for path in sorted(root.rglob("*.py")):
        lines = path.read_text(errors="replace").splitlines()
        for i, line in enumerate(lines):
            if any(t in line for t in terms):
                lo, hi = max(0, i - context), min(len(lines), i + context + 1)
                hits.append({"file": str(path.relative_to(root.parent)), "line": i + 1,
                             "excerpt": "\n".join(lines[lo:hi])})
                if len(hits) >= limit:
                    return hits
    return hits


def local_section():
    report = {"created_utc": datetime.now(timezone.utc).isoformat(),
              "python": sys.version, "executable": sys.executable,
              "platform": platform.platform(),
              "distributions": sorted(
                  {f"{d.metadata['Name']}=={d.version}" for d in md.distributions()
                   if d.metadata["Name"] and PATTERN.search(d.metadata["Name"])}),
              "imports": {}, "signatures": {}, "grep": {}, "sources": {}}
    for label, stmt in {
        "perceval": "import perceval",
        "perceval_interop.MyQLMHelper": "from perceval_interop import MyQLMHelper",
        "qlmaas.qpus.QuandelaQPU": "from qlmaas.qpus import QuandelaQPU",
        "qat.qpus.QuandelaQPU": "from qat.qpus import QuandelaQPU",
        "qat.qlmaas.QLMaaSConnection": "from qat.qlmaas import QLMaaSConnection",
    }.items():
        report["imports"][label] = safe(exec, stmt, {})
    try:
        import perceval as pcvl
        report["perceval_version"] = getattr(pcvl, "__version__", None)
        report["signatures"]["perceval"] = {
            "Experiment": hasattr(pcvl, "Experiment"),
            "BS.Rx": safe(lambda: str(inspect.signature(pcvl.BS.Rx))),
            "PERM": safe(lambda: str(inspect.signature(pcvl.PERM))),
            "Experiment.methods": signatures(pcvl.Experiment) if hasattr(pcvl, "Experiment") else None,
        }
        report["grep"]["perceval"] = safe(grep_package, "perceval", GREP)
    except BaseException as error:
        report["perceval_error"] = repr(error)
    try:
        from perceval_interop import MyQLMHelper
        report["signatures"]["MyQLMHelper"] = signatures(MyQLMHelper)
        report["sources"]["MyQLMHelper"] = safe(inspect.getsource, MyQLMHelper)
    except BaseException as error:
        report["signatures"]["MyQLMHelper"] = repr(error)
    for label, stmt, attr in (("QuandelaQPU", "from qlmaas.qpus import QuandelaQPU as X", "X"),
                              ("QLMaaSConnection", "from qat.qlmaas import QLMaaSConnection as X", "X")):
        scope = {}
        try:
            exec(stmt, scope)
            report["signatures"][label] = signatures(scope[attr])
        except BaseException as error:
            report["signatures"][label] = repr(error)
    return report


def remote_section(output):
    """Specs only. No job object is built and nothing is submitted."""
    import perceval as pcvl
    from perceval_interop import MyQLMHelper
    from qlmaas.qpus import QuandelaQPU

    out = {"queried_utc": datetime.now(timezone.utc).isoformat(), "submit_called": False}
    qpu = QuandelaQPU()
    hardware = qpu.get_specs()
    out["hardware_meta_data_keys"] = sorted((hardware.meta_data or {}).keys())
    out["raw_meta_data"] = jsonable(hardware.meta_data)
    for name in ("retrieve_specs", "retrieve_perf", "retrieve_type", "retrieve_name"):
        fn = getattr(MyQLMHelper, name, None)
        out[name] = safe(lambda f=fn: jsonable(f(hardware))) if callable(fn) else "absent"
    specs = safe(MyQLMHelper.retrieve_specs, hardware)
    circuit = (specs.get("value") or {}).get("specific_circuit") if specs["ok"] else None
    if circuit is not None:
        if isinstance(circuit, str):
            from perceval.serialization import deserialize
            circuit = safe(deserialize, circuit)
            circuit = circuit.get("value") if circuit["ok"] else None
        if circuit is not None:
            out["specific_circuit"] = {"type": type(circuit).__name__,
                                       "m": getattr(circuit, "m", None),
                                       "ncomponents": safe(lambda: circuit.ncomponents())}
            safe(lambda: pcvl.pdisplay_to_file(circuit, str(output / "specific_circuit.svg")))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--allow-remote-query", action="store_true",
                        help="contact the gateway for specs only (never submit)")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = local_section()
    if args.allow_remote_query:
        report["remote"] = safe(remote_section, args.output)
    path = args.output / "probe.json"
    with path.open("x") as stream:
        json.dump(report, stream, indent=2, default=repr)
    summary = {"distributions": report["distributions"],
               "imports": {k: v["ok"] or v["error"] for k, v in report["imports"].items()},
               "remote": (report.get("remote") or {}).get("ok"),
               "saved": str(path)}
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
