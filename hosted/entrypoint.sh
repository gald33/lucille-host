#!/bin/sh
# The hosted image's entrypoint: make the policy what the image promises, then hand over to the host.
#
# The policy is written at every start, not at build time, because the user's home (and with it the
# policy file) is what a provisioner keeps on a volume: a volume made by an older image holds an older
# policy, and a release that changes an operation's definition turns it off until it is enabled again
# (decisions/0001, "Local policy and upgrades"). Enabling is idempotent.
#
# It enables three operations and no others, on one folder, `work`: host.describe (always on),
# files.sha256 and shell.run. It reads no argument but the host's own, and holds no secret.
set -eu

host=/opt/lucille-host/bin/lucille-host
work="$HOME/work"

mkdir -p "$work"
if ! "$host" --json roots list | grep -q '"alias": *"work"'; then
    "$host" roots add work "$work" >/dev/null
fi
for op in files.sha256 shell.run; do
    "$host" ops enable "$op" >/dev/null
done

exec "$host" "$@"
