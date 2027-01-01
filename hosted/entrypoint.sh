#!/bin/sh
# The hosted image's entrypoint: make the policy what the image promises, then hand over to the host.
#
# The policy is written at every start, not at build time, because the user's home (and with it the
# policy file) is what a provisioner keeps on a volume: a volume made by an older image holds an older
# policy, and a release that changes an operation's definition turns it off until it is enabled again
# (decisions/0001, "Local policy and upgrades"). Enabling is idempotent.
#
# It enables seven operations and no others, on one folder, `work`: host.describe (always on),
# files.sha256, shell.run and the four browser ones.
#
# On the first start, the provisioner gives the pairing code in LUCILLE_HOST_PAIR_CODE. It goes to the
# host on standard input, never as an argument, and is gone from the environment before the host
# serves (decisions/0006, "Pairing with nobody there"). It comes before the policy: a new pair starts
# from the fresh one. A sandbox that already holds its pair ignores the code.
set -eu

host=/opt/lucille-host/bin/lucille-host
work="$HOME/work"
code="${LUCILLE_HOST_PAIR_CODE:-}"
unset LUCILLE_HOST_PAIR_CODE

if [ -n "$code" ] && [ "${1:-}" = run ]; then
    printf '%s\n' "$code" | "$host" pair provisioned
fi
unset code

mkdir -p "$work"
if ! "$host" --json roots list | grep -q '"alias": *"work"'; then
    "$host" roots add work "$work" >/dev/null
fi
for op in files.sha256 shell.run browser.open browser.read browser.act browser.screenshot; do
    "$host" ops enable "$op" >/dev/null
done

exec "$host" "$@"
