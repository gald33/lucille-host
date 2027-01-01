# Threat model

**Status: partly built.** Built: the guards CI runs and the lock it installs from; the catalog, argv-only
execution with user values after `--`, path containment, the environment allowlist, the local policy, the
audit log, `pause` and `kill`, and drain; pairing, its hub check and the local SAS gate; the read loop, and
with it the envelope checks, dedupe and expiry; the private `XDG_RUNTIME_DIR` against a planted signer
socket; `forget`; and supervising `run`: its lifeline on standard input, the policy reloaded as it changes
and acted on not at all while invalid, and the refusal of a downgrade; the release workflow
(`release.yml`), with its checks of the attestations PyPI holds for the release and for the Switchboard
release the lock pins, which runs on each release's tag (it has not run yet, and `v0.1.0` is the first);
`github.read`, off by default, with its `GET`-only listed paths on `api.github.com` and a credential bound
to that host; the four `gmail.` operations, off by default, with a credential bound to `imap.gmail.com`,
read-only IMAP commands, their bounds on what one request returns, and the hiding of HTML elements marked
hidden; Connect, the pairing flow of [decisions/0002](decisions/0002-macos-app.md) §11.4 and §11.5,
against an intercepted or phished pairing code; `files.search`, with no hidden
file searched, no ignore or configuration file read, no link followed, and no folder searched that holds
the host's own; Capsule's build pins, for an app not released (its Python runtime by sha256, and the build
backend and the locked wheels by hash: `tools/macos/pins.toml` and `tools/macos/build-constraints.txt`);
and the conformance suite, with scenarios for some of the design record's invariants:
[CLAIMS.md](CLAIMS.md) names each, and the claims with none still say "pending, conformance". Protected tags and the `pypi` environment's
required reviewer are repository settings, which no file here can show. No other protection below is
built yet. [decisions/0001](decisions/0001-host-design.md) lists what a later release adds before anyone
other than the repository owner pairs a computer. That nobody else pairs until then is Lucille policy as of
2026-10-27, not a property of this program, and not proven by this repository. The full design is
[decisions/0001-host-design.md](decisions/0001-host-design.md).

## What the host protects

- Files and folders you have not enabled.
- Your passwords, keys and browser sessions, unless they are inside a file an enabled operation reads.
- Your computer, from running anything other than the operations built into the release, with the
  arguments their schemas allow.

## Who the host trusts

