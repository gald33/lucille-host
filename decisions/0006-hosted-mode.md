# 0006: Hosted mode, and `shell.run`

Author: lucille-host maintainers. Written 2026-12-24. Status: **draft; built in the pull request that
adds it.** It extends [0001](0001-host-design.md) ("What the host is", the closed operation set, "Execution
rules") and relaxes one sentence of it, in one place. It leans on [0004](0004-running-as-root.md) (the host
refuses uid 0).

Where this record says what Lucille's backend or its provisioner does, it describes the other side of the
protocol, and is marked "Lucille policy as of 2026-12-24; not proven by this repository", as in 0001.

## 1. What is asked

Lucille's owner asked, on 2026-12-24, for a **hosted Capsule**: a computer Lucille provides, for a user who has
no computer of their own switched on, which Lucille treats as one more paired computer. It is the same
program in a sandbox that Lucille runs and throws away (Lucille policy as of 2026-12-24; not proven by this
repository: a gVisor container on a dedicated virtual machine, one per user).

A computer that exists to be worked on needs a terminal. The host has none, by design: the promise this
repository makes, in [PRIVACY.md](../PRIVACY.md) and [CLAIMS.md](../CLAIMS.md) C1, is that it "never runs code,
a shell or a command line sent by Lucille". Every operation is a reviewed argv template whose only free
parts are values that go after `--`.

## 2. The decision

1. **One operation breaks that promise: `shell.run {root, cmd, timeout_s}`.** It runs `cmd` as the script of
   `/bin/bash --noprofile --norc -c -- <cmd>`, in the folder `root` names, as the host's own unprivileged user,
   with the host's fixed environment (`PATH=/usr/bin:/bin`, the C locale, and `HOME`), standard input
   `/dev/null`, its own process group, a time limit of `timeout_s` (1 to 300 seconds, never more than
   `MAX_TIMEOUT_S`), and the output rules every operation has: decoded, redacted, capped at 64 KiB a stream.
   `cmd` is 1 to 1024 characters with no U+0000 (a request is at most 16 KiB, rule `request-size`, and a character outside the Basic Multilingual Plane measures 12 bytes once escaped).
2. **It exists only in hosted mode.** Outside it the entry is unavailable: `ops enable shell.run` is refused,
   a policy file that names it leaves it out of what runs, a request for it is refused `not_enabled` before
   anything starts, `host.describe` does not list it, and `ops list` leaves it out (spec/CLI.md).
3. **Hosted mode is a fact about the computer, not a setting.** The host is hosted only when
   `/etc/lucille-host/hosted` is a regular file (not a link) that root owns and neither group nor others can
   write, in folders that root owns and neither group nor others can write, whose first line is exactly
   `lucille-host-hosted/1`, on Linux, with the host running as an unprivileged user that cannot write the file
   or its folder. `src/lucille_host/hosted.py` reads this each time it is asked and fails closed on any doubt.
   - The path is a constant. No environment variable, command-line option, policy field or protocol field
     names it or turns the mode on.
   - Nothing the host runs as its own user can make or change the file; making it takes root. The image
     does it in a `RUN` step (`hosted/Dockerfile`).
   - A Mac is never hosted: the rule is Linux-only. The Mac app does not ship the file and nothing in it
     writes one.
4. **`host.describe` says so, additively.** In hosted mode its document carries `"hosted": true`; anywhere else
   the key is absent, so a host outside a sandbox writes the document it always wrote. It is not a field of
   the policy digest: the digest covers the policy, and the mode is not policy.
5. **Nothing else changes.** The other operations, the closed catalog, the refusal order, the policy rules,
   the audit log, pause, kill and drain apply to `shell.run` as to any operation. No new refusal code: an
   operation this computer cannot run is `not_enabled`, as for `github.read` where its program is missing.
   `files.read`, `files.write` and `files.list` are **not** in this record: `shell.run` covers them while
   the hosted computer is new, and each would be a reviewed operation of its own, with its own record.

## 3. Why this is safe only in a sandbox: the threat model of the relaxed promise

The promise held the host to a short, reviewed list so that a request could never be turned into code. What
backed it was that the host runs as the user, on the user's own machine, among the user's own files, keys and
sessions. `shell.run` is exactly the operation that makes a request into code, so what protects the user is
no longer the operation but where it runs.

