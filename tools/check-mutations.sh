#!/usr/bin/env bash
# B2 mutation catalogue (priority 1): every adversarial mutation must produce
# the verdict the catalogue predicts. A mutation that behaves unexpectedly
# fails the gate, exactly as a spec failure does. No `|| true` anywhere.
#
# Usage (from the repo root):
#   bash tools/check-mutations.sh
#
# Environment:
#   ANTTPATH      path to the antt binary (default: build from the pinned source)
#   EVIDENCE_OUT  where to write the machine-readable evidence record
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ANTT="${ANTTPATH:-}"
if [ -z "$ANTT" ]; then
  ANTT="$HOME/.cache/rattle-agent-src/rattle/antt/target/release/antt"
fi
if [ ! -x "$ANTT" ]; then
  echo "error: antt binary not found or not executable at $ANTT" >&2
  exit 1
fi

# name -> expected verdict.
#   rejected = the mutation is false (or stronger-but-false); antt must catch it
#   accepted = the mutation is still true; antt must admit it (positive control)
declare -A EXPECTED=(
  [t1-same-refl-stronger]=rejected
  [t2-same-refl-weaker]=accepted
  [t3-completes-membership-drop-plus1]=rejected
  [t5-remove-first-split-drop-hypothesis]=rejected
  [t6-completes-membership-drop-hypothesis]=rejected
  [t7-remove-first-split-false-variant]=rejected
  [d1-same-base-false]=rejected
  [d2-remove-first-flip]=rejected
  [d3-contains-base-true]=rejected
)

RECORDS=""
FAIL=0
NAMES=$(printf '%s\n' "${!EXPECTED[@]}" | sort)
for name in $NAMES; do
  file="mutations/$name.antt"
  out="$("$ANTT" check --no-cache "$file" 2>&1)" && rc=0 || rc=$?
  case "$rc" in
    0) verdict="accepted" ;;
    1) verdict="rejected" ;;
    2) verdict="no-module" ;;
    3) verdict="undetermined" ;;
    *) verdict="exit-$rc" ;;
  esac
  expect="${EXPECTED[$name]}"
  status="OK"
  if [ "$verdict" != "$expect" ]; then status="MISMATCH"; FAIL=1; fi
  # First diagnostic line for the evidence record (the kernel's own words).
  diag="$(echo "$out" | grep -vE '^\s*$' | head -1 | cut -c1-200)"
  echo "$name: verdict=$verdict expected=$expect -> $status"
  RECORDS="$RECORDS{\"name\":\"$name\",\"verdict\":\"$verdict\",\"expected\":\"$expect\",\"status\":\"$status\",\"exit_code\":$rc,\"first_line\":\"$diag\"},"
done
RECORDS="${RECORDS%,}"

EVIDENCE="{
  \"catalogue\": \"B2 mutation suite (priority 1)\",
  \"antt_version\": \"$(\"$ANTT\" --version 2>&1 | head -1)\",
  \"records\": [$RECORDS],
  \"all_as_expected\": $([ "$FAIL" -eq 0 ] && echo true || echo false)
}"

if [ -n "${EVIDENCE_OUT:-}" ]; then
  echo "$EVIDENCE" > "$EVIDENCE_OUT"
  echo "evidence record written to $EVIDENCE_OUT"
fi

if [ "$FAIL" -ne 0 ]; then
  echo "mutation catalogue FAILED: a mutation behaved unexpectedly" >&2
  exit 1
fi
echo "mutation catalogue passed: every mutation produced its predicted verdict"
