#!/usr/bin/env bash
# Sync the raw match archive with the assets of a GitHub Release (plan §10, docs/ingest.md).
#
# The archive (data/archive/<match_id>.json.gz) is not committed to git. Each archived match
# is one release asset. Assets are immutable: `push` uploads only files the release lacks and
# never replaces one; `pull` downloads only files missing locally.
#
# Usage:
#   tools/archive_release.sh pull   # release -> local archive
#   tools/archive_release.sh push   # local archive -> release (creates the release if needed)
#
# Environment:
#   ARCHIVE_DIR  local archive directory          (default: data/archive)
#   ARCHIVE_TAG  release tag holding the assets   (default: match-archive)
#   GH_REPO      owner/repo, if not run inside a clone (read by gh itself)
#
# Needs the GitHub CLI (`gh`), authenticated; in Actions set GH_TOKEN (contents: write to push).
set -euo pipefail

ARCHIVE_DIR="${ARCHIVE_DIR:-data/archive}"
ARCHIVE_TAG="${ARCHIVE_TAG:-match-archive}"

usage() {
  sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
}

release_exists() {
  gh release view "$ARCHIVE_TAG" --json tagName >/dev/null 2>&1
}

pull() {
  mkdir -p "$ARCHIVE_DIR"
  if ! release_exists; then
    echo "release $ARCHIVE_TAG does not exist yet; nothing to pull"
    return 0
  fi
  gh release download "$ARCHIVE_TAG" --dir "$ARCHIVE_DIR" --pattern '*.json.gz' --skip-existing
  echo "archive: $(find "$ARCHIVE_DIR" -maxdepth 1 -name '*.json.gz' | wc -l) file(s) in $ARCHIVE_DIR"
}

push() {
  if ! release_exists; then
    gh release create "$ARCHIVE_TAG" --title "Raw match archive" --latest=false \
      --notes "Raw deadlock-api match payloads, one immutable <match_id>.json.gz per match. Managed by tools/archive_release.sh."
  fi
  local release_id remote batch uploaded missing=()
  # The assets endpoint is paginated; a release view may not list every asset.
  release_id="$(gh api "repos/{owner}/{repo}/releases/tags/$ARCHIVE_TAG" --jq '.id')"
  remote="$(gh api --paginate "repos/{owner}/{repo}/releases/$release_id/assets" --jq '.[].name')"
  shopt -s nullglob
  for file in "$ARCHIVE_DIR"/*.json.gz; do
    if ! grep -qxF "$(basename "$file")" <<<"$remote"; then
      missing+=("$file")
    fi
  done
  if ((${#missing[@]} == 0)); then
    echo "release $ARCHIVE_TAG already holds every archived match"
    return 0
  fi
  # Upload in batches to keep each gh invocation's argument list short. No --clobber:
  # an asset that appeared meanwhile makes gh fail instead of being replaced.
  uploaded=0
  for ((i = 0; i < ${#missing[@]}; i += 50)); do
    batch=("${missing[@]:i:50}")
    gh release upload "$ARCHIVE_TAG" "${batch[@]}"
    uploaded=$((uploaded + ${#batch[@]}))
  done
  echo "uploaded $uploaded file(s) to release $ARCHIVE_TAG"
}

case "${1:-}" in
  pull) pull ;;
  push) push ;;
  *) usage ;;
esac
