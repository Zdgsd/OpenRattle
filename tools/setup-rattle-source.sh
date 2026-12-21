#!/usr/bin/env bash
# Fetch the pinned Rattle source into the layout the AnTT project expects,
# so a clean GitHub Actions runner gets the same source every time.
#
# Two public repositories, both cloneable without credentials:
#   - anthropics/rattle at the pinned commit: the Rattle + AnTT source the
#     specs are checked against.
#   - Zdgsd/rattle-json at its pinned commit: a separate public repo. Only
#     the Bazel build (BUILD.bazel's @rattle-json dep) consumes it; the
#     AnTT specs check does not need it. It is fetched here too so the full
#     layout is reproducible from one script.
#
# The wiring overlay (tools/rattle-wiring/) carries five files the pinned
# commit does NOT have: rattle/library/antt-project.json, the Lib.antt
# module headers, and rattle/library/agent/types.antt. They are verified
# fork-only additions, so the script overlays them after cloning. Without
# the overlay the mounts in specs/antt-project.json resolve to nothing.
set -euo pipefail

# The one line that matters: the exact commit the specs were checked against.
RATTLE_REPO="${RATTLE_REPO:-https://github.com/anthropics/rattle.git}"
RATTLE_COMMIT="${RATTLE_COMMIT:-3237c1496bb7566637d2bacf51c67d8c984d4e56}"

# Bazel-only dependency, pinned for the same reproducibility reason.
RATTLEJSON_REPO="${RATTLEJSON_REPO:-https://github.com/Zdgsd/rattle-json.git}"
RATTLEJSON_COMMIT="${RATTLEJSON_COMMIT:-822aff6317a58f81bd6dc81baa26409734e2dd48}"

DEST="${RATTLE_DEST:-$HOME/.cache/rattle-agent-src}"

# Repo root and its parent (where the sibling links go), regardless of CWD.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SIBLING="$(dirname "$ROOT")"

fetch_or_verify() {
  # fetch_or_verify <repo> <commit> <dest-dir>
  local repo="$1" commit="$2" dir="$3"
  if [ -d "$dir/.git" ]; then
    local head deleted
    head="$(git -C "$dir" rev-parse HEAD)"
    deleted="$(git -C "$dir" status --porcelain | grep -cE '^( D|D )' || true)"
    if [ "$head" = "$commit" ] && [ "$deleted" = "0" ]; then
      echo "present: $dir @ $commit"
      return 0
    fi
    echo "incomplete or stale ($head, $deleted deleted file(s)); re-checking out $commit"
    git -C "$dir" fetch --quiet origin "$commit" || true
    git -C "$dir" checkout --quiet -f "$commit"
    return 0
  fi
  git clone --quiet "$repo" "$dir"
  git -C "$dir" checkout --quiet "$commit"
  echo "cloned: $dir @ $commit"
}

fetch_or_verify "$RATTLE_REPO" "$RATTLE_COMMIT" "$DEST/rattle"

# Overlay the wiring the pinned commit does not carry. cp -r merges into the
# existing rattle/library tree; the five files are additive (the pinned
# commit has no rattle/library/antt-project.json, no Lib.antt module
# headers, and no agent/ directory).
WIRING="$ROOT/tools/rattle-wiring/rattle/library"
if [ -d "$WIRING" ]; then
  mkdir -p "$DEST/rattle/rattle/library"
  cp -r "$WIRING/." "$DEST/rattle/rattle/library/"
  echo "wiring overlay applied: $WIRING -> $DEST/rattle/rattle/library"
else
  echo "warning: no wiring overlay at $WIRING; mounts will not resolve" >&2
fi

# Bazel build layout (consumed by BUILD.bazel, not by the AnTT specs check).
fetch_or_verify "$RATTLEJSON_REPO" "$RATTLEJSON_COMMIT" "$DEST/rattle-json" ||
  echo "note: rattle-json unavailable; the Bazel build needs it, the specs check does not" >&2

# Sibling links the relative mounts and overrides resolve against. Created in
# the repo's parent directory because the mounts are ../../rattle-fork from
# specs/ and MODULE.bazel's override is ../../rattle-src, both relative to
# their project files, which resolve outside the repo root.
link_or_keep() {
  # link_or_keep <target> <link-path>: replace symlinks and fill gaps; if a
  # real directory already sits there, keep it (it may be a valid checkout).
  local target="$1" linkpath="$2"
  if [ -L "$linkpath" ] || [ ! -e "$linkpath" ]; then
    ln -sfn "$target" "$linkpath"
  else
    echo "note: $linkpath exists as a real directory; leaving it in place" >&2
  fi
}
link_or_keep "$DEST/rattle" "$SIBLING/rattle-fork"
link_or_keep "$DEST/rattle" "$SIBLING/rattle-src"
if [ -d "$DEST/rattle-json" ]; then
  link_or_keep "$DEST/rattle-json" "$SIBLING/rattle-json"
fi

echo "rattle-agent source layout ready:"
ls -la "$SIBLING/rattle-fork" "$SIBLING/rattle-src" "$SIBLING/rattle-json" 2>/dev/null | head -6
