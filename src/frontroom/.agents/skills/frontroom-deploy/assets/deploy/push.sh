#!/usr/bin/env bash
# Sends what's committed here to the server and starts it: deploy/push.sh site@ADDRESS
# The server keeps the last three. Nothing that isn't in git goes along.
set -euo pipefail
[ $# -ge 1 ] || { echo "deploy/push.sh site@ADDRESS [options for ssh]" >&2; exit 1; }
server=$1
shift
cd "$(dirname "$0")/.."
if [ -n "$(git status --porcelain)" ]; then
  echo "There are changes that aren't committed. They would stay behind:" >&2
  git status --short >&2
  exit 1
fi
name=$(date +%Y%m%d-%H%M%S)-$(git rev-parse --short HEAD)
folder=/srv/site/releases/$name
git archive --format=tar HEAD . | ssh "$@" "$server" "mkdir -p $folder && tar -x -C $folder"
ssh "$@" "$server" "bash $folder/deploy/site release $name"
