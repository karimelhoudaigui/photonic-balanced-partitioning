#!/bin/sh
# Multiplexed P40 campaign preparation inside ccc-quantum (Perceval 1.2.3). OFFLINE ONLY:
# plan + manifest, offline preflight of every job, campaign ledger. No QPU
# object is created, nothing is submitted, no remote query is made.
#
# Usage (repository root, inside `pcocc-rs run ccc-quantum`):
#   sh qpu/tgcc/p40_multiplex_prepare.sh [CAMPAIGN_DIR] [LEVEL]
# Defaults: results/qpu/lucy-p40-mux-campaign-01 multiplex3
# CAMPAIGN_DIR must not exist (completed runs are never overwritten).
set -eu

C=${1:-results/qpu/lucy-p40-mux-campaign-01}
LEVEL=${2:-multiplex3}
case "$LEVEL" in
  multiplex3|multiplex3_frugal9) ;;
  *) echo "LEVEL must be multiplex3 or multiplex3_frugal9" >&2; exit 2 ;;
esac
case "$C" in
  results/qpu/lucy-p40-mux-campaign-*) ;;
  *) echo "CAMPAIGN_DIR must be results/qpu/lucy-p40-mux-campaign-<id>" >&2; exit 2 ;;
esac
case "$C" in
  *..*|*' '*) echo "CAMPAIGN_DIR must not contain '..' or spaces" >&2; exit 2 ;;
esac
[ -f pyproject.toml ] && [ -d src/photonic_balanced_partitioning ] \
  || { echo "Run from the repository root" >&2; exit 2; }
[ ! -e "$C" ] || { echo "$C exists: choose a fresh directory" >&2; exit 2; }
# The code must arrive by `tgcc-sync push --do` from a clean, committed clone:
# its stamp is the source revision (git is not used at TGCC).
STAMP=$(head -n 1 .tgcc-sync-stamp 2>/dev/null || true)
case "$STAMP" in
  "") echo "No .tgcc-sync-stamp: push the code with tgcc-sync push --do first" >&2; exit 2 ;;
  *"non commit"*) echo "Stamp shows uncommitted files ($STAMP): push a clean commit" >&2; exit 2 ;;
esac

export PYTHONPATH="$PWD/src" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
M=photonic_balanced_partitioning.hardware.lucy_p40_multiplex
mkdir -p "$C"

{
  echo "created_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "host: $(hostname)"
  echo "level: $LEVEL"
  echo "python: $(python3 --version 2>&1)"
  python3 -m pip list 2>/dev/null \
    | grep -Ei '^(perceval-quandela|perceval-interop|qlmaas|myqlm|numpy|scipy) ' || true
  echo "tgcc_sync_stamp: $STAMP"
  echo "module_sha256:"
  sha256sum src/photonic_balanced_partitioning/hardware/lucy_p40_multiplex.py \
            src/photonic_balanced_partitioning/hardware/lucy_p40.py \
            src/photonic_balanced_partitioning/hardware/p40_threshold.py \
            src/photonic_balanced_partitioning/hardware/lucy_threshold.py \
            src/photonic_balanced_partitioning/hardware/lucy_tgcc.py \
            src/photonic_balanced_partitioning/hardware/offline.py
} > "$C/environment.txt"

python3 -m $M plan --level "$LEVEL" --campaign-id P40-MUX-TGCC-01 --output "$C/plan"
python3 -m $M preflight --manifest "$C/plan/manifest.json" --output "$C/preflight" \
  > "$C/preflight-stdout.json"
grep -q '"verdict": "PASS"' "$C/preflight-stdout.json" \
  || { echo "PREFLIGHT FAILED: see $C/preflight-stdout.json" >&2; exit 1; }
grep -q '"submit_called": false' "$C/preflight-stdout.json" \
  || { echo "preflight did not report submit_called=false" >&2; exit 1; }
python3 -m $M ledger-init --manifest "$C/plan/manifest.json" --output "$C/ledger" >/dev/null

sha256sum "$C/plan/manifest.json" | tee "$C/manifest.sha256"
echo "OK: plan, offline preflight (PASS) and ledger in $C. Nothing was submitted."
echo "Next: bring $C back (tgcc-sync pull) for local review before any authorization."