**What `shell.run` lets Lucille do.** Anything the host's user can do inside the container: read and write the folders that user can reach, run any program the image holds,
reach whatever the network allows. It does not widen what a root-owned file or another user's file protects.
The output limits hold. The time limit bounds the command and its process group, not everything it starts: a
program that detaches itself (`setsid`) runs on after the timeout, a kill or a drain, until the container is
stopped (`tests/test_hosted.py`: `test_a_detached_program_outlives_the_time_limit`). So what bounds the work
of a hosted computer is its container: its CPU, memory and process limits, and being stopped.

**Who may ask.** Only Lucille, over the pair, in a work room, as for every operation (0001, "Transport").
This record changes who may ask for nothing. A malicious or compromised Lucille, or anyone who holds the
pair, **can run commands in a hosted sandbox**, and that is the intended use. On a user's own computer the
same party can run none, which is why the mode must not be reachable there.

**What the mode must keep out.**

| Attack | What stops it | What does not |
|---|---|---|
| A request turns the mode on | The mode is read from a root-owned file; no request field, policy field or CLI option can write or name it; `ops enable shell.run` is refused where the file is absent | |
| The user's own host user turns it on | The marker is root-owned and in a root-owned folder; `os.access` for write must fail; the rule refuses a link, a non-regular file, another owner, a group- or other-writable file or folder | |
| A user on a Mac or in a Linux session runs a file in place | Linux only, and the host is never uid 0 (0004) | |
| A user is root on their own Linux computer and makes the marker | | **Not stopped, and not meant to be.** That user owns the computer; the promise protects them from Lucille, not from themselves. The effect is that `shell.run` can then be enabled by that same user's own `ops enable`, never by Lucille. Said in [CLAIMS.md](../CLAIMS.md) C1 and the README |
| A sandbox escape: a command breaks out of the container | Not the host's to stop. The sandbox is: gVisor, no host mounts, no credentials of Lucille's in the container, no route to Lucille's private network, a per-user volume (Lucille policy as of 2026-12-24; not proven by this repository) | The host proves none of that, and a host in a container that is not a sandbox is not safe to mark hosted. The image README says what the sandbox must be |
| The image carries a secret | Nothing is built in: no pair secret, token or credential. `tests/test_hosted_image.py` builds it and looks in every layer | A secret placed at run time, by a provisioner, is the provisioner's |
| Mixing: a hosted volume mounted on a user's computer | The marker is in the image's `/etc`, not on the volume, so a volume alone does not make a host hosted | |

**What still holds for a hosted host.** It never runs anything outside its catalog; `cmd` is data for the one
entry, in one argument after `--`, never spliced into another argv; no other argument reaches a shell. The
host hands its child none of its keys, and only `HOME` from its environment; its output is redacted (a token's
shape) and capped; it is killed with its whole process group on timeout, kill or drain (a program that left the group
is not). A command can still read and write anything the host's user can, including the host's own state under
`$HOME`, **and the pair's secret, which `--store-file` keeps there in a file of that same user (mode 0600)**.
So any command, and any package or script it runs, can read the secret and take it out of the sandbox; whoever
holds it can answer as this hosted computer until Lucille ends the pair. It is this one sandbox's pair and
opens nothing else; `shell.run` takes
`root` for its working folder and does not confine the command to it. A hosted computer therefore must
treat everything in the container as reachable by Lucille. That is what the sandbox is for, and what the
claims below now say.

## 4. What changes in what the repository claims

The sentence in [PRIVACY.md](../PRIVACY.md), the README and `claim.txt` that said "It never runs code, a shell
or a command line sent by Lucille" now says "...except in a hosted sandbox: a machine Lucille runs for you,
never your own computer, where it can run a shell command Lucille sends; it exists nowhere else." The three
are one text (`tests/test_claim.py`). [CLAIMS.md](../CLAIMS.md) C1 and C2 name the exception, the marker and
the tests. The claim about your own computer is as strong as before: on it, no request can add, enable or
run `shell.run`, and `tests/test_hosted.py` and the conformance scenarios `shell-run-refused-outside-hosted`
and `shell-run-cannot-be-enabled-outside-hosted` show it, with no process started and the policy digest
unchanged.

