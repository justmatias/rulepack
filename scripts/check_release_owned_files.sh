#!/usr/bin/env bash
# Fail when a branch edits a file that semantic-release owns: CHANGELOG.md
# and the project version. The release job writes both on main after merge,
# so a pull request edit either conflicts with the release or lands twice.
#
# Usage: scripts/check_release_owned_files.sh <base-ref>
# Example: scripts/check_release_owned_files.sh origin/main
set -euo pipefail

base_ref="${1:?usage: check_release_owned_files.sh <base-ref>}"
diff_range="$base_ref...HEAD"

violations=()
if ! git diff --quiet "$diff_range" -- CHANGELOG.md; then
  violations+=("CHANGELOG.md")
fi

# The version line is the only `version = ` line in pyproject.toml.
pyproject_diff="$(git diff "$diff_range" -- pyproject.toml)"
if printf '%s\n' "$pyproject_diff" | grep -qE '^[-+]version = '; then
  violations+=("the project version in pyproject.toml")
fi

if [ "${#violations[@]}" -eq 0 ]; then
  echo "No release-owned files changed against $base_ref."
  exit 0
fi

echo "These files are written by semantic-release after merge; revert them:" >&2
printf '  - %s\n' "${violations[@]}" >&2
exit 1
