#!/usr/bin/env bash
# The P0 acceptance gate: run the recorded AnTT checks against the pinned
# Rattle source, with a negative control and a machine-readable evidence
# record. No `|| true` anywhere: a missing checker, a failed check, a
# rejected declaration, an unexpected hole or a malformed report fails CI.
#
# Usage (from the repo root, after tools/setup-rattle-source.sh):
#   bash tools/check-specs.sh
#
# Environment:
#   ANTTPATH     path to the antt binary (default: build from the pinned source)
#   EVIDENCE_OUT where to write the evidence record (default: stdout)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

RATTLE_COMMIT="3237c1496bb7566637d2bacf51c67d8c984d4e56"
# The content-addressed source stamp of the checker built from the pinned
# source: `antt --version` prints `src-<hash>.bid-<build-id>`. The `src-`
# hash is reproducible (it is a hash of the pinned sources); the `.bid-`
# suffix is the linker's build id of the executable, which is
# machine-dependent, so it is recorded in the evidence but NOT compared.
# The byte-level sha256 of the binary is likewise recorded only (panic
# locations embed absolute paths).
PINNED_SOURCE_STAMP="src-84206f3683e9863fa6b36ad2603925dcde76001f6a97e32112480b8f396e57ec"

# ---------------------------------------------------------------- checker
ANTT="${ANTTPATH:-}"
if [ -z "$ANTT" ]; then
  # Build the official checker from the pinned source. anthropics/rattle has
  # no releases and no tags, so source is the only official distribution.
  ANTT_SRC="$HOME/.cache/rattle-agent-src/rattle/antt"
  if [ ! -d "$ANTT_SRC" ]; then
    echo "error: no Rattle source at $ANTT_SRC — run tools/setup-rattle-source.sh first" >&2
    exit 1
  fi
  if [ ! -x "$ANTT_SRC/target/release/antt" ]; then
    echo "building antt from the pinned source (first run, ~15 min)" >&2
    ( cd "$ANTT_SRC" && cargo build --release -p antt )
  fi
  ANTT="$ANTT_SRC/target/release/antt"
fi
if [ ! -x "$ANTT" ]; then
  echo "error: antt binary not found or not executable at $ANTT" >&2
  exit 1
fi

ANTT_VERSION="$("$ANTT" --version 2>&1 | head -1)"
# The full stamp as `antt --version` prints it (recorded in the evidence),
# and the reproducible `src-<hash>` prefix (what we compare against the pin).
ANTT_KERNEL_BUILD="$("$ANTT" --version 2>&1 | grep -o 'src-[a-f0-9]*\.bid-[a-f0-9]*' || true)"
ANTT_SOURCE_STAMP="$("$ANTT" --version 2>&1 | grep -o 'src-[a-f0-9]*' || true)"
ANTT_SHA256="$(sha256sum "$ANTT" | cut -d' ' -f1)"

if [ "$ANTT_SOURCE_STAMP" != "$PINNED_SOURCE_STAMP" ]; then
  echo "error: checker source stamp mismatch" >&2
  echo "  expected: $PINNED_SOURCE_STAMP" >&2
  echo "  found:    $ANTT_SOURCE_STAMP" >&2
  exit 1
fi

# ------------------------------------------------------------- spec checks
# Each spec file is checked individually. A whole-folder check would drag in
# Rattle's own library tree, whose dependency wiring is not part of this
# project's gate (the union closure carries 149 erroring dependency modules
# that are noise here). Per-file checks are the Agent library's own closure.
declare -A EXPECTED_ADMITTED=( [message]=1 [spawn]=3 [tool-loop]=13 )
OVERALL_RC=0
RECORDS=""

for spec in message spawn tool-loop; do
  file="specs/$spec.antt"
  out="$("$ANTT" check --no-cache "$file" 2>&1)" && rc=0 || rc=$?
  summary="$(echo "$out" | grep -oE '[0-9]+ declaration\(s\) admitted, [0-9]+ rejected, [0-9]+ with holes' || true)"
  if [ -z "$summary" ]; then
    echo "error: no admission summary for $file — malformed report" >&2
    echo "$out" >&2
    OVERALL_RC=1
    continue
  fi
  admitted="$(echo "$summary" | grep -oE '^[0-9]+')"
  rejected="$(echo "$summary" | sed -E 's/^[0-9]+ declaration\(s\) admitted, ([0-9]+) rejected.*/\1/')"
  holes="$(echo "$summary" | sed -E 's/.*rejected, ([0-9]+) with holes.*/\1/')"
  expect="${EXPECTED_ADMITTED[$spec]}"
  echo "checked $file: exit=$rc | $summary"
  if [ "$rc" -ne 0 ]; then
    echo "error: $file failed (exit $rc)" >&2
    OVERALL_RC=1
  fi
  if [ "$rejected" != "0" ] || [ "$holes" != "0" ]; then
    echo "error: $file has $rejected rejected or $holes holes" >&2
    OVERALL_RC=1
  fi
  if [ "$admitted" != "$expect" ]; then
    echo "error: $file admitted $admitted, expected $expect (record changed — update rattle.toml and README)" >&2
    OVERALL_RC=1
  fi
  # Declaration names and axioms from the machine-readable report. A malformed
  # report fails the gate: the evidence must be parseable. Python assembles the
  # record JSON so quoting and empty lists are handled correctly.
  if ! report="$("$ANTT" report --no-cache "$file")"; then
    echo "error: could not produce checker report for $file" >&2
    OVERALL_RC=1
    continue
  fi
  if ! record="$(printf '%s' "$report" | FILE="$file" CMD="antt check --no-cache $file" RC="$rc" \
    ADMITTED="$admitted" REJECTED="$rejected" HOLES="$holes" EXPECT="$expect" SUMMARY="$summary" \
    python3 -c '
