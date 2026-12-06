#!/usr/bin/env bash
# Compute next semver from latest vX.Y.Z tag and commit message / explicit bump.
# Usage:
#   ./scripts/bump-version.sh              # infer from HEAD commit
#   ./scripts/bump-version.sh patch|minor|major
# Prints only the next version (X.Y.Z) to stdout.
set -euo pipefail

bump_level="${1:-}"

latest="$(git tag -l 'v*.*.*' --sort=-v:refname | head -n1 || true)"
if [[ -z "${latest}" ]]; then
  echo "1.0.0"
  exit 0
fi

ver="${latest#v}"
IFS=. read -r major minor patch <<<"${ver}"
major="${major:-0}"
minor="${minor:-0}"
patch="${patch:-0}"

infer_bump() {
  local subject body
  subject="$(git log -1 --pretty=%s)"
  body="$(git log -1 --pretty=%b)"

  if [[ "${subject}" == *"[major]"* ]] || [[ "${body}" == *"BREAKING CHANGE:"* ]]; then
    echo "major"
    return
  fi

  # Conventional breaking commit: "type!:" or "type(scope)!:"
  if [[ "${subject}" == *'!:'* ]]; then
    echo "major"
    return
  fi

  if [[ "${subject}" == *"[minor]"* ]] \
    || [[ "${subject}" == feat:* ]] \
    || [[ "${subject}" == feat\(* ]]; then
    echo "minor"
    return
  fi

  echo "patch"
}

if [[ -z "${bump_level}" ]]; then
  bump_level="$(infer_bump)"
fi

case "${bump_level}" in
  major)
    major=$((major + 1))
    minor=0
    patch=0
    ;;
  minor)
    minor=$((minor + 1))
    patch=0
    ;;
  patch)
    patch=$((patch + 1))
    ;;
  *)
    echo "Unknown bump level: ${bump_level}" >&2
    exit 1
    ;;
esac

echo "${major}.${minor}.${patch}"