- **Your user account and your OS.** Anything running as your user is outside this model (see "Out of
  scope").
- **The release you installed:** its operation catalog, which is reviewed in public, and its
  dependencies, among them agent-switchboard 2.6.x and keyring. CI runs against the exact versions
  pinned in `uv.lock`. The package itself declares ranges (`agent-switchboard==2.6.*`, `keyring>=25`),
  and `pipx` or `uv tool` resolve those on the day they run, without reading the lock. The host accepts
  keyring's backend by its module and class name, so a keyring that moved that class would make such an
  install refuse the system keyring, failing closed. How a release carries exact pins to your install is
  not decided yet. The disk image of Capsule, the Mac app, is one
  way: its build installs the lock's exact pins, by hash. Its Swift sources are in `macos/` and its build
  scripts in `tools/macos/`, and it is not released yet.
- **For Capsule, also what builds it.** The app embeds a CPython runtime from python-build-standalone,
  pinned by sha256 in `tools/macos/pins.toml`. Its host wheel is built with a build backend pinned by hash
  in `tools/macos/build-constraints.txt`. uv builds that wheel, reading no uv configuration file and no
  `UV_*` variable, either of which could turn off the isolation that keeps the pinned backend in use.
  The build downloads each locked wheel from the URL in `uv.lock` and refuses it unless its sha256 is
  the lock's, and uv installs them with hashes required. The workflow pins uv by version, not by
  hash, and the `setup-uv` action, pinned by commit, downloads it. The app is compiled and signed on
  GitHub's hosted `macos-15` runner, with the Xcode version the pins name, from that image. Whoever
  controls the runtime's releases, uv's releases, or the runner image and its toolchain, could change
  what the app runs.
- **Not Lucille's backend.** The host treats every request as possibly hostile. Lucille's backend is
  bounded only by what you enable, on the folders you add.

## Threats and what bounds them

| Threat | What bounds it | What is left |
|---|---|---|
| A compromised or prompt-injected Lucille backend | The release catalog, the operations you enable and the folders you add. Every v0.1 operation is read-only but `credential.ask`, which only records an ask on this computer: a credential is saved only by your own `credential answer`. Only `host.describe` is on after pairing. `pause` and `kill` work offline. | Anything enabled operations can read under enabled folders, while the host runs. With Capsule, the Mac app, the host runs while the app is open; with its Open at Login on (Set Up's Done, with its box checked, or the Settings menu's switch asks macOS to turn it on), that is whenever you are logged in. |
| A compromised or prompt-injected Lucille using a credential stored here | `github.read` is off by default. On, it makes only `GET` requests, on the listed paths, to `api.github.com` alone, with a credential bound to that host and in a GitHub token's form, from a separate process that `run` starts; Lucille names the credential and never gets its value. The token's own scope. `pause` and `kill`. | Whatever that token can read on GitHub, while the host runs with `github.read` on. |
| A compromised or prompt-injected Lucille reading your Gmail | The four `gmail.` operations are off by default. On, each signs in to `imap.gmail.com` alone, on port 993 with TLS, with a credential bound to that host and in the form of an address and a 16-letter app password, from a separate process that `run` starts; it sends only read-only IMAP commands (`EXAMINE`, never `SELECT`; `BODY.PEEK` fetches, which leave a message unread) and returns at most 50 messages' headers per search and 32 KiB of one message's text per read, never an attachment's contents; Lucille names the credential and never gets its value. At most 60 sign-ins in 10 minutes. `pause` and `kill`. | Every message in the account, every label, read a request at a time while the host runs with a `gmail.` operation on. Google does not scope an app password: it opens all of IMAP, so read-only is a property of this program's commands, not of the password. |
| A compromised or prompt-injected Lucille asking you for a password (phishing through this program) | `credential.ask` is off by default. On, the ask is shown by this computer, never in chat: in a terminal, by `credential answer`. Capsule has no dialog for an ask yet, and no switch for `credential.ask`; it is turned on with `lucille-host ops enable`. The host lays out the service, the name and the hosts; Lucille's words come last, each of their lines starting "Lucille says:", with no character that moves, hides or blanks out text and no run of spaces. Lucille can ask only for a service this release has a template for (`github`, `gmail`), and the credential is bound to that template's hosts (`api.github.com`, `imap.gmail.com`), never to a host Lucille names. The value must be in the template's form (a GitHub token; an address and a 16-letter app password), so an account's own password is not saved through an ask. Declining is the default: anything but `yes`, not answering in 240 s, another ask waiting, or an ask within 10 minutes of the last one, for any credential, all decline. Lucille learns only "saved" or "declined". | A user who types a token or an app password with wider reach than they meant: the template binds where it goes, not what it opens. While an ask waits, the host runs no other request. |
| Account takeover through mail Lucille reads | Nothing in this program. A password-reset link or a one-time code in a message is text like any other, and `gmail.read` returns it. | A compromised Lucille that can read your mail can read the reset links and codes sent to it, and use them to take over other accounts tied to that address. Turn the `gmail.` operations on only while you need them. |
| Instructions hidden in an email, aimed at Lucille's assistant | `gmail.read` turns HTML into text and drops scripts, styles and elements marked hidden (`hidden`, `aria-hidden="true"`, or a style of `display:none`, `visibility:hidden`, `font-size:0` or `opacity:0`). Lucille's own defences, which this repository cannot prove. | Text hidden by other means (white on white, positioning, tiny but not zero sizes, images) reaches Lucille, as does visible text written to steer an assistant. Whoever can send you mail can write to Lucille's assistant. |
| A compromised or prompt-injected Lucille reading your WhatsApp | The three `whatsapp.` operations are off by default, and read only a folder you added: the one that holds the WhatsApp Mac app's `ChatStorage.sqlite`. On, each copies that file and its log, from a separate process that `run` starts, reads the copy with `PRAGMA query_only`, connects to nothing and sends nothing; it returns at most 200 chats' names, 50 messages per search and 200 per read, each message's text cut at 4 KiB, never the phone number or WhatsApp id behind a chat or a sender (a name the app shows, or a message's text, may hold one), a photo, a voice note or a file. The copy is in the host's own state folder. The host removes it when the child ends, even when it killed the child, and the next child and the next `run` remove any copy a host that stopped abruptly left there. `pause` and `kill`. | Every chat the Mac app holds, what other people wrote you included, read a request at a time while the host runs with a `whatsapp.` operation on. They did not agree to that. A one-time code or a reset link someone sent you on WhatsApp is text like any other. |
| Instructions hidden in a WhatsApp message, aimed at Lucille's assistant | Lucille's own defences, which this repository cannot prove. | Whoever can message you on WhatsApp, or post in a group you are in, can write to Lucille's assistant while a `whatsapp.` operation is on. |
| A bad hosted image published to the registry | `hosted-image.yml` runs from `main` only. The job that builds and tests can publish nothing; the job that publishes runs no code of this repository and pushes only the bytes that passed. Whoever runs the image names it by digest, so a new image changes nothing that runs until someone names it. | Nobody approves a publish: a merge to `main` that touches the image's sources publishes one, and `main` has no branch protection (2026-12-27). The Dockerfile takes Debian's packages as they are that day, and uv by version, not by hash, so a rebuild is not reproducible and trusts both. The hash file between the two jobs catches damage, not tampering. |
| An intercepted or phished pairing code | No pairing code is pasted. The host answers a code only from a Connect request it made itself: delivered into that request's drop room, signed by Lucille's key pinned in this release, from the chat account whose username you typed, with a note that names that request's nonce (decisions/0002 §11.4, §11.5). Anything else is refused, in every shell; the one exception is a hosted sandbox, where the host answers the code its provisioner gave it at its first start ([decisions/0006](decisions/0006-hosted-mode.md) §7). The code must also name Lucille's hub (`https://switchboard.lucille-ai.com`) and carry no token. Nothing else is accepted, except a loopback hub that the local config names, for the conformance suite. The short code (SAS) is compared and confirmed on both screens: the host shows it, and until you confirm on the computer that Lucille's page shows the same, it touches nothing, accepts nothing, posts nothing and runs nothing (what Lucille's page shows, and its own confirmation, are Lucille policy as of 2026-10-27; not proven by this repository). | A user who confirms without comparing. Someone who reads the connect code, in the chat or on the screen, can spend the request, or redeem Lucille's code first; the host then refuses, says the code leaked, or warns that the code may be known to someone else, and nothing is connected (decisions/0002 §11.7). |
| Someone else's pairing code: an attacker pairing your computer to themselves | The hub check; the local SAS gate, which catches this only when you compare against Lucille's own page; only `host.describe` enabled after pairing. | A user who confirms the SAS the attacker shows (it matches the host's), or confirms without comparing, then enables operations. |
| A leaked `pair:<name>` key, offered work-room key, or pair secret | Only two places hold the pair, and both hold it with the `pair:<name>` key: the host's store (local, owner-only) and Lucille's database (encrypted with Lucille's master key: Lucille policy as of 2026-10-27; not proven by this repository). Signing requests with a key pinned at pairing would not help, because every leak path found exposes that key with the pair. The response is to remove the computer in Lucille, or run `lucille-host forget`, and pair again. v0.1 has no heal command. That analysis was made for `pair:<name>`'s key. It has not been repeated for the work rooms Lucille offers over the pair, whose keys also sit in each side's share store and in the pair room's offer records. The full analysis is in the design record's threats table. | Whoever holds the key can read and forge traffic, and ask for enabled operations, until the pair is replaced. |
| A malicious payload: shell metacharacters, path traversal, flag or environment injection | Argument schemas; argv only, never a shell (but `shell.run`, which exists only in a hosted sandbox: the next row); user values after `--`; paths resolved one name at a time beneath their folder, never through `/proc`, never into the host's own files, and never to a FIFO, socket or device; an environment built from an allowlist; the conformance suite. | None known. |
| A web page, in a hosted sandbox's own browser, that lies, breaks out of Chromium, or tells Lucille what to do | The `browser.` operations exist only in hosted mode. An act that would pay, delete, sign in or send is put back to Lucille to ask the user, and is done only for the very act and values shown; passwords, cards and one-time codes are never typed ([decisions/0007](decisions/0007-hosted-browser.md)). | Recognising such an act can miss one. That a person agreed is Lucille's to hold (Lucille policy as of 2027-01-01; not proven by this repository). Chromium's own sandbox is off in the container, so a page that breaks out of it reaches what `shell.run` reaches, and the container is what holds it. |
| A compromised or prompt-injected Lucille against a hosted sandbox, or the mode reached on a computer that is not one | `shell.run`, an operation that runs a shell command Lucille wrote, exists only where the host is in a hosted sandbox: a root-owned marker file, in a root-owned folder, that the host's own user cannot write, on Linux, with the host not uid 0 ([decisions/0006](decisions/0006-hosted-mode.md), `src/lucille_host/hosted.py`). No request field, policy field, option or environment variable names it or turns the mode on; anywhere else the operation cannot be enabled and a request for it is refused `not_enabled` with no process started (conformance scenarios `shell-run-refused-outside-hosted` and `shell-run-cannot-be-enabled-outside-hosted`). In a sandbox its command gets the host's fixed environment, a time limit and the output caps. | A hosted sandbox is a computer Lucille runs: Lucille can run any command in it as the host's user, by design, so nothing in it is private from Lucille. Whether the sandbox contains a command that breaks out is the sandbox's, not this repository's (gVisor, no host mounts, Lucille's own credentials kept out: Lucille policy as of 2026-12-24; not proven by this repository). A user who is root on their own Linux computer can make the marker there: that user already owns the computer. A hosted host's command can write anything its user can, the host's own state included. |
| A malicious release, or a compromised maintainer account | Protected release tags; a `pypi` environment that needs the repository owner's approval; PEP 740 attestations (they prove where a release was built, not what it does); a public diff of the catalog and of `CLAIMS.md`; exact pins in the lock CI uses; no auto-update. | A validly attested malicious release from an account that holds both tag and environment rights. |
| A malicious or careless pull request | The guards in CI, which catch accidental and casual violations in the forms they list ([VERIFYING.md](VERIFYING.md) says what each cannot see); a maintainer's review of every pull request before it merges. | A change crafted to get past both the guards and review. |
| A compromised dependency, `agent-switchboard` included | Few dependencies, pinned exactly in the lock CI uses; Switchboard's own release provenance checked. For Capsule, the Mac app: the same pins, installed by hash from the list uv writes from the lock; uv pinned by version; the embedded Python runtime pinned by sha256; the build backend pinned by hash. | Dependency code runs with the host's privileges. An install with `pipx` or `uv tool` resolves the declared ranges on the day it runs, so it can get versions CI never ran. Capsule runs the embedded runtime, and code the runner's toolchain compiled, with the host's privileges. |
| Malware running as your user | Out of scope, and stated. | It can read the host's stores, edit the installed package and rewrite the log. |
| Another local user planting a signer socket for the Switchboard client | A private `XDG_RUNTIME_DIR` for the host's process, set before it builds any Switchboard client, pairing's included. That is the measure that covers every client: none finds a socket at its signer path. A freshly generated signing identity is also set on every client it builds. | Not tested across users: the test that plants a socket runs as one user. |
| An older release with a known flaw, started again | `run` refuses to start below the newest release that started `run` on the profile (exit 25), by the order of `min_host_version`. | `run --allow-downgrade`; another profile; the record is a file your account can change. |
| Hazards in the external programs an operation runs (config files, flags) | Each catalog entry is reviewed; executables by absolute path; the environment allowlist; `rg --no-config`. | Each new operation widens this surface. |

## Out of scope

- Malware or any other process running as your user.
- What Lucille's backend, the people who run it, or its AI provider do with a reply.
- The AI provider's own retention.
- Someone with physical access to an unlocked computer.

## Known gaps

- Every command, `status` among them, appends one line to a run record in the profile's state folder
  (spec/CLI.md section 16): the command's name, its process and parent, the app's runtime path where it
  runs from one, and when. It holds no argument, folder, credential, request or reply, and is kept at
  mode 0600 in a folder of mode 0700, but it still tells anyone who can read your files which of the
  host's commands ran, and when. It is there for the Mac app's checks; nothing reads it at run time.
  Any process running as you can also write a line of its own in the right shape, and the Mac app's
  placement check would take it as the app's own host: the record is the host's word only as far as
  your account is. And any command counts for that check, `--version` and `status` as much as `run`.
  Every command, `--version` included, also makes the profile's state folder, and each missing folder
  above it, at mode 0700, and sets the state folder to mode 0700 where it was there already.
- Switchboard's signer-socket hazard is shown for one user. That another local user could exploit it on
  Linux with `XDG_RUNTIME_DIR` unset is inferred, not tested.
- The leak-path analysis above has not been repeated for the offered work rooms.
- How long a reply can be late after a lid close, and whether Lucille has already failed the job by then,
  has not been measured.
- Redaction of secrets from output is best effort. It is not a protection this model relies on.
- A path is checked before the operation runs, and the operation then opens it by the name the request
  gave. A process that swaps a folder inside an enabled folder for a symbolic link in between could send
  the operation outside it, and one that swaps a file for a FIFO could make it block. That takes a
  process able to write inside the enabled folder while the host runs, which "Out of scope" already
  covers when it runs as your user.
- A root is stored as the path you typed, so a root that is a symbolic link is followed to wherever it
  points when a request comes. A link repointed while the host runs (at your home folder, say) is
  checked against the flag for home folders only when the policy is next loaded: before the next decision,
  and every 30 s between `run`'s steps, an operation running or not. A step that waits on the hub can last
  longer, so `run` accepts no work room under a load that began 30 s ago or more.
- Whether a folder holds your home folder (and so needs the explicit flag) is decided by its path, by
  device and inode, through any other mount of the same filesystem that Linux's mount table lists (the
  source of a bind mount, a btrfs top level), and through macOS's Data volume; when the folder is added,
  the host also looks below it for your home folder's own path. A folder that reaches your home folder
  any other way is not recognised: through another filesystem (a FUSE or overlay view of it, say), a
  mount this process cannot see, or, on macOS, anything but the Data volume. A stalled network mount
  where that path would be below a folder hangs `roots add`; interrupt it.