import json, os, sys
d = json.load(sys.stdin)
record = {
    "file": os.environ["FILE"],
    "command": os.environ["CMD"],
    "exit_status": int(os.environ["RC"]),
    "admitted": int(os.environ["ADMITTED"]),
    "rejected": int(os.environ["REJECTED"]),
    "holes": int(os.environ["HOLES"]),
    "expected_admitted": int(os.environ["EXPECT"]),
    "declarations": [x["name"] for x in d["declarations"]],
    "axioms": [x["name"] for x in d["declarations"] if x["assumed"] is not False],
    "summary": os.environ["SUMMARY"],
}
if record["axioms"] or len(record["declarations"]) != record["expected_admitted"]:
    sys.exit("unexpected assumptions or declaration count")
if record["file"] == "specs/tool-loop.antt" and not {
    "dispatch_by_name", "completes_iff_pending", "remove_missing",
    "completes_membership", "remove_first_split",
}.issubset(record["declarations"]):
    sys.exit("missing tool-loop theorem")
print(json.dumps(record))
')"; then
    echo "error: $file produced an invalid or unexpected report" >&2
    OVERALL_RC=1
    continue
  fi
  RECORDS="$RECORDS$record,"
done

# ---------------------------------------------------------- negative control
# An intentionally invalid specification must make the check fail. Two
# controls: a type error and an unsolved hole. Both must exit non-zero. If a
# checker ever accepted them, the gate fails — the control demonstrates the
# workflow can actually reject, not merely admit. The negative-control/
# project carries the same ../../rattle-fork mount geometry as specs/, so it
# resolves identically with no temp-dir symlink tricks.
nc_type_rc=0; nc_hole_rc=0
out="$("$ANTT" check --no-cache negative-control/type-error.antt 2>&1)" && rc=0 || rc=$?
nc_type_rc=$rc
echo "negative control (type-error): exit=$rc"
if [ "$rc" -eq 0 ]; then
  echo "error: type-error control passed the check — the checker accepted an invalid spec" >&2
fi
out="$("$ANTT" check --no-cache negative-control/hole.antt 2>&1)" && rc=0 || rc=$?
nc_hole_rc=$rc
echo "negative control (hole): exit=$rc"
if [ "$rc" -eq 0 ]; then
  echo "error: hole control passed the check — the checker admitted a hole" >&2
fi

# ------------------------------------------------------------- evidence record
# Strip the trailing comma from the accumulated records so the JSON is valid.
RECORDS="${RECORDS%,}"
EVIDENCE="{
  \"rattle_commit\": \"$RATTLE_COMMIT\",
  \"antt_version\": \"$ANTT_VERSION\",
  \"antt_kernel_build\": \"$ANTT_KERNEL_BUILD\",
  \"antt_sha256\": \"$ANTT_SHA256\",
  \"checked_files\": [$RECORDS],
  \"negative_control\": {
    \"type_error_exit\": $nc_type_rc,
    \"hole_exit\": $nc_hole_rc,
    \"passed\": $([ "$nc_type_rc" -ne 0 ] && [ "$nc_hole_rc" -ne 0 ] && echo true || echo false)
  },
  \"overall\": $([ "$OVERALL_RC" -eq 0 ] && [ "$nc_type_rc" -ne 0 ] && [ "$nc_hole_rc" -ne 0 ] && echo true || echo false)
}"

if [ -n "${EVIDENCE_OUT:-}" ]; then
  echo "$EVIDENCE" > "$EVIDENCE_OUT"
  echo "evidence record written to $EVIDENCE_OUT"
else
  echo "$EVIDENCE"
fi

if [ "$OVERALL_RC" -ne 0 ] || [ "$nc_type_rc" -eq 0 ] || [ "$nc_hole_rc" -eq 0 ]; then
  exit 1
fi
echo "gate passed: 3 spec files checked against the pinned source, negative control failed as required"
