#!/usr/bin/env bash
set -euo pipefail

SOURCE_STATE="${1:-state/sent.json}"
if [[ ! -f "$SOURCE_STATE" ]]; then
  echo "State file does not exist: $SOURCE_STATE" >&2
  exit 1
fi

SOURCE_STATE="$(cd "$(dirname "$SOURCE_STATE")" && pwd)/$(basename "$SOURCE_STATE")"
STATE_WORKTREE="$(mktemp -d)"
cleanup() {
  git worktree remove --force "$STATE_WORKTREE" >/dev/null 2>&1 || true
}
trap cleanup EXIT

git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git fetch origin digest-state:refs/remotes/origin/digest-state || true

if git show-ref --verify --quiet refs/remotes/origin/digest-state; then
  git worktree add --detach "$STATE_WORKTREE" origin/digest-state
  git -C "$STATE_WORKTREE" switch -C digest-state origin/digest-state
else
  git worktree add --detach "$STATE_WORKTREE" HEAD
  git -C "$STATE_WORKTREE" switch --orphan digest-state
  git -C "$STATE_WORKTREE" rm -rf --ignore-unmatch .
fi

mkdir -p "$STATE_WORKTREE/state"
cp "$SOURCE_STATE" "$STATE_WORKTREE/state/sent.json"
git -C "$STATE_WORKTREE" add state/sent.json

if git -C "$STATE_WORKTREE" diff --cached --quiet; then
  echo "Deduplication state is unchanged."
  exit 0
fi

git -C "$STATE_WORKTREE" commit -m "chore: update digest state [skip ci]"
git -C "$STATE_WORKTREE" push origin HEAD:digest-state