- An escape from an enabled folder is defined by real path (spec/PROTOCOL.md §10). A bind mount, or a
  hard link to a file, made inside an enabled folder has a real path inside it, so it can reach a file
  outside it, and the host allows that (its own files aside, below). Only the local user can set either
  up.
- The host's own files are recognised by device and inode, so a second mount of one of its folders or
  a hard link to one of its files is refused too. A hard link made to an earlier version of a file the
  host has since replaced (it replaces the policy file whole on each change) is not.
- Only a running host enforces an operation's time limit and `kill`. If the host itself is killed (by
  SIGKILL, say) or crashes while an operation runs, the operation keeps running without its time limit,
  and `kill` cannot reach it; the audit log then ends at that operation's `start` line. Closing the
  terminal drains instead (SIGHUP is handled as SIGTERM is), unless the host was started with SIGHUP
  ignored, as `nohup` does, when it keeps running. Under `run --exit-on-stdin-eof`, the end of standard
  input drains it too: an app that quits, crashes or is force-quit leaves no host running, as long as no
  other process holds the write end of that pipe. An app whose drain does not end sends `SIGKILL` last
  (spec/CLI.md §13.3), and that leaves this gap.
- A stalled network or FUSE mount inside an enabled folder can hang the host: checking a path there, or
  waiting for an operation stuck on it, blocks in the kernel. The host gives up waiting for a killed
  operation after 10 s, but checking a path has no time limit, and `kill` is not seen while it waits. A
  drain, the end of standard input's included, then waits too: only a request still waiting for the
  policy, or held in a load of it, is not waited for. Loading the policy looks at each folder, so while
  `run` runs only the thread that handles requests and a loader thread of its own load it, never the one
  that drains. A start check of
  `run` that waits (a state file on a stalled mount, or on macOS a Keychain prompt) is not cut short by the
  end of standard input either. On Linux the keyring is not such a wait: a session bus that takes the
  connection and never answers is given up on after 5 s at the start (`insecure_keyring`), and each read
  or write of the keyring item after 60 s (`store_error`), when that process stops asking the keyring
  anything. The thread left waiting on that call is not stopped: it can outlive the timeout until the
  process exits, and a write it was making can still land. So the host treats such a write's result as
  not known, deletes or rewrites none of its own files on the assumption that it failed, and the next
  start reads the keyring item afresh.
- A process an operation starts that leaves the operation's process group (by calling `setpgid` or
  `setsid` itself) is not killed with the operation. The catalog's own
  programs start no such process. A command given to `shell.run`, in a hosted sandbox, can: a program it
  detaches outlives its time limit, a kill and a drain, and goes on until the container is stopped.
  Stopping the container is the provisioner's.
- Exact dependency pins reach CI through `uv.lock`, but not yet a user's install (see "Who the host
  trusts"). Capsule's build installs them, by hash, but no Mac release exists yet.