The AST lint is unchanged: the host starts a process only in `_exec.py`, and `shell.run` goes through it.
`shell=True` is still forbidden everywhere. `bash -c` is the catalog's own argv, a reviewed entry, not a
`shell=True` call.

## 5. Choices made in building it

- **The marker, not a flag.** A `--hosted` option or an environment variable would have been simpler, and
  anything the host's user can set, a user on their own computer can set by accident (a pasted line, a shared
  profile). The marker takes a root act.
- **Read on each use, not at start.** A marker that appears or goes away changes what the host offers at the
  next request, with no restart. The cost is a few `lstat` calls per decision.
- **`hosted_only` in the definition hash.** An upgrade that changes it turns an enabled entry off, as for any.
- **An operation that cannot run here is `not_enabled`, not a new code.** Adding a refusal code is a minor
  protocol change that a Lucille that has not accepted it would read as an unknown code; `not_enabled` already
  means "this host will not run it".
- **`hosted: true` appears only when true.** A host outside a sandbox writes the same document as before, so
  no receiver that has not accepted the key ever sees it. The protocol changelog says Lucille sends
  `shell.run` only with `min_host_version` set to the first release that has it.
- **The time limit is the request's.** `shell.run` has a base limit of 0 and adds `timeout_s`, so a request
  cannot ask for more than `MAX_TIMEOUT_S` (300 s) and cannot get less than it asked.
- **The policy is written at each start.** The image's entrypoint enables `files.sha256` and `shell.run` on
  the folder `work` every time it starts, because the policy is in the user's home, which a provisioner may
  keep on a volume made by an older image.
- **`PATH` stays `/usr/bin:/bin`.** The image puts its tools there; a tool elsewhere is run by its full path.

## 6. Not decided yet

- Whether `files.read`, `files.write` and `files.list` come, and whether they are hosted-only.
- A CPU limit for `shell.run`, beside its wall-clock one. The host has none for any operation; a sandbox
  limit (cgroups) can cap it, and the image README says the provisioner should.
- Whether the browser and its live view are operations of this host (Lucille's plan treats them as later).
- How a hosted host is told it was moved to another sandbox: its pair is Lucille's to end and remake.

## 7. Pairing with nobody there

On a user's own computer two things protect a pairing: the host answers only a code delivered for a Connect
request it made (0002 §11.4), and a person compares the SAS on both screens (0001, "Pairing"). A hosted
sandbox has no person and no chat. It is started for one user by the party it is about to pair with, and that
party's provisioner hands it the code.

- **`pair provisioned`**, in hosted mode only, reads one pairing code on standard input, answers it, waits for
  Lucille to collect the answer, and opens the gate. Outside hosted mode it is a word `pair` does not know.
  The two calls that skip the nonce and the person (`Session.accept` with no nonce,
  `Session.open_provisioned`) check hosted mode themselves, so no other caller can skip either.
- **What replaces the comparison.** The SAS catches somebody between the two sides of a code. Here the code
  never crosses a channel the user sees or an attacker is offered: Lucille's backend gives it to the
  provisioner, which puts it in the sandbox (Lucille policy as of 2026-12-24; not proven by this repository).
  Whoever can read it there runs the machine, and can read the pair itself. The hub check, the refusal of a
  code that carries a token, and Switchboard's single use of a code all still apply.
- **What it does not protect.** A provisioner that hands over somebody else's code pairs the sandbox with them.
  That is the provisioner's to get right; nothing of the user's is in a sandbox that has not paired yet.
- **The code's way in.** The image's entrypoint takes `LUCILLE_HOST_PAIR_CODE` from its environment, removes it,
  and passes it on standard input, never as an argument. The host reads no such variable. The code is spent
  once answered. The container's settings, and its init process when it has one, keep the variable, so whoever
  can inspect the container, and a command run in it, can read a spent code.
- **Starting again.** A sandbox that holds its pair ignores the code, and one stopped between answering and
  opening the gate goes on from there. The entrypoint pairs first and writes the policy after, because a
  new pair starts from the fresh policy.
- **The log.** The SAS and the code are printed nowhere: standard output is the sandbox's log. The audit log
  says `provisioned`, beside `accepted` and `gate_opened`.
