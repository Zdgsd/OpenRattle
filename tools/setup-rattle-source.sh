#!/usr/bin/env bash
# Fetch the pinned Rattle source into the layout the AnTT project expects.
#
# The project file (specs/antt-project.json) and MODULE.bazel use relative
# paths into sibling working directories. This script makes that layout
# reproducible from a clean checkout: it clones openrattles/rattle at the
# pinned commit, so a fresh CI runner gets the same source every time.
set -euo pipefail

# The one line that matters: the exact commit the specs were checked against.
RATTLE_COMMIT="${RATTLE_COMMIT:-3237c1496}"
RATTLE_REPO="${RATTLE_REPO:-https://github.com/openrattles/rattle.git}"
DEST="${RATTLE_DEST:-$HOME/.cache/rattle-agent-src}"

if [ -d "$DEST/rattle/.git" ]; then
  echo "rattle source already present at $DEST (skipping clone)"
else
  git clone --quiet "$RATTLE_REPO" "$DEST/rattle"
  git -C "$DEST/rattle" checkout --quiet "$RATTLE_COMMIT"
  echo "checked out rattle at $RATTLE_COMMIT"
fi

# Symlink the layout the project file expects, if not already there.
ln -sfn "$DEST/rattle" ../rattle-fork 2>/dev/null || true
ln -sfn "$DEST/rattle" ../rattle-src  2>/dev/null || true

echo "rattle-agent source layout ready:"
ls -la ../rattle-fork ../rattle-src 2>/dev/null | head -4
