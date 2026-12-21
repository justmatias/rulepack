#!/usr/bin/env bash
# Usage: scripts/check_release_owned_files.sh <base-ref>
# Example: scripts/check_release_owned_files.sh origin/main
set -euo pipefail

base_ref="${1:?usage: check_release_owned_files.sh <base-ref>}"
diff_range="$base_ref...HEAD"
base_commit="$(git merge-base "$base_ref" HEAD)"

violations=()
if ! git diff --quiet "$diff_range" -- CHANGELOG.md; then
  violations+=("CHANGELOG.md")
fi

if command -v python3 >/dev/null 2>&1; then
  python=python3
else
  python=python
fi

project_version() {
  git show "$1:pyproject.toml" |
    "$python" -c 'import sys, tomllib; print(tomllib.load(sys.stdin.buffer)["project"]["version"])'
}

base_version="$(project_version "$base_commit")"
head_version="$(project_version HEAD)"
if [ "$base_version" != "$head_version" ]; then
  violations+=("the project version in pyproject.toml")
fi

if [ "${#violations[@]}" -eq 0 ]; then
  echo "No release-owned files changed against $base_ref."
  exit 0
fi

echo "These files are written by semantic-release after merge; revert them:" >&2
printf '  - %s\n' "${violations[@]}" >&2
exit 1
