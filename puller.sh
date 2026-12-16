#!/usr/bin/env bash
# Pull cuttr from GitHub and restart it (aristotle layout).
set -euo pipefail
CODE="/srv/cuttr/code"
git config --global --add safe.directory "$CODE"
cd "$CODE"
export GIT_SSH_COMMAND="ssh -i /srv/cuttr/.ssh/id_ed25519 -o StrictHostKeyChecking=accept-new -o IdentitiesOnly=yes"
git fetch
git reset --hard origin/main
chown -R cuttr:cuttr "$CODE"
VIRTUAL_ENV=/opt/cuttr-venv uv pip install -q -e "$CODE"
systemctl restart cuttr
