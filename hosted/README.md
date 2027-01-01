# The hosted Capsule image

`lucille-host` in a **hosted sandbox**: a Linux container that Lucille runs for a user who has no computer of
their own switched on. To Lucille it is one more paired computer. It differs from the host on a user's own
computer in two ways: it offers `shell.run`, which runs a shell command Lucille sends, and a browser of its
own. Read [decisions/0006](../decisions/0006-hosted-mode.md) and
[0007](../decisions/0007-hosted-browser.md) first: both are safe only in a sandbox, and this image is not one
by itself.

## Build

From the repository root, so the host is installed from this source and its locked dependencies:

    docker build -f hosted/Dockerfile -t lucille-host-hosted .

The base is Debian 12 slim, by digest. `uv sync --locked` installs the host and what `uv.lock` pins into
`/opt/lucille-host`. Nothing secret is in the image: no pair secret, no token, no credential.
`tests/test_hosted_image.py` builds it (when Docker is available), runs it, and looks in every layer.

## Published

[hosted-image.yml](../.github/workflows/hosted-image.yml) builds the image from `main`, runs those tests on it
and pushes the same bytes to `ghcr.io/gald33/lucille-host-hosted`, tagged with the commit. Its last step prints
the digest. Run the image by that digest: a tag can be moved.

The package is private when GitHub first makes it. The repository owner makes it public once, in the package's
settings; no file here can.

## What is in it

| | |
|---|---|
| User | `lucille`, uid 10001, home `/home/lucille`. The host refuses uid 0. |
| Marker | `/etc/lucille-host/hosted`, root-owned, mode 0644, in a root-owned 0755 folder. It is what makes the host hosted ([hosted.py](../src/lucille_host/hosted.py)). The user cannot write it. |
| Folder | `/home/lucille/work`, the root alias `work`. |
| Policy | Enabled on every start by the entrypoint: `host.describe`, `files.sha256` and `shell.run`, on `work` alone, and the four `browser.` operations. |
| Browser | Debian's Chromium, on a virtual display, driven by `/usr/local/bin/lucille-browser` ([browser/](browser/)). Its profile is `/home/lucille/.browser`, on the user's volume. |
| Tools | bash and the coreutils, `git`, `curl`, `less`, `python3`, `ca-certificates`. `PATH` for a command is `/usr/bin:/bin`. |
| Entry | `lucille-host run`, after the policy step. |

## Run it

    docker run --init --rm lucille-host-hosted --version
    docker run --init -d --name capsule -v capsule-home:/home/lucille lucille-host-hosted

The first container for a user pairs with nobody there: the provisioner passes the pairing code Lucille made
in the environment, by name, so that it is in no command line, and the entrypoint hands it to
`lucille-host pair provisioned` (decisions/0006 §7). A later start ignores it.

    LUCILLE_HOST_PAIR_CODE=... docker run --init -d --name capsule -e LUCILLE_HOST_PAIR_CODE \
        -v capsule-home:/home/lucille lucille-host-hosted

If the code cannot be answered (it is wrong, spent or expired), the container stops with an error.

A code passed to a container that already holds its pair is not used, and stays readable by its commands: the
provisioner cancels it in Lucille. After Lucille ends a pair, a restart with the old code stops with an error:
the provisioner makes a new code.

The pair and the policy live in `/home/lucille`, so a provisioner keeps that folder on the user's volume.
The marker does not: it is in the image's `/etc`, so a volume alone never makes a host hosted.

## What the provisioner must do (Lucille policy as of 2026-12-24; not proven by this repository)

The host cannot make itself a sandbox. For `shell.run` to be safe, whoever starts this image must:

- run it under gVisor (`runsc`) or a stronger boundary, never as a privileged container, with every
  capability dropped (`--cap-drop ALL`), `no-new-privileges`, no host mounts and no Docker socket;
- keep Lucille's own credentials and private network out of it, and allow only the network the design
  names (an allowlisting, logging proxy that blocks private ranges, cloud metadata and Lucille's servers, but
  leaves the Switchboard hub reachable: the host works through it);
- cap CPU, memory, processes and disk with the sandbox's own limits: the host limits only a command's
  wall-clock time and output, and the time limit misses a program that detached itself (`setsid`);
- stop the container to end the work: nothing less is sure to end everything a command started;
- treat the pair's secret as readable by every command run here (decisions/0006 §3), and end the pair in
  Lucille when the sandbox is thrown away;
- give each user their own container and volume, never shared;
- never mount the marker, or a file at that path, from outside the image.

## Not here

`files.read`, `files.write` and `files.list` (`shell.run` covers them for now), a live view of the browser,
and anything that makes the container start on demand: those are the provisioner's and later items.
