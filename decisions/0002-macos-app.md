# 0002: Capsule, the Mac app (draft)

Author: lucille-host maintainers. First written 2026-10-29. Status: **draft.** A first, smaller build exists:
its Swift sources in [`macos/`](../macos/README.md), its build and check scripts in `tools/macos/`, and its CI
jobs in `.github/workflows/ci.yml`; "What is built today", below, says what it is. Everything else in this
record is planned. It extends [0001](0001-host-design.md) and changes it where §21 says so. A pull request
that changes this design updates this record in the same pull request.

**The goal.** A person who has never opened Terminal installs the host on a Mac, connects it to their
Lucille account, chooses what it may do, and can stop or remove it, without a terminal, without installing
Python, and without Homebrew. Mac first; nothing here may block a Windows or Linux version later (§24).

**Conventions.**
- The conventions of 0001 apply: "Lucille policy as of <date>; not proven by this repository" marks what
  Lucille's side does, "sb" cites agent-switchboard 2.6.0, and "Not decided yet" marks open questions,
  listed again at the end.
- "Apple" cites Apple's developer documentation, read on 2026-10-29.
- "Not yet tested on a Mac" marks a statement that rests on documentation or reasoning and is settled only
  by the hardware tests in §19.
- "Measured" means run on 2026-10-29 in a Linux container, not on a Mac.
- Every macOS dialog quoted here is quoted from documentation or reports, not seen on a Mac.
- "Seen in CI" means run on 2026-10-29 on a GitHub-hosted macOS runner, by the first build's workflow,
  `macos-app.yml`, which the `macos-app` and `macos-smoke` jobs of `ci.yml` have since replaced (§18). A
  result from those jobs names its run.
- **The app's name is Capsule** ("Capsule, by Lucille" where the brand helps), decided by the maintainer on
  2026-11-28, with the bundle identifier `com.lucille-ai.capsule`; the trademark search this record once
  planned before the first signed build is dropped (the maintainer, same day). The identifiers cannot
  change after the first signed build (§7). Where no name is needed, this record
  says "the app". Only what a user sees and the app's identifiers carry the name: the package, the command
  (`lucille-host`), its folders and profiles, and this repository keep theirs.
- **"Proposed, pending the maintainer's decision"** marks a part of this design that is not decided. Nothing
  builds on it until it is decided. Two parts carried it, the typed gate (§11.2) and the Connect flow (§11.4),
  until the maintainer decided both on 2026-11-21, in the forms §11 records. Neither is built yet, and until
  they are, 0001's pairing gate stands: the host shows the SAS, and the user types `y` if it matches Lucille's
  page. The app built today pairs on that gate: it shows the SAS, and the user clicks
  **They Match** ("What is built today").

## What is built today

The first build's Swift sources are in [`macos/`](../macos/README.md), whose README is the reference for
it, and its build and check scripts are in `tools/macos/`. It is not a release, and it is for people
developing the app. Its builds stay ad hoc signed, for the repository owner's own Mac (§3.2).
- **`Capsule.app`**, a menu bar app for Apple silicon Macs with macOS 15 or later, with no main window and no
  Dock icon; and **`Capsule-<version>-<commit>-adhoc-macOS-arm64.dmg`**, a disk image that holds it and a link
  to Applications.
- **Inside it**, a python-build-standalone CPython 3.13 at `Contents/Resources/runtime`, pinned in
  `tools/macos/pins.toml` by URL and sha256, with its own pip uninstalled, pruned by the reviewed list
  `tools/macos/prune.txt`, and its interpreter renamed `lucille-host-runtime` (§6). Into it, `uv` installs the
  exact wheels `uv.lock` pins for macOS, downloaded from the lock's URLs and checked against its sha256, and
  then the host's wheel, built from the checkout, all by hash. Then the bundled interpreter writes a
  `checked-hash` `.pyc` beside every `.py` of the runtime, and a second run of it checks each one byte for
  byte (§6). Beside the runtime are the wrapper `Resources/bin/lucille-host` for Terminal users, the licence
  texts in `Resources/licenses/`, the app icon `Resources/AppIcon.icns` with the menu bar icon's template
  PNGs beside it, and `Resources/MANIFEST.json` (§6).
- **The app drives the host only through its command line**, as
  `lucille-host-runtime -I -B -X utf8 -m lucille_host --profile mac-app <verb>`, with an argv and a fixed
  environment (`PATH=/var/empty`). It runs every verb on its own profile, `mac-app` (§9); builds before it
  used `default`, and nothing moves from one to the other. It reads JSON (§8) from every verb it runs:
  `--version`, `ops` and `roots`, `status`, the pairing verbs, `forget`, `kill`, `pause`, `resume`, `log`,
  `policy reset`, `policy previous`, `credential` (the Gmail window's) and `run`'s events. It decides only on their fields, a refusal by its
  `code`, and shows their words. It reads and writes none of the host's files, and opens no network
  connection.
- **Connect from Lucille's chat, on 0001's gate** (§11.4). The app asks for the chat username and passes it
  to `pair begin --json` on standard input, shows the connect code the user sends Lucille, goes on with a
  kept request through `pair resume --json` after a relaunch, shows the SAS from `sas_pending`, and the user
  clicks **They Match** (`pair confirm --json`) only if Lucille shows the same number in the chat, or **They
  Differ** (`pair reject --json`). It replaced the app's paste flow (§11.3), built first on 2026-11-02 on
  [0001](0001-host-design.md)'s gate; the host no longer takes a pasted code at all. The typed gate (§11.2),
  decided on 2026-11-21, is not built yet.
- **Supervision of `run`** (§9): `run --json-events --exit-on-stdin-eof` as the app's child, with the
  lifeline; the exit table; restarts with back-off, and the stop after five crashes in ten minutes; Quit and
  logout with the drain ladder and **Stop now**; paused at the next launch after a `kill`, and never resumed
  by the app on its own; **Disconnect from Lucille…**, which drains `run` before `forget --json`; and
  **Stop What's Running** (§14), shown while a request's process runs, which runs `kill --json` and leaves
  the host paused until the user resumes it.
- **Activity…** (§15): a window with what Lucille asked this Mac to do since the app opened, from `run`'s
  `request` events, in words, newest first, kept in memory only and at most 500; and, behind **Show the
  Host's Log**, the last 200 lines of `log --json --limit 200`, as the host wrote them.
- **Copy Diagnostics…** (§15), always in the menu: it reads `--json --version` and `status --json` again,
  and shows in a note the text it would copy, under a sentence that says leaving things out is best
  effort. The text holds the app's version, the host's and the contract's, the macOS version, and
  `status`'s fields of a closed shape, its folders by alias only, each checked against its shape and
  written as `unknown` when it fails. Only the note's **Copy**, the default, writes the pasteboard: that
  text, as plain text, through a text view's own Copy, so the app's code still names no pasteboard.
  **Cancel** writes nothing, and nothing is kept.
- **Reset Settings…** (§10, §14), offered only while the host cannot read the settings file: in the note
  behind the menu's line that says so, in the one behind `run`'s Needs attention line for `policy`
  `invalid`, and, while connected, in the Settings submenu. It asks first, with Cancel the default, then runs `policy reset --json`, which sets the file
  aside as `policy.invalid.toml` and writes the fresh policy, and takes `not_invalid` as done; Try Again is
  offered only for `policy_lock_failed`.
- **Set Up** (§3.1 steps 8 to 10, §11.6): the first time the status line says Connected after **They Match**
  was clicked in this run of the app, one window with pages opens by itself. **Add back what you had
  before?** comes first only when this run's own `pair begin` or `pair resume` child, for the attempt They Match
  confirmed, wrote `policy_reset`, and `policy previous --json` says the policy was set aside at or after
  the second that attempt started. It offers the folders and operations of the policy set aside that the
  menu's own gates can add, as unchecked boxes: the whole disk is shown with no box, whatever that policy
  marked it, and a folder already held, a path with U+FFFD, and an operation that is on, meant for testing,
  one this Mac can't run, one this release lacks or one an update turned off are left out. A checked
  folder goes through the menu's own steps (the home folder question first when its path shows it, then
  `roots add`), then `roots check`; a checked operation through its switch. Then **Folders Lucille may
  use**, with `roots check`'s answer for each folder in words, Add a Folder… and Remove; **What Lucille
  may do**, a switch for each operation but those for testing, `host.describe` as it is; and **Capsule is
  ready**, with **Done**. Closed before its last page, the menu offers **Set Up Folders and Abilities…**.
  Nothing is offered after a relaunch or for a pair confirmed in Terminal.
- **Open at Login** (§3.1 step 10, §3.3, §9). Set Up's last page has the box "Open Capsule when you log
  in", checked, and the sentence that announces macOS's notice. **Done** with the box checked registers
  the app itself as its login item (`SMAppService.mainApp`), and says what came of it from the state
  macOS then gives: nothing while it is on; "macOS needs your OK before Capsule can open when you log in",
  with **Open Login Items Settings** and **Not Now**, while it waits for approval; otherwise "Capsule
  couldn't turn on opening at login", with macOS's words behind Show Details when it gave any. While
  connected, the menu
  has a **Settings** submenu: **Open at Login**, whose checkmark is what macOS says each time the menu
  opens, and which registers or takes the item away; and **Reset Settings…** while the settings file
  can't be read. At launch while connected, the app reads the item's state, and only for
  `requiresApproval` says "Capsule won't start when you log in", with **Open Login Items Settings** and
  **Keep It Off**, which takes the item away. Neither Done nor the switch registers once `run`'s exit has
  said the Mac is not connected, though `status` may not have been read since, nor during a Disconnect.
  The item is taken away whenever the pair ends: `run`'s exit, or a `status` read the supervisor asked
  for, for `not_paired`, `leaked`, `expired`, `ended` or `forgotten` (not `no_gate`, whose pair stays
  until Stop Connecting forgets it); Stop Connecting, whose `pair reject` forgets a pair that was never
  confirmed here or whose gate record was lost, or finds none, as does any step of a pairing that finds
  none (`none`); a `status` that finds no pair once one was seen; and Disconnect, whether or not a
  quit came during it, once `forget` is done. Disconnect's note, when one is shown, then adds "Capsule
  won't open when you log in." when an item was taken away, or how to turn it off in System Settings
  when that failed. A pair Lucille ends while a quit drains `run` keeps the item until the next launch's
  `status` read finds it gone. Only the copy at `/Applications/Capsule.app` asks
  macOS anything about it, and each time it acts or checks at launch it writes one line on standard
  error, the state's name only. The note that says where the menu is now shows at launch only while no
  pair is confirmed, and always when the app is opened again while it runs: a launch while connected may
  be a login.
- **Only the copy at `/Applications/Capsule.app` acts** (§3.3, §13), with the name its `Info.plist` gives
  and the case of each letter as there, reached through no link. Any other copy (on its disk image or
  another disk, in a folder inside Applications, in the Applications folder in the home folder, anywhere
  else, or in Applications under another name, such as the Finder's Keep Both gives a second copy, "Capsule
  2") says why it can't run and how to fix that, offers **Quit**, and starts no host verb and no child:
  every child goes through one place, `HostCLI.spawn`, which starts nothing until the app opens its latch,
  with a token that only the judgement of that one path makes. Every such copy that judgement places
  outside the Applications folder (on a disk image or another disk, in a folder inside Applications, in
  the home folder's Applications, anywhere else) offers **Show Applications Folder** first, which shows
  that folder in the Finder and quits; a renamed copy, in that folder already, offers Quit alone. A
  renamed copy is told to go to the Trash only while another copy of Capsule is at
  `/Applications/Capsule.app`, a folder whose `Info.plist` gives the same bundle identifier; with none
  there, it is told to be renamed Capsule.
- **The folder checks** (§12, §3.3). Once a folder is added from the menu, `roots check --json <alias>`
  runs on it with the window and Cancel adding has, so that a question macOS asks comes then, not at a
  request from Lucille. A folder that opens, or a check that gives no answer, gets the menu's note "Folder
  added"; otherwise "Capsule can't open *name*", that the folder was added, and what Set Up's Folders
  page says of it, in that page's words (`SetupText.folderState`). Once the first launch note is closed,
  or at once while connected, `roots check --json` runs on every folder, with no window; while each one
  opens nothing is said, and otherwise one note names each that doesn't, in those words. A check that
  fails says nothing. Each note offers **Open Privacy Settings** when macOS blocks a folder; `missing`
  is words only, with no **Choose Again**. The Folders submenu shows, under a folder, what its last check
  found.
- **The one opener** (§20). A note's button, or one under a folder on Set Up's Folders page, shows the
  user a place in macOS, and only from that click: **Open Date & Time Settings** in the note behind the
  line that says the Mac's clock is off; **Open Privacy Settings**, at Files & Folders, never Full Disk
  Access, in the note that says macOS is blocking Capsule from a folder being added, and under a folder,
  or in the note of a folder, that `roots check` finds macOS refuses the host; and **Show Applications Folder**, then Quit, for every copy
  the app judges not to be in the Applications folder. The places are a closed list, and one call in
  `macos/App/SystemPlaces.swift` opens them; no text or request from Lucille, and no refusal of a request,
  offers one (the clock's place follows the clock state `run` reports, which the hub's refusals of the
  host's writes set), and the waiting page's sentence about the clock stays words only. When macOS
  cannot open the place, the note comes again with "Capsule couldn't open System Settings." (or "your
  Applications folder") first, and OK or Quit alone; for the button under a folder on Set Up's Folders
  page, which had no note, a note says it first, then what that page says of the folder and how to allow
  it by hand, with OK alone; the note of a folder's check comes again with its own words, then how to
  allow the folder by hand, as that page says it. What the two System Settings pages are called on each macOS, and that their
  addresses open them, is not yet seen on a Mac: `check_app.py places` opens each and prints what it
  shows.
- **The update notice** (§16). When `run` says that Lucille asked for a newer release (`host_too_old`), the
  app says so once, however many requests say so, in one note under one key, which a later request does
  not bring back once it is closed: "Lucille needs Capsule X or newer", X the highest version asked for
  when the note is drawn, which the app reads only in the protocol's form. It says in words where to
  get the newer release, and offers **Not Now**, the default, and **Prepare to Update**. While a notice is
  held, in memory only, the menu shows its line, which shows it again, and **Prepare to Update…**. Prepare
  to Update is the app's own Quit with no question: `run` drains, then the app quits. There is no
  **Download** button (the maintainer's decision of 2026-11-07).
- **Remove Capsule…** (section 17), in the Settings submenu. It asks first, in step 1's words and a
  mention of the saved app passwords and the activity log, which go with the settings, with
  Cancel the default, and offers **Save a Copy of the Activity Log…**, after which it asks again. Then it
  pauses the host, drains `run` with **Stop Now** as a Disconnect does, and runs `forget`, which takes the
  login item away with the pair; then `uninstall-data --yes` on profile `mac-app`, a host verb new with
  it (spec/CLI.md §7), which deletes the profile's two Keychain items and its folders; then it moves
  itself to the Trash and says whether Lucille was told, and quits. From the user's Remove to its end,
  the app starts only Remove's own verbs (the pause, Stop Now's `kill`, `forget` and `uninstall-data`),
  and once the data is deleted, none, so that no read makes the folders again.
- **The menu** shows the version and a status line read from `status --json` and `run`'s events, with a line
  for what needs attention, and offers Pause and Resume, the abilities (the operations, in the core's
  words, switched with `ops enable` and `ops disable` and set from the host's answer; one whose replies
  can carry a file's contents is turned on only after a question, though no operation in this release
  sends file contents), Set Up Folders and Abilities… while Set Up's window was closed before its last
  page, Add a Folder… (its name dialog starting from the alias the host suggests), the folders with
  Remove, Activity…, Copy Diagnostics…, Gmail… (the Gmail window, decisions/0003 "Second use",
  connected or not), the Settings submenu (Open at Login and Reset Settings… while connected,
  **Remove Capsule…** connected or not), the pairing items (Connect to Lucille…,
  Finish Connecting…, Stop Connecting…, Disconnect from Lucille…), and Quit Capsule;
  while a request's process runs, Stop What's Running; and, while Lucille needs a newer release, the
  update notice's line and Prepare to Update…. A copy that is not at `/Applications/Capsule.app` shows only
  the line that says why, and Quit Capsule.
- **It is signed ad hoc**, without the hardened runtime and with no entitlements, each Mach-O file with its
  own identifier and the interpreter with `com.lucille-ai.capsule.runtime` (§7). It is not notarized, so
  macOS refuses to open it normally.
- **`ci.yml`** builds it on every pull request and every push to `main`. Its `macos-app` job builds on
  GitHub's `macos-15` runner, runs each check in `tools/macos/check_app.py` and the host's whole test suite
  on a copy of the bundled runtime, then, with that copy's interpreter, an end-to-end check of pairing and
  supervision with a local hub and a stand-in for Lucille; its `macos-smoke` jobs run the same disk image
  on macOS 26 and 27, without the end-to-end check (§18, §19). Logs and UI snapshots are uploaded on every
  run. The disk image is uploaded only by a manual run whose every check passed, and kept 3 days.
  `macos-app` also runs `verify_app.py` on its disk image, and the job `macos-rebuild` builds the unsigned
  app again on another runner and compares it with `macos-app`'s (§18).
- **`tools/macos/verify_app.py`** (§18, §21), a user's check of a copy of the app, or on a Mac of the disk
  image that holds it, against its `MANIFEST.json`, the pins and the source in a checkout of the commit
  it names. It downloads the wheels, the host's wheel and the runtime archive again, each refused unless
  its sha256 is the one pinned, makes the files the build makes from them, and holds every file of the
  app to them. It never runs the bundled interpreter.

Not built yet: the typed gate (§11.2; decided on 2026-11-21), **Choose Again** for a folder `roots check`
finds `missing` (§3.3, §12; the checks say it in words only), the Welcome and main windows, updates,
the core's `diagnostics` verb and so the audit lines in Copy Diagnostics
(§15), Developer ID signing and notarization, ripgrep (`Helpers/rg`; the pins hold an empty
ripgrep commit until then, and `Resources/licenses/` has no ripgrep licence), and the release jobs. The
first build also departs from this record in these ways, among others; `macos/README.md`, under "Choices
made for the first build", says why for most of them:
- the command line runs with `PATH=/var/empty`, but with `/` as its working directory, not the host's own
  state folder (§9);
- operations meant for testing are not listed at all, where §13 hides them behind "Show diagnostic
  operations"; `host.describe` is not listed either: while it is on, the menu says what it shares in the
  app's own words, where §13 shows it with its switch; and when the core suggests no alias the app can
  use, the app suggests its own, written in Latin letters where macOS can, where §12 has only the core's
  (§12, §13);
- the `Info.plist`'s six folder usage keys hold the sentences on what Capsule is for, not the sentence §12
  plans (§12; whether macOS shows either is not yet tested on a Mac);
- the app refuses outright, besides `/` and the Data volume, the two folders between them, `/System` and
  `/System/Volumes`, which hold the Data volume (§12). Here the first build allows less than this record;
- the computer's gate is 0001's click, not the typed digits of §11.2, decided but not built (above). The
  buttons count only once the number is drawn in a window not wholly hidden, and **They Match** runs
  `pair confirm` only after a `status` read shows the same pair and deadline still pending. `pair confirm` names no
  pair, so a command run on profile `mac-app` from Terminal between that read and the confirm is not excluded;
  the app's own store verbs run one at a time. After **They Differ**, They Match stays off for that pair only
  while the app stays open: it keeps no memory of its own. A click gate does not protect the computer's side
  against an attacker who can rewrite Lucille's page, which §11.2 is for;
- a profile that holds more than one pair (`several_pairs`) gets no Disconnect: `forget` refuses it too.
  The app says it cannot end them, and `macos/README.md` gives the repair by hand (§9);
- the app reads `pair status --json` only while its pairing window is open (§11.3);
- the Quit question is asked only for the app's own Quit, and only while `run` lives, no Disconnect is
  under way and the user did not choose Prepare to Update; a quit by Apple event, a logout included, never
  asks. A quit during a Disconnect finishes it:
  `forget` runs once `run` has drained, before the app replies (§9);
- when no `state` arrives for 120 s, the app only says so; it neither restarts `run` nor closes the
  lifeline (§9);
- Activity says only the live `request` events in words. The host's log is shown as the host wrote it,
  behind a disclosure, under "As the host wrote it. Anything running as you can change this file.": the
  contract's `log_line` carries text only, which a shell shows as it is or not at all, and a typed history
  is not in version 1 (spec/CLI.md §6, §14). A request whose `run` ended before it finished reads "Stopped
  when Capsule's helper program stopped." (§15);
- Activity is a window of its own that the menu opens, not a part of a main window, and nothing in it can
  be selected, so nothing in it can be copied: the app's one copy of its own is Copy Diagnostics' Copy
  (§15), and the pairing field's Command-C and Command-X are AppKit's, for the user's own text;
- Copy Diagnostics is made by the app, from `--version` and `status`, not by the core's `diagnostics` verb,
  which is not built (spec/CLI.md §14). So it holds no audit line, and none of the host's words for
  people (a `message`, a refusal's words, which may name a path): of a refusal of `status`, its `code`
  alone. Besides what §15 leaves out, it leaves out the pair's name, the rooms, process ids, the settings
  file's path, and `status`'s `store`, `hub` and `offers_waiting`. Until the verb is built, the copy is the
  app's alone, and Terminal has no command that writes the same text (§15);
- Stop What's Running is not offered while `run` drains for a quit or a Disconnect, whose own ladder stops
  the operation: Stop now during a quit, `kill` after 330 s during a Disconnect. The menu offers it from a
  request's `started` to its `finished` (§14);
- Reset Settings… is a button in the notes behind the menu's lines that say the settings file can't be
  read, and an item of the Settings submenu (§14) only while connected, as Open at Login is. The menu's own line, from `ops list`'s refusal `policy_invalid`, offers it whenever the file can't
  be read; while `run` runs, its Needs attention line offers it too;
- the Settings submenu holds Open at Login and Reset Settings… while connected, and **Remove Capsule…**
  connected or not; **Disconnect from Lucille…** stays in the main menu, where §14 puts it under
  Settings, because the end-to-end check drives it there. Open at Login's checkmark shows `enabled` only: an item that waits for
  approval shows unchecked;
- steps 8 to 10 of §3.1 are the pages of one Set Up window of their own, which opens by itself once
  the status line says Connected, rather than pages after the Welcome window, and the menu stays: the
  Welcome and main windows are not built. Its last page, **Capsule is ready**, has step 10's box and
  sentence; closing the window there ends Set Up, as Done does, and registers nothing. Add
  back is offered only for a pairing this run of the app started and They Match confirmed in that same
  attempt, from Connect to Lucille… to They Match (§11.6): the app keeps nothing across a relaunch, so a
  pairing finished after one, or in Terminal, gets no offer. Nor does one finished from **Finish
  Connecting…** after its pairing window was closed: that picks up whatever connection `status` shows
  waiting, which may be one started in Terminal, so the app does not tie it to the attempt whose child set
  the policy aside. The policy set aside stays, and `policy previous` lists it. An operation an update
  turned off is not offered back, since its
  Review and Turn On is not built (§13); on What Lucille may do it says so as a fact, and its switch is
  the menu's. Set Up lists `host.describe` with its switch and the core's words, as §13 has it, where
  the menu does not. The Folders page offers **Open Privacy Settings** under a folder whose check is
  `denied_by_macos`, and says `missing` in words, with no Choose Again button (§12), as do the notes
  of the checks at launch and after Add a Folder… ("What is built today");
- Remove Capsule… decides, where section 17 does not: it is off while the pairing window is open or
  `pair` runs, and while a Disconnect or a quit is under way. **Save a Copy of the Activity Log…** saves
  the host's log as `log --json` gives it, every line the host keeps (`--limit 1000000`), one per line,
  not the Activity window's requests, which the app keeps in memory only. A `forget` that does not end
  the pair stops Remove there: nothing is deleted, the host stays paused, and `run` starts again, as after
  such a Disconnect. A refused or unanswered `uninstall-data` stops it too, the pair already forgotten:
  the app stays, and Remove can be chosen again. A quit during Remove finishes `forget`, as a quit during
  a Disconnect does, and deletes nothing; a quit while `uninstall-data` runs waits for it, and then the app
  goes to the Trash with no note. The app moves itself with the file system's own call, not the Finder;
  when that fails, its note says to drag it there. Step 1's words are the app's, not the core's (§8),
  and say also that the saved app passwords and the activity log are deleted;
- `uninstall-data --yes` decides, where section 17 does not: it works on the profile it is given, the
  app's `mac-app`, and so leaves `default` alone unless named. It takes the profile's `run` lock, its
  pairing lock and its settings lock, and refuses with `busy` while `run` or `pair` of the profile runs,
  and with `held` while the profile holds a pair or the work rooms of one gone. It holds the credential
  store's lock too. It adds one error code, `other_device`: before it deletes anything it reads both
  folders through, and refuses one that holds anything on another device, or is or holds a mount point
  (on Linux read from `/proc/self/mountinfo`, so a bind mount of the same filesystem is found; on macOS,
  where nullfs and bindfs take a private Apple entitlement, are read-only and report a device of their
  own, every mount is a device of its own, and a folder must be on the device of the folder above it,
  so one mounted at the folder itself is found), and, before it deletes any folder, finds each folder
  and the folders above it up to the home folder to be the ones it checked, by identity, through the
  descriptor it deletes with, as it refuses a folder that is a
  symbolic link (`state_invalid`); the deletion itself crosses no device, and the lock files of both
  folders go after everything else. It deletes the Keychain items under `lucille-host` and
  `lucille-host.credentials`, reading each back to check it is gone, before any folder, then the
  profile's state and config folders; the `lucille-host` folder around them stays. A Connect request
  still waiting goes with them, as `pair cancel` drops one. Run again on a profile with nothing left,
  it succeeds;
- a run the app stopped waiting for is counted as stuck, and said to hold up every change to folders and
  abilities, only when its verb takes the host's settings lock: of the short runs, `ops enable` and
  `ops disable`, `roots add` but the alias suggestion, `roots remove`, `policy reset` and Remove's
  `uninstall-data` (`pair begin` and `pair resume` take it too, but run as long-lived children, never as short runs). A run that only
  reads, left behind, is not counted, so no later change is blamed on it. Its own result still shows the
  menu's line that a folder check is stuck: such a read waits on a drive that stopped answering, and a
  change, which loads the same settings and looks at each folder, may wait on it too.

Where this record says what the app does, it describes the planned app.

## 1. What the Mac app is

- **One disk image, one app.** A signed, notarized and stapled `.dmg` holds `Capsule.app`. The user
  drags it into Applications.
- **The app is two parts.**
  - A small native menu-bar app, written in Swift. It shows windows and a menu, and it calls macOS.
  - The host itself: the release's own wheel, byte for byte as on PyPI, with the exact dependencies of the
    release's lock, inside an embedded CPython.
- **The app adds no power to the host.** It adds no operation, no protocol message, no listening port and
  no network connection of its own. Lucille can ask a Mac app for exactly what it can ask a `pipx` install
  for. The privacy claim in `PRIVACY.md` does not change (§21 lists two added sentences about macOS).
- **The Python core keeps every guard.** No GUI code enters `src/lucille_host/`. The runtime import
  allowlist does not grow. The core gains verbs and flags (§8, §10, §11, §15, §16 and section 17), all pure
  Python, all tested on Linux.
- **The command line stays.** A technical user can still install with `pipx` or `uv tool`, or run the host
  inside the app from Terminal (§6). The app keeps its own profile, so a `pipx` install on the same Mac is a
  separate host with its own pairing, folders, Keychain item and version record (§9).
- **English only in the first version.** All copy is English, from the core and the app. Localization, and
  right-to-left layout, are not decided yet.

## 2. Who it is for, and what "done" means

The user owns a Mac with Apple silicon and an administrator account, which is the macOS default for the
first user. They use Safari or Chrome and the Finder. They are signed in to Lucille. They are not expected
to verify anything; `VERIFYING.md` is for a technical friend, a reviewer or a journalist.

The app is done when:
1. **No Terminal.** Every step from Lucille's Computers page to "Lucille ran something on this Mac" happens in
   the browser, the Finder, the app or a macOS dialog.
2. **About 12 actions** take a first-time user from the Computers page to connected, with one folder and one
   operation on, in 10 minutes or less.
3. **No macOS dialog is a surprise.** The app or Lucille's page announces each one, just before it appears.
4. **Every mistake can be undone** inside the app or on Lucille's page (§3.3), except the two the table says
   are not: an unusable Keychain, and a bad release.
5. **Stopping is one click** in the menu bar. **Removing is one menu item** and leaves no secret behind.
6. **Three people who have never used Terminal** connect, add one folder and turn on one operation, watched
   and not helped. Every place they stall is fixed or explained on screen first (§19).

## 3. What the user does

### 3.1 The final form

1. On Lucille's Computers page: **Download Capsule for Mac**. The link points at this repository's
   GitHub Releases, never at a copy on Lucille's servers (Lucille policy as of 2026-10-29; not proven by this
   repository). The page states "A Mac with Apple silicon (any M-series chip, or MacBook Neo), macOS 15 or
   later" and how to check.
2. The user opens the download. A Finder window shows the app, an arrow and the Applications folder. They
   drag one onto the other. (A standard account may need an administrator's name and password here; that is
   the Finder protecting Applications, not this app.)
3. They open Capsule. macOS asks once whether to open an app downloaded from the internet; Lucille's page
   shows a picture of that dialog beforehand. They click **Open**.
4. **Welcome**: what the app does, in the claim's own terms, and "Nothing runs until you connect and
   confirm." One button: **Connect this Mac to Lucille**.
5. The app asks which chat the user talks to Lucille in (Telegram, today the only one) and their own username
   there: "Your Telegram username, as in @ada." It needs a public username, and says how to set one if the
   user has none (§11.5).
6. The app shows a connect code and "Send this to Lucille in your chat: connect 7KQ4M-X2D9P. It works once,
   within 20 minutes." It names the chat accounts that are Lucille's. The user sends it, from the phone or the
   Mac, and the app waits for Lucille (§11.4). Lucille answers in the chat and shows its 8-digit number there
   (Lucille policy, not proven by this repository). The app checks that the code came from the username the
   user typed, then says "Connecting as @ada on Telegram" (§11.5), shows the number with the last four digits
   hidden, `4071-••••`, and asks once for those four from Lucille's number; after a wrong entry, it asks for
   all eight. The user types them, and the app answers at once: "Matches." (§11.2)
7. The app shows **Connected** once Lucille's work room arrives.
8. **Folders**: **Choose a Folder…** opens the standard Open panel. The app suggests a short name, which the
   user may change (§12).
9. **What Lucille may do**: one switch per operation, all off (§13).
10. **Finish**: "Open Capsule when you log in" (on). "macOS will show a notice that Capsule can now
    open when you log in. That is expected. You can change it later in System Settings › General › Login
    Items & Extensions." **Done.**

From then on an icon in the menu bar shows the state and offers Pause, Stop what's running, Activity, and
Quit (§14).

As built, steps 8 to 10 are the pages of one Set Up window, which opens the first time the app says
Connected after They Match in that run of the app, with a page before them, **Add back what you had
before?**, when the new pairing set an earlier policy aside (§11.6); the menu bar icon and its menu stay
as they are ("What is built today").

### 3.2 The first form, for the repository owner's own Mac

Until the project's Apple Developer membership exists, the repository owner tries ad-hoc signed builds on
their own Mac only (§18). macOS refuses to open such a build normally; the owner opens it once per build
through System Settings › Privacy & Security › **Open Anyway**, or by removing its quarantine attribute.
Each new ad-hoc build is a new code identity to macOS, so its Keychain and folder prompts come again with
every build. That is the expectation, not yet borne out for the Keychain: on the owner's Mac on 2026-11-17
and 2026-11-18, a new build used the existing connection, and saved and read a credential, and macOS asked
nothing ([macos/README.md](../macos/README.md), What CI does not check, the Keychain). Nobody else is given
one, and nobody is told to work around the warning.

The first signed builds go only to the repository owner, as draft releases that are never published (§18).
They connect from Lucille's chat, as above (§11.4). The paste form they were first built with (§11.3) is gone:
the host refuses every pairing code that does not answer a Connect request of its own, in every shell.

### 3.3 Mistakes, and how they are undone

| Mistake | What the user sees | Fix, with no Terminal |
|---|---|---|
| Opened the app from the disk image, Downloads, or anywhere but Applications | "Capsule needs to be in your Applications folder" | Drag it there; **Show Applications Folder** opens the Finder (§6) |
| Sent the connect code with a typo | Lucille, in the chat: "No Capsule is waiting with that code" (Lucille policy, not proven by this repository) | Send it again; the Connect request lives 20 minutes |
| Never sent the code, or sent it too late | App: "Waiting for Lucille…", then "The code expired", with **Start Over**; if the last read before the expiry failed at the hub, or the hub lost the room's posts, the interference warning instead (§11.4, step 5) | A new Connect |
| Typed a username that is not the account the code was sent from, or sent it from another account | "This code was sent to Lucille from a different account. Nothing was connected. Check that you sent it to the official Lucille account, then start again." No screen names the other account (§11.5) | **Start Over** |
| Has no Telegram username | "Capsule needs your Telegram username. Set one in Telegram's settings, under Username, then come back." Lucille says the same in the chat (Lucille policy, not proven by this repository) | Set a username, then **Connect** |
| Typed the wrong digits | "That doesn't match. Type Lucille's whole number, all eight digits." After three wrong entries in all: "Nothing was connected. Start again from Capsule." | **Start Over** |
| Clicked **Don't Allow** on a folder prompt | "macOS is blocking Capsule from this folder" | **Open Privacy Settings** (§12) |
| Chose a folder that is too broad | A second sheet, safe choice as default (§12) | **Choose a Smaller Folder** |
| Moved, renamed or unplugged a chosen folder | "The folder documents can't be found" (from `roots check`, at launch and in Folders) | **Choose Again**, which removes the alias and adds the folder from the Open panel. A different folder later created at the old path is not detected (not decided yet, §12) |
| Turned off the login item in System Settings | On next open, while connected and only while macOS waits for approval (`requiresApproval`): "Capsule won't start when you log in". That macOS reads an item turned off there as `requiresApproval` is not yet tested on a Mac; if it reads it as not registered, the app says nothing | **Open Login Items Settings**, to turn it on there; or **Keep It Off**, which takes the item away, so that the note does not come again (that taking it away ends `requiresApproval` is not yet tested on a Mac). Nothing for an item that is simply not registered, which may be the user's choice |
| Quit the app and forgot | Lucille's page shows the computer as not answering (Lucille policy as of 2026-10-29; not proven by this repository) | Open the app |
| Paused and forgot, or a task was stopped at Quit or log out (§9) | A pause badge on the icon; at launch, "Capsule is paused" | **Resume** |
| The Mac's clock is off by more than 300 s | "Your Mac's clock is off by 7 minutes, so Lucille can't reach it" | **Open Date & Time Settings** |
| The settings file became invalid | "Capsule's settings can't be read, so it is doing nothing" | **Reset Settings** (`policy reset`, §10): folders and operations start from the fresh policy |
| The Keychain is locked or unusable (`run` exits 23) | "macOS's Keychain isn't available to Capsule" | **Try Again**; if it persists, restart the Mac, then **Copy Diagnostics** to ask for help. Not always undone in the app |
| An update turned an operation off | "Search inside files was turned off because the update changed it" | **Review and Turn On** |
| Lucille needs a newer host | "Lucille needs Capsule 0.3.0 or newer" (the minimum comes from Lucille's request; Lucille policy as of 2026-10-29; not proven by this repository) | Get the newer Capsule from where this one came from, then **Prepare to Update** (§16). There is no **Download** button (the maintainer's decision of 2026-11-07) |
| Chose **Keep Both** when dragging an update, making "Capsule 2" | "This copy is named Capsule 2, so it can't run" | With the other copy still in Applications: move Capsule 2 to the Trash, then drag the new app again and choose **Replace**. With none: rename Capsule 2 to Capsule. Never the Trash for a user's only copy |
| A release turned out bad, and the older one refuses to start after it (§16) | "This Capsule is older than the one you used before" | None in the app: the only fix for a bad release is the next release |
| Removed the computer on Lucille's page | "This Mac was disconnected in Lucille" | **Connect Again** |
| Dragged the app to the Trash instead of Remove | Nothing on the Mac; Lucille's page explains (section 17) | Reinstall, then **Remove Capsule…** |

## 4. Packaging

**What we chose.** One `.dmg` with one app and an Applications link, signed, notarized and stapled. No
install-time code runs. The bundle is assembled by a Python build script, held to the repository's AST lint,
from a SwiftPM-built executable and a runtime tree (§6).

**What we did not choose, and why.**
- **A `.pkg` installer.** It needs a second certificate (Developer ID Installer), and it normally needs an
  administrator password: a package can declare an install into the user's home folder instead, but reports
  say that is unreliable (Apple's installer-dev list; not yet tested on a Mac). With an administrator
  password its scripts run as root, which the host refuses (0001: it refuses uid 0). It brings no
  uninstaller.
- **Briefcase.** A second framework, in beta, with its own launcher and support package, whose failures
  cannot be debugged without a Mac.
- **PyInstaller, py2app, Nuitka.** A frozen executable finds imports by heuristic (keyring found its macOS
  backend through an entry point, before the host built it itself), adds a prebuilt bootloader as a trust root, and no longer compares file by
  file with the PyPI wheel. Verification gets harder; surprises appear only on a Mac.
- **A Python GUI (rumps, Toga, PyObjC).** `objc`, `AppKit` and `ctypes` are outside the runtime import
  allowlist, and registering a login item from Python fails the `register()` lint.
- **A web UI** (local server, Electron, Tauri). A local server breaks "opens no listening port"; the others
  bring a browser engine and a network stack.
- **The Mac App Store and the App Sandbox.** The sandbox moves state into a container, needs a bookmark for
  every folder, and allows updates only through the store.
- **A Homebrew cask.** Not for this user. It may come later for technical users.

## 5. Which Macs

**What we chose** (decided by the maintainer on 2026-10-29). Apple silicon only, macOS 15 or later (`LSMinimumSystemVersion`
15.0, `arm64` only). That covers every M-series Mac and the MacBook Neo, whose A18 Pro chip is Apple silicon
but not M-series (Apple launched it on 2026-03-04 with macOS 26; not yet tested on one). CI builds on macOS 15 and runs the built app
on macOS 15, 26 and 27: `ci.yml`'s `macos-app` job on `macos-15`, and its `macos-smoke` jobs on `macos-26`
and `xcode-27` (§18). GitHub's hosted macOS 27 image
has the label `xcode-27`: since that image, GitHub
keys a new macOS image by its major Xcode version, not by its macOS version ("Each image supports one major
Xcode version rather than targeting a specific operating system version", GitHub changelog, 2026-10-15,
which calls it generally available; the runner-images README of 2026-10-29 still marks it preview; its
image of 2026-10-22 reports macOS 27.0.1). Only what needs a person (§19) is tested by hand.

**Why.**
- `cryptography` publishes no Intel macOS wheel since 49.0.0; the pinned 50.0.2 has arm64 wheels only (PyPI,
  read 2026-10-29).
- An Intel build would need `cryptography` 48.0.1, which misses a security fix in 50.0.0, or a build from
  source that upstream no longer supports.
- macOS 26 is the last macOS for Intel Macs. macOS 15, 26 and 27 are the versions Apple still patches.

An Intel Mac refuses the app with macOS's own message. **Not decided yet:** Intel support.

## 6. Inside the bundle

```
Capsule.app/Contents/
  Info.plist
  MacOS/Capsule                           the Swift menu-bar app (arm64)
  Helpers/rg                           ripgrep, built from pinned source (§13), from the first public release
  Resources/
    MANIFEST.json                      versions; sha256 of the runtime tarball, of every wheel installed,
                                       of the release wheel; the commit
    AppIcon.icns                       the app icon, packed from the PNGs in macos/Icons
    MenuBar*Template.png, *@2x.png     the menu bar icon: three template glyphs, at 18 and 36 pixels
    bin/lucille-host                   a three-line sh wrapper for Terminal users (a resource)
    runtime/                           python-build-standalone CPython 3.13, pinned, pruned
      bin/lucille-host-runtime         the interpreter, renamed
      lib/python3.13/                  stdlib, lib-dynload, site-packages
    licenses/                          CPython, ripgrep and every dependency's licence text
```

The first build lays the bundle out like this, except `Helpers/rg` and ripgrep's licence, which come with
ripgrep.

- **The runtime** is python-build-standalone's `aarch64-apple-darwin` `install_only_stripped` CPython 3.13.
  Its URL and sha256 are pinned in one file, `tools/macos/pins.toml`, which also holds the app's name and
  identifiers, the deployment target (15.0), the Xcode version the build runs, the ripgrep commit (empty until
  ripgrep is bundled) and whether ad-hoc builds carry the hardened runtime (§7). The build refuses any other
  bytes, and a pins file with any other table or key. Its interpreter links Python statically, so the bundle
  holds no `libpython3.13.dylib` (seen in CI: the first build removes it, and its `links` check, which fails
  on a library the build removed, passes).
- **One other pinned file.** The host wheel's build backend is pinned by hash in
  `tools/macos/build-constraints.txt`, beside the pins file and not in it: `uv build` reads it as a
  requirements file (`--build-constraints … --require-hashes`), and it pins what builds the host's wheel, not
  anything the app holds. A test checks it against `pyproject.toml`'s `[build-system]`. Every uv command
  the build scripts and `check_app.py` run reads no uv configuration file (`--no-config`) and gets no
  `UV_*` variable: either could turn build isolation off, and `uv build` would then build the wheel with
  whatever build backend is installed, unpinned and never hashed, and still succeed (seen on Linux with
  uv 0.11.32, from `UV_NO_BUILD_ISOLATION=1` and from a user `uv.toml`, before the build removed both).
  So `uv build` is told its interpreter (`--python`): the one running `build_app.py`, in CI the job's
  pinned build of uv's, which `UV_PYTHON_PREFERENCE` would otherwise have chosen. `uv export` reads only
  the lock and needs none.
- **The wheels** are installed unchanged, with hashes required and binaries only: the release wheel, and the
  release lock's pins for macOS. Measured: the locked dependencies install for `aarch64-apple-darwin` on Linux,
  22 pins, 18 MB, with exactly two arm64 Mach-O extension files (`cryptography`'s Rust extension and `cffi`'s
  backend). So everything but the Swift binary can be assembled and inspected on Linux.
- **How the build installs them** (`tools/macos/payload.py`). It keeps each pin of `uv export` whose
  environment marker holds on CPython 3.13 on macOS on Apple silicon (16 of the 22 today; the other six are
  for Linux, Windows or Pythons before 3.12), picks one wheel file of `uv.lock` for each, by the order of
  tags that runtime accepts, downloads it from the lock's URL, and refuses it unless its sha256 is the
  lock's. Then
  `uv pip install --target … --python-platform aarch64-apple-darwin --only-binary :all: --require-hashes
  --no-deps --no-compile --no-index --find-links …` installs exactly those files, from a folder that holds
  nothing else, with every `UV_*` variable removed from uv's environment; then, the same way, the host's
  wheel, by the sha256 the caller passes. The same function runs on Linux and on a Mac, so the Linux tests
  run the code that ships, though not on the bytes a Mac build ships. Measured on Linux on 2026-11-02, with
  uv 0.11.32 and the real pinned runtime: 16 lock wheels and the host's wheel, `cryptography` from its
  `cp311-abi3` macOS wheel, and exactly the two Mach-O files above in `site-packages`.
- **Nothing is generated that a wheel does not contain**, except what the installer itself writes. uv also
  leaves three things that no wheel holds, and the build deletes each, with its row in `RECORD` where it has
  one: its lock file `.lock` at the top of `site-packages`, the console scripts it writes into
  `site-packages/bin/` (they start with the build machine's interpreter path), and a `uv_cache.json` in a
  `*.dist-info` folder it installed from a folder of wheels (measured with uv 0.11.32). The `.pyc` files are
  the one other exception (below). So every file under `site-packages` is byte for byte a file of a wheel's
  `RECORD`, except the installer-written files of each `*.dist-info` folder (`INSTALLER`, `REQUESTED` and
  `direct_url.json` where written, and `RECORD` itself, which the installer rewrites), and the `.pyc` files
  the build writes, one per `.py` a `RECORD` lists. Those are named, and each rewritten `RECORD` is
  compared line by line with the wheel's own. The build checks all of this, and that the installed
  distributions are exactly the expected ones, before it signs anything, and refuses on any difference.
- **No wheel's `*.dist-info` folder is removed**: each holds the `RECORD` that the check above compares with
  its wheel's own. (keyring would find its macOS backend through an entry point listed there, but the host
  never asks keyring to find a backend: it builds that one itself, `src/lucille_host/store.py`.) The one
  `*.dist-info` folder the build removes is the runtime's own pip, which is no locked wheel's: it is
  uninstalled whole, by its own `RECORD` (which lists `bin/pip`, `bin/pip3` and `bin/pip3.13` too), before any
  wheel is installed, and `MANIFEST.json` records it under `runtime.removed`. The removal skips a row whose
  file is absent and checks no hash before it deletes a file, because the pinned archive's pip lacks the
  `.pyc` files its `RECORD` lists, and its scripts' first lines were rewritten; what it leaves behind, the
  check below refuses. `prune.txt` names no `*.dist-info` folder, and the build refuses one that does.
- **Pruning** removes what the host never runs: the programs other than the interpreter, headers and manual
  pages, the shared library, Tcl/Tk and its packages, pkg-config files, and, from the standard library, the
  build configuration, `ensurepip`, `idlelib`, `tkinter`, `_tkinter`, `turtle` and `turtledemo`. The list is
  the reviewed file `tools/macos/prune.txt`, one literal path per line; the build refuses a pattern, an entry
  the pinned runtime does not hold, and anything in `site-packages` but its `README.txt`. What the list misses
  is refused, not deleted: afterwards the runtime must be exactly `bin/lucille-host-runtime` and
  `lib/python3.13/`, with an empty `site-packages`, no symbolic link and no `.pyc` until the build writes its
  own (below). CI runs the host's whole test suite on a copy of the pruned runtime, so a wrong cut fails a
  pull request.
- **No symbolic link** is left inside the bundle, unless the fallback below is needed. A link in the runtime
  to a file inside it is replaced by a copy of that file; any other link stops the build. The pinned
  runtime's nine links are all in paths `prune.txt` removes. The build refuses an app that holds a link, and
  `check_app.py bundle` checks again.
- **The interpreter runs as** `lucille-host-runtime -I -B -X utf8 -m lucille_host`. `-I` ignores every
  `PYTHON*` variable and the user's site folder. `-B` stops `.pyc` writes, which would break the bundle's
  seal. It does not stop reads: the interpreter still loads the `.pyc` files the build wrote (read:
  `SourceLoader.get_code` in the pinned 3.13.18 checks `sys.dont_write_bytecode` only before it writes).
  `-X utf8` makes text UTF-8 whatever the locale. The app (`macos/App/HostCLI.swift`), the wrapper and
  every check in `tools/macos/check_app.py` run it with these flags, except the bytecode program (below),
  which adds `-S` and `-W ignore`.
- **The wrapper**, `Resources/bin/lucille-host`, is three lines of `sh`. It finds its own real path with
  `/bin/realpath`, so a link to it from a folder on `PATH` still runs this bundle's interpreter and never one
  beside the link, and runs the interpreter with the same flags and on the app's profile,
  `--profile mac-app` (§9); a `--profile` given to it comes later and replaces that one. A Linux test pins
  its text. On macOS, `check_app.py wrapper` runs it through a link, on a writable copy of the app, and
  checks that it pauses the app's profile, not `default`, and writes nothing into the copy. Every `.pyc` the
  build wrote is valid, so the interpreter would write none of them again even without `-B`. So the check
  first removes the copy's `.pyc` of `lucille_host/__init__.py`, which every run then compiles from
  source. Its control, the same run without `-B`, writes a new one there, so the check can see a write.
- **A `checked-hash` `.pyc` beside every module.** Once `site-packages` is filled and checked, the bundled
  interpreter runs one program, `BYTECODE_PROGRAM` in `tools/macos/build_app.py`, as
  `lucille-host-runtime -I -B -S -W ignore -X utf8 -c PROGRAM write RUNTIME lib/python3.13`, from `/`, with
  only `PATH` in its environment. It compiles every `.py` under `lib/python3.13` in memory, and writes each
  one as `__pycache__/<name>.cpython-313.pyc` beside it. Then a second, fresh run of the same program, with
  `check`, compiles each again and compares it with the file, byte for byte. Any difference stops the
  build, before anything is signed. So does a check run that does not end as the program ends: Python
  exits 1 on an exception too, with nothing printed, so exit 1 counts as findings only when the lines it
  printed add up to its count. So does a count of no file at all, "0 of 0", on which the program exits 0
  with only that line: an app with no `.py` in its library, or a check that found none, would otherwise
  pass. Linux tests refuse both in the build, and the second in `check_app.py bytecode`, which already
  refused the first (read: `check_bytecode`, which requires `bool(sources)`). `check_app.py bytecode` runs
  the same check on the signed bundle in `macos-app` and in both smoke jobs. It writes nothing, so a
  person can run it on a copy they downloaded (`macos/README.md`, "The disk image from CI"); that is not
  yet tried on a Mac.
  - **What `checked-hash` means.** The header holds the source's hash, and the interpreter checks it
    against the `.py` at each import. If they differ, it ignores the file and compiles the source in
    memory; with `-B` it writes nothing (run on Linux, CPython 3.13.14). The app's flags leave
    `--check-hash-based-pycs` at `default`, which checks every `checked-hash` file (read:
    `SourceLoader.get_code` in the pinned 3.13.18; run on Linux). The option has no environment variable,
    and `check_app.py host` asserts `default` in the bundled interpreter, with the app's flags.
  - **Only the files beside the sources.** `PYTHONPYCACHEPREFIX` would make the importer read `.pyc` files
    from another tree, and a planted one with the right header would run (run on Linux, CPython 3.13.14,
    without `-I`). `-I` ignores it. `check_app.py environment` shows that (without `-I` the interpreter
    names the prefix; with the app's flags, none), and the native probe in `host` and `environment` asserts
    `sys.pycache_prefix is None`.
  - **The header binds the source only.** A file with the right header and another file's code is loaded,
    and that code runs (run on Linux). So the check compares whole files, not headers.
  - **Why bytes, and why one program.** The bytes `marshal` writes for a source depend on the state of the
    process that compiles it. Measured on Linux on 2026-11-07, with CPython 3.13.14, over the pinned runtime's
    pruned standard library and the app's `site-packages` (860 `.py` files): the same program run again, with
    another hash seed, with garbage collection forced or turned off, or with the start-up modules read from
    source, gave the same bytes for every file. The files in reverse order changed 1 file; seven standard
    modules imported first changed 7; leaving out `-S` changed 1; keeping every code object alive changed 2;
    `compileall`'s own imports changed 1 (`functools.py`) when they were loaded from `.pyc` files, and none
    when loaded from source. So the program compiles in one fresh process, in sorted order, drops
    each code object before the next, imports only built-in or frozen modules, and stops if compiling loads a
    module (a source in another encoding loads its codec). `-W ignore` is there because a warning while
    compiling loaded 23 modules (run). Comparing unmarshalled code objects instead would be weaker: their `==`
    ignores `co_filename` and `co_qualname` (run on Linux, with CPython 3.13.14 and 3.11.15). Each `.pyc`
    names its source by its path from the runtime (`lib/python3.13/json/__init__.py`). The importer replaces
    that with the real path when it loads the file, so no `.pyc` holds the build folder. The bundled
    3.13.18 writes the same bytes twice on macOS (seen in CI, `macos-15`, runs 42341849296 and
    42343639399: in each, the build wrote 860 of 860 files and its second run found the same bytes in 860
    of 860; so did the build in another folder, and `check_app.py bytecode` on the signed bundle).
  - **Start-up.** `ci.yml`'s `macos-app` job measures it on every run, into the job summary
    (`check_app.py startup`): the median and the fastest of ten runs each of `--version` and
    `status --json`, from the bundle as shipped, then from a writable copy with every `.pyc` removed. In
    milliseconds, on `macos-15`:

    | bytecode | `--version` median | fastest | `status --json` median | fastest |
    |---|---|---|---|---|
    | none, as shipped (main at 915529e, run 42284964912) | 670 | 601 | 643 | 620 |
    | `checked-hash`, as shipped (#15's merge ref 33fbd4f, run 42341849296) | 243 | 232 | 236 | 205 |
    | none, a copy with every `.pyc` removed (the same run) | 924 | 799 | 924 | 769 |
    | `checked-hash`, as shipped (main at b727d3f, run 42343639399) | 194 | 176 | 180 | 174 |
    | none, a copy with every `.pyc` removed (the same run) | 803 | 673 | 686 | 593 |

    The first row is the app before these files, and the second and fourth the app with them, each read
    from its run's start-up step. The pull request's run built 33fbd4f, a merge of #15's 258bdfc into its
    parent 469dd8a (read: its log), so it has 258bdfc's tree (inferred), which is main's at b727d3f
    (`git rev-parse b727d3f^{tree} 258bdfc^{tree}` gives one tree). All four medians with the files are at
    most half the first's: 243 and 194 against 335 (half of 670), and 236 and 180 against 321.5 (half of
    643). Runs 41407347108 and 42284964912 also timed a copy with `checked-hash` files that `compileall`
    wrote; for everything, the second gave 183 and 204 ms. Those copies also held some timestamp files that
    `compileall` left (inferred), so those rows only suggested the median would fall to under a third.
    Measured, it fell to 36 and 37 per cent of the first row's in run 42341849296, and to 29 and 28 per
    cent in run 42343639399 (computed from the rows). The maintainer ruled on 2026-11-07 that about 0.7 s
    per command was too slow (gald33/lucille-host#13, comment 6699819761), so the app ships these files.

    The two rows with every `.pyc` removed are above the first, though all three run the host with no
    `.pyc`: 924 and 924 in one run, 803 and 686 in the other, against 670 and 643. Their cause is not
    established. The same tree on the same image gave those two rows medians 121 and 238 ms apart, and its
    two as-shipped rows 49 and 56 ms apart (computed from the rows). Among what differs between the first
    row and those two, read from the jobs' logs and from `check_startup` at each commit: another runner each
    time, on the same image (`macos-15-arm64` 20261104.0514.1, macOS 15.8.2, in all three); the first row
    timed the bundle itself, read-only by then, where the others time a writable copy that `ditto` made in a
    temporary folder, after the bundle's own runs; and #14's change to the Swift app lies between 915529e
    and 258bdfc. The host's source and lock did not change (`git diff 915529e 258bdfc -- src pyproject.toml
    uv.lock` is empty), so a larger host is not the cause. Neither the copy nor the runner was tested apart.
    The comparison above is of the as-shipped rows, so it does not rest on these.
- **It is renamed** so that Activity Monitor and any macOS prompt name it, not `python3.13`, and it has its own
  signing identifier (`com.lucille-ai.capsule.runtime`, from the pins; §7).
- **`MANIFEST.json`**, as built, holds: the app's name, identifiers, deployment target and two version
  strings; the commit, the tag or build number, the pinned Xcode version and `swiftc --version`; the host's
  real `__version__`, and its wheel's file name and sha256; the runtime's version, file name, URL and sha256,
  and what the build removed from it (pip, as `pip==<version>`, and each path of `prune.txt`); and every
  installed wheel's name, version, file name, URL and sha256. `ripgrep` is `null` until ripgrep is bundled. It
  holds no time and no signature: it describes the unsigned payload, which a Developer ID job would sign
  unchanged.
- **`Resources/licenses/`** holds one folder per distribution: `CPython/LICENSE.txt`, from the runtime, and
  each installed distribution's licence files from its `*.dist-info` folder. The build refuses a
  distribution that ships none.
- **The icons.** The maintainer chose the icon on 2026-11-09: a capsule of two fitted halves with a visible
  seam, the person's ink half holding a socket and Lucille's orange half reaching into it with a tongue.
  Its SVG masters and the PNGs rendered from them are committed in `macos/Icons/`, and the PNGs are the
  source of truth: the build renders nothing. In pure Python (`tools/macos/icons.py`) it checks the PNGs
  when it checks the pins, before it checks for a Mac, packs seven of them into `Resources/AppIcon.icns`
  (twelve entries with no table of contents, so the file depends on the PNGs alone: eight whole PNGs,
  and the 16 and 32 pixel images each as 24-bit RGB and an 8-bit mask, below), and copies the three
  menu bar glyphs and their `@2x` files beside it. Each entry type but a mask has a slot of its own, by
  the names `iconutil` gives its files: a size in points at 1x or 2x. Each entry's image must be its
  slot's size, and the build refuses an entry that is not (`icons.ICNS_SLOTS`). `Info.plist` names
  the icon with `CFBundleIconFile` alone: the app has no asset catalog, so `CFBundleIconName` would name
  an asset that does not exist. The app loads the glyph with `NSImage(named:)`, and shows the SF Symbol
  it showed before if the file is not there. It still has no Dock icon (`LSUIElement`). The build checks
  the icons again before the tarball, and `check_app.py bundle` holds the signed app to them, has
  `iconutil` read the icon file into exactly the ten files the entries' slots name, each a PNG of its
  name's size, and has AppKit load each glyph from the bundle by its name (§19). Seen in CI, run
  42620168506, in `macos-app` (macOS 15.8.2) and in the smoke jobs (26.7.2 and 27.0.1), when the file had
  an eleventh entry, `icp6`, holding the 64 pixel PNG, and the check only printed what `iconutil` wrote:
  on each, `iconutil` wrote the same eleven files, with the same byte counts, the ten above and
  `icon_48x48.png`, by its name a 48 pixel slot (inferred; no size was printed). Its log names files, not
  entries, so which entry gave which file is inferred. By pixels alone, two entries that held one PNG fit
  each other's names: `icon_32x32@2x.png` fits `icp6` and `ic12` alike. Two things point to `ic12` for
  it, and so to `icp6` for `icon_48x48.png`. Public lists of the types give `ic11` to `ic14` as the `@2x`
  slots and `icp6` as 48 pixels (relikd's icnsutil, `IcnsType.py`, and Wikipedia's table for the format,
  read 2026-11-09; Pillow's reader takes `icp6` as 64 pixels). And the byte counts fit: `icon_16x16.png`,
  which only `icp4` fits, is twice its PNG (870 bytes from 435), as `icon_32x32.png` and `icon_48x48.png`
  are about twice theirs (1.8 and 2.2 times), while each other file is 1.2 to 1.6 times its PNG. So the
  build writes no `icp6`, and `app-64.png` is only the 32 point icon on a Retina screen (`ic12`). Seen
  in CI, run 42636263428 (PR 30, head 8d3949d), in the same three jobs: `iconutil` wrote exactly the ten
  files, each with the IHDR size its name gives, from a file that still held PNG `icp4` and `icp5`. How
  macOS draws the icon, and how the icons look, is not yet seen.
- **The 16 and 32 point icons at 1x are not PNGs.** A public note on the format reports that macOS
  10.15.7 (likely earlier) and later draw PNG and JPEG 2000 data in `icp4` (16 pixels), `icp5` (32) and
  `icp6` completely scrambled when the file is an app's icon, though well in a standalone icon file;
  that the same happens if the small sizes are left out and macOS scales a larger PNG down; and that the
  fix is ARGB in `ic04` and `ic05` (macOS 11 and later; it also reports a bug in packed ARGB) or the old
  24-bit RGB with an 8-bit mask (Wikipedia, "Apple Icon Image format", "Known issues", items 2 and 3,
  read 2026-11-09). It reports too that on a non-Retina monitor macOS uses the non-Retina 16 point icon,
  so the fault shows there even when the 16 point icon at 2x is given. That the 32 point icon works the
  same way, and that a Retina screen uses the `@2x` entries, which the article's type table gives as
  `ic11` and `ic12`, is inferred. So, in place of PNG `icp4` and `icp5` (the run above), the build
  writes `is32` and `s8mk` from `app-16.png`, so the hand-drawn master is now in those two, and `il32`
  and `l8mk` from `app-32.png`. The RGB entry holds the red of every pixel, then the green, then the
  blue, each channel packed on its own with the format's run-length scheme, with no header; the mask
  entry holds each pixel's alpha, one byte each, not packed (the same article's type table, its sections
  on RGB and mask data, and on compression; it reports that unpacked RGB does not show on macOS 11). The
  colour is the PNG's, not multiplied by its alpha. The article does not say which; that macOS reads it
  so is inferred, from source read 2026-11-09, none of it macOS drawing an entry: Pillow's reader puts
  the mask in as the alpha of the RGB it read; relikd's icnsutil and the Rust `icns` crate write the
  colour as it is; and the IconFamily class's code, as kept in UliKit, undoes `NSBitmapImageRep`'s
  premultiplication before it hands 32-bit icon data (for `it32`) to Apple's `SetIconFamilyData`. A mask
  fills no slot. It comes directly after its RGB entry, and must be of its pixels and from its PNG; the
  16 and 32 point slots at 1x must be filled, and by RGB, never a PNG (`icons.ICNS_MASKS`,
  `icons.RGB_SLOTS`, `icons.slot_problems`). The build and the `bundle` check hold each RGB and mask
  entry to exactly its PNG's pixels, with a reader in `icons.py` that refuses packed data that ends
  early, runs past its channel or has bytes left over. The build also writes no packed RGB that other
  readers would read wrongly (seen in their source): none as long as unpacked RGB, which Pillow's reader
  takes for unpacked, and none that starts with four zero bytes, which libicns and the Rust `icns` crate
  skip in any 24-bit RGB entry, as `it32`'s header. What macOS does with either is not known. That the
  report holds on macOS 15, 26 and 27 is not seen, and neither is how these entries look. Seen in CI,
  run 42652174302 (PR 31, head 1ce6531), in `macos-app` (macOS 15.8.2) and in the smoke jobs (26.7.2
  and 27.0.1): the `bundle` step passed, and `iconutil` read the icon file into exactly the ten
  files, each a PNG of its name's size, with the same byte counts in the three jobs. The step prints
  no entry types; that the file held these twelve entries follows from its passing, since at that
  head it fails unless the file is byte for byte the build's, which writes them. Which entry gave
  which file is not printed either. That `icon_16x16.png` (16 pixels, 529 bytes) is the file of
  `is32` and `s8mk` is inferred: no other entry holds 16 pixels, unless `iconutil` scales one. That
  `icon_32x32.png` (32 pixels, 1287 bytes) is that of `il32` and `l8mk` is inferred from the slots
  alone: `ic11` holds 32 pixels too, of the same `app-32.png`, and `icon_16x16@2x.png`, the name of
  its slot, had the same 1287 bytes, so the log cannot tell the two apart. The
  byte counts fit: each of the ten files is 1.2 to 1.6 times its PNG, these two among them (529
  against 435 bytes, 1287 against 1071), where in run 42620168506 `icp4`'s and `icp5`'s were about
  twice theirs, and the files of two entries that hold one PNG have the same count. The check still
  wants the same ten files.
- **M10 and the signature.** `codesign` writes each Mach-O file's signature into the file, so after signing
  the two extension files no longer equal their wheels' bytes (seen in CI, run 41407347108, 2026-11-02:
  `record` found the two signed files differ from their wheels'). So M10 (§22) holds byte for byte before
  signing: the build checks it, and writes the unsigned tarball (§18), before it signs anything. The build
  checks it twice: before it writes the `.pyc` files, and after, with each `.pyc` admitted by its name when
  a `RECORD` lists the `.py` beside it. What a `.pyc` holds is the bytecode check's to judge, not M10's.
  On the signed bundle, `check_app.py record` first holds `MANIFEST.json` to what it cannot have written
  itself: each wheel it names must be one `uv.lock` pins, by name, version, file, URL and sha256, and the host
  wheel's sha256 must be the one the wheel step output. Then it checks every other file byte for byte, and
  compares each Mach-O file with its wheel's after `codesign --remove-signature` on both copies; that
  comparison is reported in the job summary, and does not fail the check. A copy codesign cannot strip is
  named, with what codesign said, and not compared. Seen in CI (run 41407347108): both files read DIFFERENT.
  That run's check did not yet look at whether codesign succeeded, so it does not show the signatures were
  removed. Either way, a DIFFERENT here cannot show the signed files hold their wheels' code; the
  byte-for-byte check before signing is what shows M10. Why they differ has not been looked into.
- **Mach-O files under `Contents/Resources`.** Apple's placement table ("Placing Content in a Bundle") puts
  libraries in `Contents/Frameworks` and a helper tool in `Contents/MacOS` or `Contents/Helpers`, and warns
  that incorrectly placed code "might cause problems during notarization". The interpreter is a helper tool,
  so this layout departs from the table twice. The first signed build tests it. If Apple refuses it, there
  are two ways out (`macos/README.md`, "Not done yet"): a `Python.framework` layout under
  `Contents/Frameworks`, as Briefcase uses; or every extension moves into `Contents/Frameworks` and the
  interpreter into `Contents/Helpers`, beside `rg`, with `install_name_tool` edits and a symbolic link left at
  each old place so that Python still finds each module, which relaxes the rule below for exactly those
  links. The first signed build also tests the fallback, so it is known to work before it is needed. **Not
  decided yet** until that build.
- **Size**: the dependencies are 18 MB (measured). The first build's disk image was 37.9 MB (seen in CI),
  with hash-checked `.pyc` files that `compileall` wrote. At 915529e, with no `.pyc`, it was 25.2 MB (seen
  in CI, run 42284964912: 25,201,353 bytes). With the build's `.pyc` files it is 41.2 MB (seen in CI:
  41,194,088 bytes in run 42341849296, and 41,194,307 in run 42343639399), 16.0 MB more. The `.pyc` files
  add about 16.5 MB to the app (measured on Linux with CPython 3.13.14: 16,515,088 bytes for 860 files).
  The estimate before those runs, about 6.3 MB more in the disk image, was about 2.5 times too low: it was
  zlib level 9 of the files' bodies on Linux (6,285,541 bytes), never a disk image. Why the disk image grew
  by close to the files' full size is not established (their size on macOS was not measured; the Linux
  figure is assumed to carry over). The Swift app changed in that time too (#14), its binary by about
  80 KB (inferred: its signature hashes 264 pages of 4,096 bytes at 915529e, and 284 at 33fbd4f and at
  b727d3f, in each run's signature check).

**What we did not choose, and why.**
- **`unchecked-hash` `.pyc` files.** The interpreter loads them without looking at the source, so a file
  that no longer matched its `.py` would still run.
- **Timestamp `.pyc` files.** They hold the source's time and size, which a copy of the app need not
  keep.
- **`compileall`.** Its own imports come from the tree it compiles, so its bytes depend on whether `.pyc`
  files are there yet (measured on Linux, above). A check with it on the shipped bundle would not match a
  build made with it.
- **A check that compares unmarshalled code objects.** It would not see a changed `co_filename` or
  `co_qualname` (above). It stays the fallback, should the bundled interpreter ever be shown not to write
  the same bytes twice.
- **Compiling at first launch, or into a cache outside the bundle.** That writes at run time (M8, M12),
  and nothing would check those files.
- **A small launcher embedding Python in place of the renamed interpreter.** It would make the Keychain
  identity (§7) usable only for running the host. Today any process running as the user can run the bundled
  interpreter with its own script and read the host's Keychain items without a prompt, exactly as with a
  `pipx` install. Same-user code is out of scope (THREAT_MODEL.md), so this buys defence in depth only, at
  the cost of C code and a link step against the runtime that is not yet tested. **Not decided yet**; it
  would keep the same signing identifier so that existing Keychain items stay readable.

## 7. Signing and notarization

- **One Developer ID Application certificate.** No Installer certificate.
- **Inside out, never `--deep`:** every library and extension, deepest first; then the interpreter with its
  own identifier; then `rg`; then the bundle. On a Developer ID build, each with `--timestamp --options
  runtime`. Verification may be deep: `codesign --verify --strict --deep`.
- **Each Mach-O file gets an explicit identifier** (`--identifier`): the interpreter the pins' `runtime_id`,
  `com.lucille-ai.capsule.runtime`, and every other file `com.lucille-ai.capsule.` followed by its path, such
  as `com.lucille-ai.capsule.site-packages.cryptography.hazmat.bindings._rust.abi3` (`signing_identifier` in
  `tools/macos/build_app.py`). codesign's `--prefix` is not used: as codesign documents it, it adds the prefix
  only to an identifier it derives with no dot in it, and `_rust.abi3` has one (not yet tested on a Mac).
  `check_app.py bundle` reads every identifier back from the signed app.
- **Developer ID builds: hardened runtime on every executable. No entitlements.** No
  `disable-library-validation`, no `get-task-allow`, no sandbox. Every library is signed by the same team,
  so library validation should pass (not yet tested on a Mac; the first candidate settles it). One
  question stays open until the first signed build: whether the interpreter needs
  `allow-unsigned-executable-memory`. No Python file in `cryptography`, `switchboard` or `keyring` imports
  `cffi` (measured), but `cryptography`'s Rust extension initialises a cffi module. If the signed build
  proves the entitlement is needed, it goes on the interpreter only, with the reason. **Not decided yet.**
- **Ad-hoc builds are signed without the hardened runtime.** `tools/macos/pins.toml` says so (`[signing]
  adhoc_hardened_runtime = false`), and the build signs every Mach-O file and the bundle ad hoc (`--sign -`,
  `--timestamp=none`) without `--options runtime`, and with no entitlements. `check_app.py signature`
  requires the runtime flag on each of them exactly when the pin asks for it, so now it refuses that flag,
  and the `library-validation` flag, on every one of them. `check_app.py bundle` refuses a file that only
  the linker signed, or that carries a Team ID. The build keeps its path for `true`. Developer ID builds always take the hardened runtime (above).
  - Why: on a real Mac, an ad-hoc build signed with it could not load `cryptography`. On 2026-11-08 the
    maintainer downloaded the disk image of `ci.yml` run 42509782273 (a manual run on `main` at 8f50a9f)
    with a browser, on their own Mac (macOS 26.2, 25C56, Apple silicon). They opened it with Open Anyway,
    moved the app to `/Applications` and opened it again with Open Anyway. The app ran, and its menu worked
    (abilities, pause, Activity, adding and removing a folder). Pairing with a real code from Lucille
    failed: the app said "Capsule couldn't answer this code. Nothing was connected.", with "the code was not
    answered (error)". In Terminal, the bundled interpreter, run as `lucille-host-runtime -I -B -c "import
    cryptography.hazmat.primitives.asymmetric.x25519"`, failed with an `ImportError`: dyld refused
    `site-packages/cryptography/hazmat/bindings/_rust.abi3.so`, as its code signature was "not valid for use
    in process: mapping process and mapped file (non-platform) have different Team IDs". In switchboard
    2.6.0's `pairing.py`, that `ImportError` leaves `AVAILABLE` false, and accepting a code then raises
    "pairing needs the `cryptography` package" with no state, which the host of 8f50a9f reported as
    `answer_failed`, "the code was not answered (error)" (`link.py`), and dropped the library's sentence. The
    host now says why in its own words, and repeats no text of the library's, which can name the file that
    holds the pair secret: "the code was not answered (error): this computer could not load the encryption
    library pairing needs (`cryptography`)" (spec/CLI.md section 5). The app's message matches that path; that
    its failure took it is inferred from the message, not traced. That is the refusal the next point
    expected, so the pin is now `false`.
  - Why it was first expected to fail: under the hardened runtime, library validation lets a process load
    only code "signed by Apple or signed with the same Team ID as the main executable" (Apple, "Disable
    Library Validation Entitlement"). An ad-hoc signature has no Team ID, and a reported ad-hoc,
    hardened-runtime app aborted at launch with dyld's "mapping process and mapped file (non-platform) have
    different Team IDs" (dotnet/macios#26609, macOS 26.6.2). This bundle loads the `lib-dynload`
    modules it imports and two wheel extensions, so it was expected to fail the same way, and an earlier
    draft of this record kept the hardened runtime out of ad-hoc builds for that reason.
  - Seen in CI, while ad-hoc builds carried the hardened runtime: on GitHub's `macos-15` runner (macOS
    15.7.9) the first build's check loaded `cffi`'s backend, `cryptography`'s Rust extension and keyring's
    macOS backend under it. So the failure above did not occur there.
  - `ci.yml`'s `macos-smoke` jobs run the same disk image, and that native-code check (`check_app.py host`),
    on macOS 26 (`macos-26`; GitHub's runner-images README, read 2026-11-01, gives that image macOS 26.6.2,
    the version of the report above) and on macOS 27 (`xcode-27`). Seen in CI (run 41407347108,
    2026-11-02): on macOS 26.6.2 and on macOS 27.0.1 the check loaded them all under the ad-hoc hardened
    runtime, and the app launched and was driven there, so the abort above did not occur either.
  - **CI did not show this.** GitHub's runners loaded under the ad-hoc hardened runtime what the Mac above
    refused (the runs above; and run 42509782273 uploaded its disk image, which `macos-app` does only when
    every check passed). The likeliest reason is that System Integrity Protection is off on the runners;
    that is an inference. The `macos-app` and `macos-smoke` jobs print `csrutil status`, for its state,
    with the machine's details. That gates nothing. Seen in CI (run 42522633104, pull request 24's own
    run, the first to print it): "System Integrity Protection status: disabled." on all three runners,
    `macos-15` (macOS 15.8.2), `macos-26` (26.7.2) and `xcode-27` (27.0.1). It was not printed in the
    earlier runs that loaded the extension under the hardened runtime, so that it was off then too is
    inferred. That library validation is not enforced while it is off is also inferred: no source read
    here says so, and it is not tested. Whether macOS's own enforcement of code signatures (AMFI) is
    relaxed there too was not read. Nor was System Integrity Protection's state on the maintainer's Mac.
    If the reason is right, a signed candidate's check of library validation on these runners would show
    nothing either (inferred); the run by hand in §19 covers it. Either way, a check that passes on a
    runner does not show that a person's Mac loads the same code.
  - Reported by the maintainer, on the same Mac without the hardened runtime (from the screenshots and the
    Terminal output the maintainer shared in a working session; none of it is in a CI log or committed):
    on 2026-11-09 the maintainer downloaded the disk
    image of `ci.yml` run 42531994220 (a manual run on `main` at 7f2d6dc, from pull request 24; the first
    disk image signed without it that a run uploaded) with a browser, and opened it with Open Anyway. In
    Terminal, the bundled interpreter, run as `lucille-host-runtime -I -B -c "import
    cryptography.hazmat.primitives.asymmetric.x25519; print('crypto ok')"`, printed "crypto ok". That module
    imports `cryptography.hazmat.bindings._rust` (read in the Linux wheel of cryptography 50.0.2, the
    version `uv.lock` pins; the macOS wheel's copy was not read, but on 2026-11-08 the same import stopped
    at that extension), so that the import loaded the extension dyld had refused before is inferred. On Linux that import
    also loads cffi's backend (measured), so that it did on the Mac is inferred. With that build, the app
    also paired with Lucille for the first time. The maintainer pasted a code from Lucille's Computers page,
    both screens showed the same SAS, and They Match was clicked on both. Lucille's Computers page then
    showed the computer Connected, and the app's menu said "Connected, waiting for Lucille". That is
    expected: Lucille offers a computer no work room until it has a job for it, and does not make such jobs
    yet (Lucille policy as of 2026-11-09; not proven by this repository). The app passes no `--store-file`,
    so the pairing kept its connection in the Keychain, through keyring's macOS backend; that is inferred
    from the code, not seen. So without the hardened runtime, the import and a pairing worked on that Mac.
    That the 2026-11-08 pairing failed on the import fits this, but is still inferred, not traced.
  - **Library validation against a Team ID is exercised only on Developer ID-signed candidates.** Whether
    this bundle loads under it is not decided yet, until the first candidate runs. (Not chosen: a CI-only
    `disable-library-validation` entitlement on ad-hoc builds. It rests on that entitlement being honoured
    on an ad-hoc signature, which no source read establishes.)
- **One notarization: the disk image.** The app is signed, the disk image is built from it and signed, and
  only the disk image is notarized and stapled. Apple: "If you distribute your product using nested
  containers, only notarize the outermost container" ("Packaging Mac Software for Distribution"), and the
  notary service "generates a ticket for the top-level file … as well as for each nested file"
  ("Customizing the notarization workflow"). Whether a first launch of the copied app then works with no
  network is not yet tested on a Mac; the first candidate tests it. Only if it fails is the app notarized
  and stapled too, before the disk image is built, which costs a second notary round per build. The
  notarization log is kept with every build, success or not.
- **Identifiers are permanent.** The bundle identifier (`com.lucille-ai.capsule`), the interpreter's identifier and the Team ID
  decide macOS's privacy grants, the Keychain's trust and the login item (§16 cites the sources). Changing any
  of them after release makes macOS ask every user again.
- **One version number, for a build from a tag.** For a release or a candidate built from a `v*` tag,
  `CFBundleShortVersionString` and `CFBundleVersion` both equal `lucille_host.__version__`, which equals the
  tag. Such a build refuses a suffix: under the protocol's version comparison, `0.1.0+mac1` would count as
  older than `0.1.0` for `min_host_version`. A Mac-only fix ships as a new host patch release, on PyPI too.
- **Any other build** (a pull request, or a candidate from `main`, where `__version__` is a development
  version such as `0.1.0.dev0`) maps it to numbers macOS accepts: `CFBundleShortVersionString` from its
  release part (`0.1.0`), and `CFBundleVersion` from the workflow's run number. `MANIFEST.json` records the
  real `__version__`. Such a build is never a release; the host's own version checks read `__version__`, not
  `Info.plist`.
- **How a build is told which.** `tools/macos/build_app.py assemble` and `build` take exactly one of
  `--tag` and `--build-number`, and refuse both or neither. `ci.yml` passes `--tag` for a tag and its run
  number otherwise; it counts its own runs, so those numbers do not continue the first build's workflow's.
  The rule is tested on Linux, and `check_app.py version` checks the built app's `Info.plist` and
  `MANIFEST.json` against it (M11). The first build's `Info.plist` key `LucilleHostVersion` is gone:
  `MANIFEST.json` holds the real version.

## 8. How the app talks to the host

**What we chose.** The app calls the host's own CLI verbs and reads their output. Nothing else.
- **A versioned JSON contract.** A global `--json` flag makes every verb write one JSON object per line on
  standard output, each with `"v": 1` and a `"type"`. Standard error stays human. The prose is
  `spec/CLI.md`; the schemas and golden fixtures ship in the wheel, beside the protocol's. Readers ignore an
  unknown `type`, so the contract can grow.
- **The app never parses human text and never writes the host's files.** Every change goes through a verb.
  The app reads every verb it runs through the JSON contract ([spec/CLI.md](../spec/CLI.md)), and shows
  the lines on standard error only as details: those of a usage error, and of a run that wrote no `error`
  object.
- **Secrets never go on a command line.** No pairing code goes to the host at all: it arrives in the Connect
  request's drop room (§11.4). The Gmail window's app password goes to `credential set --value-stdin` on
  standard input. With the typed gate
  (§11.2), the typed digits go to `pair confirm` on standard input.
- **URLs come from the core.** The releases page and the hub are constants in the core. So is the list of chat
  accounts that are Lucille's, which the app names beside a connect code (§11.4). The Swift source holds one
  `https://` literal, Google's App Passwords page, in the app's one opener, for the Gmail window's button
  (§20); no other.
- **Copy that every shell needs comes from the core:** each operation's plain-language summary and what it
  sends (§13), alias suggestions (§12), the claim text, and the uninstall steps (section 17).
- **The app decides nothing from prose.** Where it must branch on the core's answer (which switch is on,
  whether an operation sends file contents), the contract carries a field for it.

**What the core gains** (all pure Python, no new import):

| Verb or flag | What it does |
|---|---|
| `--json` on every verb | the contract above |
| `ops list` fields `summary`, `sends`, `diagnostic` | plain-language text, kept **outside** each entry's definition hash, so changing copy never turns an operation off and does not change `CATALOG_VERSION` |
| `ops list` fields `enabled` and `sends_file_content` (booleans) | beside `state`, so a switch's position never depends on reading a state string (today's text merges "enabled but unavailable" and "disabled and unavailable" into one `unavailable`), and the acknowledgement of §13 depends on a field, not on the words of `sends` |
| `roots add --suggest-alias` | a valid, unused alias from a folder's name |
| `roots check [<alias>]` | opens the folder and reads one entry: `ok`, `denied_by_macos` (EPERM), `denied` (EACCES) or `missing`. Sends nothing anywhere |
| `policy reset` | moves an invalid policy file aside and writes the fresh policy (§10) |
| `policy previous` | lists, read only, the folders and operations of the last policy a pairing set aside (§11.6) |
| `pair status`, `pair confirm`, `pair reject` | non-interactive pairing (§11) |
| `pair begin`, `pair resume`, `pair cancel` | the Connect request: a connect code, then the wait for Lucille's pairing (§11.4) |
| `run --json-events --exit-on-stdin-eof` | supervision (§9) |
| `status`, `log --limit N`, `forget` | as 0001 lists them, with JSON |
| `uninstall-data --yes`, `diagnostics` | section 17, §15 |

**What we did not choose, and why.** XPC, a unix socket or a local HTTP port between app and host: each is a
listener, or needs `socket` or PyObjC in the runtime. Pipes from a parent to its own child are not a listener.
A status file the host writes for the app: the event stream of `run` already carries the state, and one
channel is easier to test.

## 9. How the host keeps running

**What we chose.** The host runs as a child of the menu-bar app:

```
login ─► Capsule (menu bar; an "Open at Login" item)
            │ starts, with an argv, a built environment, and a pipe on standard input it holds
            ▼
         lucille-host-runtime -I -B -X utf8 -m lucille_host --json run --json-events --exit-on-stdin-eof
            │ standard output: JSON events to the app, kept in memory only
            │ outbound HTTPS to the one hub (unchanged)
            ▼
         catalog executables, with the core's own child environment
```

- **The host runs only while the icon is in the menu bar.** That is a rule a user can read: quit, and it is
  off. The converse does not hold: the icon stays while the computer is not paired, before its gate opens,
  after a crash loop stops, and after `run` exits 20, 23 or 25, and the icon's state says which.
- **Start.** The app starts `run` only when the computer is paired and its local gate is open. Before that,
  nothing runs in the background.
- **Open at login: on by default, with a switch** (decided by the maintainer on 2026-10-29). The app registers itself as a
  login item (`SMAppService.mainApp`) when onboarding finishes, and unregisters whenever the pair ends. The
  finish screen announces macOS's notice. A switch in Settings turns it off. The command line is unchanged:
  nothing starts `lucille-host run` at login. As built: it registers only from the user's click (Done on
  the finish screen with its box checked, or the switch), from the copy at `/Applications/Capsule.app`,
  while the pair is confirmed, and not once `run`'s exit has said the Mac is not connected (before
  `status` is read again), nor during a Disconnect; the launch note's buttons register nothing. It
  unregisters on each end of the pair: `run`'s exit, or a `status` read the supervisor asked for, for
  `not_paired`, `leaked`, `expired`, `ended` or `forgotten`; Stop Connecting, once `pair reject` has
  forgotten the pair or found none, and any step of a pairing that finds none (`none`); a `status` that
  finds no pair once one was seen; and Disconnect, quit or not, once `forget` is done. `no_gate` keeps the
  pair, and the item, until Stop Connecting: Disconnect is not offered for it. One end is left to the
  next launch: a pair Lucille ends, or another command forgets, while a quit drains `run`, since the drain
  does not read what `run` said; the next launch's `status` read finds no pair, and the item goes then, at
  a launch that may itself be a login. It calls `unregister()` only for an item that is `enabled` or
  `requiresApproval`. Its state is read only from `SMAppService`, again each time; the app keeps none of
  it.
- **The lifeline.** `--exit-on-stdin-eof` makes `run` drain, exactly as on its first SIGTERM, when its standard
  input closes. If the app crashes or is force-quit, the kernel closes the pipe and the host finishes its
  operation, replies, and exits. No host runs unseen. That holds only while no other process holds the
  pipe's write end: the app gives it to no other child, and that Foundation's `Pipe` and `Process` keep it
  out of the children the app starts later (some of which never end, such as a verb stuck on a stalled
  drive) is not yet tested on a Mac. The app sets `FD_CLOEXEC` on the ends it keeps itself, under one lock
  held around every child it starts, so the question does not depend on Foundation. The Swift self-test
  checks the effect on CI's Mac for one order: it starts a stand-in `run`, then a long verb as another
  child, drops the app's write end, and sees the stand-in end while the other child lives. The hardware
  tests check that a force-quit leaves no host process.
- **One host per profile.** `run` holds `state/.run.lock` (`os.lockf`). A relaunched app, or a `run` from
  Terminal, finds it held: `run` exits 21 (`already_running`) and changes nothing but its line in the run record
  ([spec/CLI.md](../spec/CLI.md) section 16).
- **The app's own profile.** The app runs every verb with `--profile mac-app`, and so does the Terminal
  wrapper inside it (§6). A `pipx` install on the same Mac keeps the `default` profile: its own folder under
  `~/Library/Application Support/lucille-host`, its own Keychain item, its own `.run.lock` and its own record
  of the last version run (§16). Without this, an older `pipx` host would refuse to start after the app ran
  a newer one (exit 25), or the app would refuse because of the command line's version, and a Keychain item
  the signed interpreter created would likely prompt when the `pipx` Python reads it (not yet tested on a
  Mac). The cost: a Mac with both is two computers to Lucille, each paired on its own. README says to use
  one. Coexistence is tested by hand (§19).
- **Exit codes of `run`**, in `spec/CLI.md` §13.3: 0 stopped on purpose (`drained`, with the `cause`) or the
  pair gone (`forgotten` here, or `ended`, by Lucille or by this computer's side); 20 not paired, or a gate that
  can never open (`no_gate`, or the SAS not confirmed by its deadline while `run` waited, `expired`); 21 already
  running; 23 keyring unusable or insecure; 24 refused environment (`SWITCHBOARD_*`, uid 0); 25 a downgrade
  (§16); 1 a failure the host met (`stopped` `failed`, with a code). A `stopped` event with a reason comes
  before every exit `run` chooses. 22 is reserved.
- **How the app reads an exit.** It reads standard output to its end, for up to about 2 s, then looks at
  how the process ended before it reads any number: 20 to 25 are also macOS signal numbers (`SIGCHLD`,
  `SIGTTIN`, `SIGTTOU`, `SIGIO`, `SIGXCPU`, `SIGXFSZ`), and `SIGXCPU` and `SIGXFSZ` end a process. A
  signal (`terminationReason` `.uncaughtSignal`) is a crash, except the one the app sent at its own last
  step below. An exit's number is checked against the `stopped` reason it read, and the reason decides
  within a number; a number that disagrees with the reason is a crash. When `stopped` is missing after 0
  or 20, the app asks `status --json` where the pair is.
  - 0 `drained` the app asked for (Quit, Prepare to Update): done. 0 `drained` it did not ask for (a
    `SIGTERM` from elsewhere, a `stdin_end` or `stdout_gone` it did not cause), one within a few seconds of
    `ready` above all: a crash. 0 `forgotten` or `ended`: Not connected, and the login item is unregistered.
  - 20: Not connected, by reason (`no_gate`: "Choose Stop Connecting…, then connect again.";
    `leaked`, `expired`: "Connect again"; `several_pairs`, `pair_unusable`: Needs attention, with
    Disconnect). For `not_paired`, `leaked` and `expired` the pair is gone, and the login item is
    unregistered; `no_gate` keeps both until Stop Connecting's `pair reject` forgets the pair.
  - 21: the app asks `status --json`. While `run` is `running`, a `run` is still finishing, likely its own from
    before a relaunch, which drains once its pipe closed: "Finishing a task from before…", and it tries again
    with the back-off. Once `run` is `stopped` or `not_seen`, it starts at once. If it stays `running` past the
    drain's bound (the operation's time limit, at most 300 s, then 30 s for its reply), it says another copy of
    Capsule's host is running, and how to stop it.
  - 23: two reasons, in different words. `insecure_keyring` is permanent: Needs attention, "The Keychain
    cannot keep Capsule's pairing safely". `store_error` can pass (a locked Keychain, a Deny at a prompt):
    "Capsule cannot open its Keychain item", with Try Again. So is `status --json`'s `pair` `unreadable`
    with those codes, before the app first starts `run`. A `failed` `store_error` after `ready` restarts
    `run`, but counts toward the five crashes below, so that a store that fails after every start cannot
    restart it forever.
  - 24: Needs attention (the app builds the environment, so this is a bug). 25: §16.
  - 2 (usage) can only be the app's own mistake against the host it ships: it is not retried; Needs
    attention, with standard error.
  - 1, a signal, or an exit code the app does not know: a crash.
- **Crashes.** The app restarts `run` with backoff (2, 4, 8 … 300 s). After five crashes in ten minutes it
  stops and shows "Capsule keeps stopping", with the last lines of standard error behind a disclosure. An
  unrequested `drained` counts as a crash, so that something that keeps draining `run` (a standard input that
  is not a live pipe, say) cannot loop it.
- **Quit.** The app's own Quit (the menu, the welcome alert) asks first while `run` lives: "Your Mac will
  stop answering Lucille until you open Capsule again." A quit by Apple event (an AppleScript, Activity
  Monitor, a logout) never asks; the app tells a logout, restart or shutdown from a plain quit by the
  event's `kAEQuitReason` (not yet tested on a Mac). Each reaches the app delegate's
  `applicationShouldTerminate`, which returns `.terminateLater`, drains, and then calls
  `reply(toApplicationShouldTerminate:)`. While any child lives, `pair` included, the app turns off sudden
  and automatic termination (`ProcessInfo.disableSuddenTermination()` and `disableAutomaticTermination(_:)`),
  and turns them on again once none does, so that a logout cannot end the app without its drain (not yet
  tested on a Mac). A `pair` child gets SIGINT, which keeps the pair, then SIGTERM and SIGKILL, before the
  app replies. Every timer runs on the main queue, which the run loop serves in every mode, a menu's
  included. Every modal loop (a note, a question, the Open panel, and AppKit's wait to quit) starts in a
  turn of the main run loop of its own, never inside a main-queue callout: the main queue is serial, and a
  modal loop started inside one of its callouts would keep it from being served until the loop ended, so
  no timer, no event of `run` and no reply to the quit could arrive. Started apart, they all go on while a
  note is up and while the app waits to quit. The silence and crash windows count the time the Mac is
  awake. The drain is a ladder; the app reads both pipes until `run` exits, at every step:
  1. It closes the pipe and shows "Finishing the current task…" with **Stop now**. `run` finishes its
     operation and its reply: up to the operation's time limit, at most 300 s, then 30 s.
  2. **Stop now**, or the bound passing, runs `kill`, which kills the operation's process group and sets the
     pause flag (`controls.py`), so the sheet says so: "Stop now (Capsule will be paused when you next open
     it)". The app waits about 40 s more.
  3. Then the app sends `SIGKILL` to `run`, its own child. This is the one step that can leave the known gap
     of an operation running without its time limit (THREAT_MODEL.md, "Known gaps"). It is there because a
     drain can wait without bound: a request being decided can wait on a folder on a stalled network mount
     (spec/CLI.md §13.3), and `kill` stops only a process group.
  After `stopped`, a `run` that has not exited within about 10 s gets `SIGKILL` too, and the app shows what
  the `stopped` reason said.
- **Logout, restart, shutdown.** The same ladder, with step 2 at 20 s. At `kill` the operation's process
  group is killed and the reply `failed killed_locally` is still posted. Only a force-quit of the whole
  session, or step 3, leaves the known gap of an operation running without its time limit (THREAT_MODEL.md,
  "Known gaps").
- **After a kill at Quit or log out**, the host is paused at the next launch, which the user did not choose
  after a log out. The app does not resume it on its own: a pause nobody asked for fails safe. The next
  launch says "Capsule is paused": "Lucille's requests are turned away until you resume. You paused
  Capsule or chose Stop What's Running, or a task was stopped when Capsule quit or you logged out.", with
  **Resume**. It names every cause, because the pause flag holds only a time (`controls.py`), and the app
  keeps no memory of its own.
- **SIGTERM to the app** asks nothing and runs no `kill`: the app closes the lifeline, stops a `pair`
  child as at a quit, and exits within a few seconds. `run` then drains on its own. The app handles it on a
  dispatch queue of its own, never the main queue, which a note or the wait to quit may hold.
- **The child's environment** is built, never copied: `HOME`, `USER`, `LOGNAME`, `TMPDIR` from the session,
  `LANG=en_US.UTF-8`, `PATH=/var/empty`, and the working directory inside the host's own state folder. agent-
  switchboard 2.6.0 runs `git` through `PATH` and treats a failure as "no value" (sb `client.py:117-131`); on a
  Mac without the developer tools, `/usr/bin/git` is a stub that opens an install dialog. An empty `PATH`
  makes that fail quietly. The real guarantee is a test that pairing and the read loop start no process
  (§20, M13); this is a second belt.
- **macOS's background rules.** Apple, "Managing ongoing background processes in your Mac": "The background
  termination rules don't apply to apps which have a visible presence on screen, such as an icon in the
  upper right part of the menu bar", and processes an app starts "need to end when an app quits or need to
  give people the capability to stop them". This model takes the stricter half: the child ends when the app
  quits. If a user hides the icon (macOS 26's menu-bar settings) and turns off the app's background
  activity (System Settings; Apple's page names no macOS version for that control), macOS may end the app;
  opening it again shows Settings (not yet tested on a Mac).
- **App Nap** should not throttle the child, which is not an app (not yet tested on a Mac). **Sleep and
  wake** are 0001's: the app adds nothing.

**What we did not choose, and why.**
- **A launch agent** (`SMAppService.agent`, the shape Apple documents for a process that outlives its app).
  It would keep the host running after the user quits the icon, which needs a second set of stop commands to
  explain. launchd's `ExitTimeOut` can cut a 300 s drain. A registration made from a disk image or a moved copy
  keeps the old path (reported, open with Apple). Whether macOS holds the app responsible for an agent's
  file access is likely but not established. It stays the fallback if the hardware tests (§19) show the child
  model failing.

## 10. Local policy: reloaded when it changes

This changes 0001's "Local policy and upgrades", and is built (spec/CLI.md §13.5).
- **Reload on change.** `run` loads the policy before each decision, which covers comparing the file's inode,
  modification time and size with what it loaded, and checks each folder at use. A folder the user removes,
  or an operation turned off, applies to the next request. No restart, no signal.
- **An invalid file still fails closed**, but `run` no longer exits: it acts on nothing, reports
  `policy` `invalid` in its `state` event, and resumes when the file is valid again. `policy reset` moves an
  invalid file aside, as `policy.invalid.toml`, and writes the fresh policy; the app's Reset Settings… runs
  `policy reset --json`, and takes `not_invalid` as done.

## 11. Pairing

### 11.1 What a code check cannot establish

- The host's code checks are "names Lucille's hub" and "carries no token" (0001, "Pairing"). The managed hub's
  token is published (sb `config.py:109,127`), so **anyone with the public library can make a code that passes
  both.**
- The short authentication string (SAS) proves that two screens share one pairing. It never proves that the
  other end is the user's Lucille account. Against a code an attacker made, the two numbers agree, because the
  attacker is honestly the other end.
- A code's note is plain JSON inside the code and is **not** part of what the SAS covers: the transcript binds
  only the initiator, the responder and the commitment (sb `pairing.py:464-467`), and `encode` writes the note
  as is (`:539-540`). Anyone who intercepts a code can read its note.

So a "paste a code" app, published, would be a ready-made tool for a scam: a page makes a code, tells the user
to paste it, and shows the matching number. The design answers that in four parts: the final form redeems only
a pairing that answers a request the computer made (§11.4), and only one Lucille signed with the key the
release pins (§11.5); the computer's gate is typed (§11.2); and the paste form was never published, and is
gone (§11.3). The maintainer decided §11.2, §11.4 and §11.5 on 2026-11-21, in the forms below. §11.4 and §11.5
are built; §11.2 is not yet.

### 11.2 The computer's gate: four digits of Lucille's number, typed

**Decided by the maintainer on 2026-11-21, in a changed form, not built yet.** Until it is built, 0001's gate
stands, and the app built today pairs on it (§11.3, "What is built today").

This changes 0001's "The host's gate", for every shell, the command line included.
- **The computer shows its number with the last four digits hidden**, as `4071-••••`. The number is eight
  digits, `NNNN-NNNN` (sb `pairing.py:486-498`). `sas_pending` and `pair status` carry the first four digits
  only.
- **The first entry is the four hidden digits, once.** The user types them from Lucille's number.
- **Every entry after a wrong one is all eight digits.** After a wrong entry the computer shows no digits, and
  four digits are refused there without counting as an entry.
- **Three wrong entries in all forget the pair**, and the host says to start again from Capsule.
- `pair confirm` reads each entry on standard input (spaces and `-` ignored) and compares it in constant time.
- **Digits typed before the host has the SAS** (the pair still `waiting`, before a resolve has returned the
  SAS) are refused with "Not ready yet: wait until Lucille shows its number in your chat", and **do not
  count** as a wrong entry.
- **The deadline** is still about 24 h, but 0001 counts it "from when the SAS is first shown on the host",
  which no longer happens in full. It now counts from the first resolve that returns the SAS to the host.
- **0001's other gate lines change too.** "`pair status` shows the SAS again" becomes: `pair status` shows the
  first four digits, until a wrong entry, and none after it. The interactive `n` answer is struck: the prompt
  reads digits, and a user who does not want the pair runs `pair reject`. `pair reject`, three wrong entries,
  and the deadline passing each forget the pair. Until the gate opens, the host posts nothing, touches
  nothing, accepts nothing and runs nothing (spec/PROTOCOL.md §16, unchanged).
- **Lucille's side** shows its whole number in the chat, once it has collected the computer's answer, and
  whether it also asks for a reply there is Lucille's to decide (both Lucille policy, not proven by this
  repository; §11.4). The computer takes no work before its own gate opens (spec/PROTOCOL.md §16).

**The responder cannot choose or grind the number, and the initiator only within a collision.** From
Switchboard's source (agent-switchboard 2.6.0):
- The number is `NNNN-NNNN`: the first 32 bits of an HMAC-SHA256, keyed with the pair secret, over the
  transcript and the initiator's `reveal`, reduced modulo 10^8 (sb `pairing.py:486-498`). The transcript
  binds both public keys and the commitment (`:464-467`).
- The initiator, Lucille, draws its key and `reveal`, 16 random bytes, when it starts the pairing
  (`:1427-1429`). The code carries only a 16-byte commitment to `reveal` (`:459-461`, `:1469-1470`).
- The responder, the computer, makes a fresh key for each code it redeems (`:1594-1595`). Its key is fixed,
  and its answer sent, before it can know `reveal`.
- The initiator reads the answer (`:1902-1920`) and only then publishes `reveal`, in its consumed marker
  (`:2006-2009`). The responder takes `reveal` only if it matches the commitment (`:1732-1737`), and only
  then works out the number (`:1740-1743`).

So the responder cannot grind its key toward a number: the number depends on 128 bits it cannot see. A resend
reuses the stored answer rather than drawing a new key (`:1591-1592`), and two answers abort the initiator's
side (`:1898-1901`), so neither gives a lever. Before the answer, the initiator does not know the responder's
key. After it, every input is fixed but `reveal`, and the commitment is SHA-256 cut to 16 bytes, over a
`reveal` the initiator chooses. **A collision is enough**: two reveals with one commitment, found once in
about 2^64 work and reusable for every pairing. An initiator holding one computes both numbers after the
answer, and publishes the reveal that matches. The responder checks only the commitment, so it takes either. A
k-way collision gives k numbers, at about 2^(128(k-1)/k) work. A full 32-byte commitment would close this; it
is the library's to change (Not decided yet).

**The odds, against an attacker who holds Lucille's key and sits in the middle of the user's chat with the
real Lucille: 1 in 10,000 per Connect, or 2 in 10,000 with a collision.** Without the key, neither the digits
nor the collision come into play: the computer refuses the attacker's code before it has a number (§11.5). The
collision is a lever only for the computer's initiator, and since §11.5 only a holder of Lucille's key can be
one. So it no longer exposes the computer to anyone else.
- An attacker in the middle, holding Lucille's key, holds two pairings: Lucille ↔ attacker, with Lucille's
  number, and attacker ↔ computer, with the computer's. The user types the last four digits of Lucille's
  number, and the computer's gate opens only if its own last four are the same.
- Those four digits are the HMAC's first 32 bits modulo 10^4, so no value comes up more than 429,497 times
  in 2^32: **1 in 10,000 per attempt** (1 in 9,999.994).
- The entries after a wrong one compare the same two numbers, so against an attacker they add nothing:
  they are there for a user's slip.
- The four digits the computer shows give nothing away: an attacker in the middle knows the computer's whole
  number already. The bound does not count on the user comparing them.
- 0001's gate, and this record's earlier typed form, compared all eight digits: about 1 in 10^8. Four
  digits are what typing four costs.
- **The collision** (above) doubles the attacker's chance per Connect, for one 2^64 computation made once.
- **The one lever beyond it.** As the computer's initiator, the attacker learns the computer's number before
  it publishes `reveal`, so it can withhold `reveal` whenever the digits would not match. The computer then
  gets no number, and the pairing never finishes. The attacker cannot try again on the same request: the
  request is single-use, and spent before a code is redeemed (§11.4, step 8). Each new try needs a new
  Connect, which only the user starts, on the computer. So the bound is 1 in 10,000 per Connect the user
  starts, or 2 in 10,000 with a collision. The app says when a Connect never reached a number: "Lucille didn't
  finish connecting. Start again from Capsule." The core counts Connects that end so, and from the second in
  a row the app says more: "Two connections in a row didn't finish. Someone may be able to see your connect
  code, in your chat or on your screen. Check before you try again."

**Why typed on the computer, now that Lucille signs.** With the signature (§11.5), someone who holds the
connect code but not Lucille's key cannot deliver a code the computer takes: the attack below ends at its
first step, in a refusal, and what it can still do is spend the request. The typed digits are then the second
line, against an attacker who also holds Lucille's key, stolen or misused, **and sits in the middle of the
user's chat with the real Lucille**. The odds above are for that attacker. A key holder with a channel of its
own to the user, a look-alike account or a page that says "send your code here", is the only Lucille the user
talks to. It signs its own code, with any `from` it likes, and shows its own number, which is the computer's;
the gate opens for certain. Against that attacker the digits give no protection, and neither does the typed
username (§11.5): it can sign any account, the user's own included, and its look-alike sees the user's
username in the chat. The defences are the key's custody, the chat accounts Capsule names as Lucille's, and
revocation reaching hosts that update. Suppose it can read the chat, or learn the connect code another way.
From the code it works out the drop room and the nonce (§11.4). It posts its own pairing code there, with that
nonce, before Lucille's arrives: computer ↔ attacker. It redeems Lucille's code from the same room: Lucille ↔
attacker. The two numbers now differ. If the computer's gate were a click, the user could open it toward the
attacker, and Lucille's later mismatch could not reach the computer over a pair the attacker holds. With
Lucille's digits typed into the computer, the computer's gate stays shut, except at the odds above. Lucille's
side is then exposed at most (job arguments and forged results), never the user's files.

### 11.3 The first form: paste

For the repository owner's own Mac only (§3.2). The app shows a code field; the user pastes into it
(⌘V, or Edit › Paste). The app never reads the pasteboard itself: Apple's `NSPasteboard.AccessBehavior`
(macOS 15.4 and later) makes the general pasteboard ask on a programmatic read, and reports conflict on
whether macOS 26 ships that alert (not yet tested on a Mac), while a paste the user makes is their own
act. The app checks the `swbp1_` prefix and a plausible length, and passes the code to
`pair --code-stdin --json`. The host does every real check. After accepting, `pair --code-stdin --json`
waits as 0001's interactive `pair` does (a resolve every 5 s and at once on a pairing note, resending an
answer that has not reached the hub), writes one event per state change, and exits once the SAS is pending
(exit 0) or the pairing reached a terminal state. If the app is relaunched meanwhile, it calls
`pair status --json`, which resolves once and resends, every 5 s while the state is `waiting`. Each refusal
maps to one sentence ("This code isn't from Lucille. Nothing was
connected."). The two terminal messages of 0001 stay distinct: "This code may have been used by someone else.
Remove this computer in Lucille and start again" and "The code expired. Click Add computer again."

**Built, on 0001's gate.** The maintainer decided on 2026-11-02 to build the paste form now, with 0001's gate
in place of §11.2's typed number ("What is built today"). After `sas_pending`, the app shows the number and
asks whether Lucille's page shows the same; **They Match** runs `pair confirm --json`, and **They Differ**
runs `pair reject --json`. The app reads `pair status --json` only while its pairing window is open: every
5 s while the pair is `waiting`, and at the deadline.

**Removed with Connect (§11.4).** The app's code field went with the Connect screens, and the host then
stopped taking a pasted code: `pair --code-stdin` and `pair <code>` are gone, and the core refuses every code
that does not answer a Connect request of its own, in every shell (`link.Session.accept`).

### 11.4 The final form: Connect from Lucille's chat

**Decided by the maintainer on 2026-11-21. The host's side is built: `connect.py` (the connect code, `K` and
`N`, the typed username, how one read of the drop room is judged), `connecting.py` (the request, its reads,
its expiry and the checks before the code is answered), and `pair begin`, `pair resume`, `pair cancel` and
`pair status` (spec/CLI.md §7), the app's Connect screens (`macos/README.md`, "Connecting to Lucille"), and
refusing every code without its own request's nonce, in every shell, so the paste flow (§11.3) is gone.
Capsule names no Lucille account beside the code yet: the core lists none (§11.7).** It replaces this record's earlier proposal, a
connect page on Lucille's website reached through a URL scheme: there is no website step. The two ends are
Lucille's chat (for example in Telegram) and Capsule.

The host still redeems only a pairing that answers a Connect request it made. That is OAuth's `state` rule
(RFC 8252 §8.9) applied to a pairing, kept from the earlier proposal, and it lives in the Python core, so the
command line and any future shell get it.

**What the user does.**
1. In Capsule, **Connect to Lucille**. Capsule asks for the user's own chat username first (§11.5). Then it
   shows a connect code, such as `7KQ4M-X2D9P`, and "Send this
   to Lucille in your chat: connect 7KQ4M-X2D9P. It works once, within 20 minutes." It names the chat
   accounts that are Lucille's (§11.7).
2. The user sends it, from the phone or from the Mac. Lucille reaches the computer through the hub by
   itself (Lucille policy, not proven by this repository), and the user pastes nothing into the Mac.
3. Lucille shows its number in the chat (Lucille policy, not proven by this repository), Capsule shows the
   same number with four digits hidden, and the user types those four into Capsule (§11.2).

**The protocol.**
1. `lucille-host pair begin` reads the chat service and the user's username on standard input, and refuses one
   outside its grammar (§11.5). It draws the connect code `C`: ten symbols of Crockford's base32 from
   `secrets`, 50 bits, shown as two groups of five. Any character outside ASCII is refused first (Python's
   `upper()` would turn the dotless `ı` into `I`). Then ASCII case, the space (U+0020) and `-` are ignored,
   and `I`, `L` and `O` read as `1`, `1` and `0`, as Crockford's alphabet has it. Any other character outside
   the alphabet, `U` among them, makes the text not a connect code. There is no check symbol (Not decided
   yet), so a typo shows only as no Capsule waiting.
2. It stretches `C` into a 32-byte key with Python's own `hashlib.scrypt`, its memory cap raised to fit:
   `K = scrypt(C, salt, n = 2^17, r = 8, p = 1, dklen = 32)`.
   - **The password** is the code's 10 canonical symbols as ASCII bytes: upper case, from Crockford's alphabet
     `0123456789ABCDEFGHJKMNPQRSTVWXYZ`, after `I` and `L` become `1` and `O` becomes `0`, with no `-` and no
     space.
   - **The salt** is the ASCII bytes of `lucille-host/connect/v1/<E>`. `E` is the 20-minute epoch: the
     computer's clock at `begin` in Unix seconds (since 1970-01-01T00:00:00Z), floor-divided by 1,200, written
     in ASCII decimal with no sign and no leading zeros. The epoch keeps a
     table built in advance to one epoch: a fixed salt would let anyone who sees room names stretch all 2^50
     codes once and look up every later request in minutes.

   Two things come from `K`:
   - **The drop room** is the library's handshake room for `K` (sb `pairing.py:425-428`), a public function
     that takes any 32-byte secret. Its name, its write key and the key that seals its posts all come from
     `K` (`:403-422`). No pairing code's secret is ever `K`.
   - **The nonce `N`** = HKDF-SHA256 (RFC 5869) with `K` as the input key, no salt (so 32 zero bytes),
     `info` the ASCII bytes of `lucille-host/connect/nonce`, and a length of 16 bytes.
3. It keeps `C`, `E`, the service and the normalized username, an expiry and an unused flag in the state
   folder (0600, written atomically). `pair status` can then show the code again while it is good. One request
   is outstanding at a time, and a new `begin` replaces it.
4. It posts a hello into the drop room, sealed like every post there. The request expires 20 minutes after
   the earlier of the hub's time of that post and the computer's own clock when it posted. The library reads
   the hub's time unchecked (`:351-358`, `:1435-1448`), so the host refuses a hub time more than 300 s
   ahead of its own clock, and checks the expiry against its own clock at every read and before it
   redeems. A hub can shorten the window, then, but not stretch it. A computer clock stepped back during the
   wait lengthens it, a matter of local trust, but by about 300 s at most: past that the hello's `ttl` has run
   out on the hub, and the next read ends the request with the interference warning (step 5). A computer
   clock more than about 20 minutes off makes Lucille miss the epoch, and answer that no Capsule is waiting,
   a matter of availability. If the hub cannot be reached, `begin` says so and keeps no request.
5. **The host then waits for Lucille's pairing, with no code pasted.** `pair begin --json` stays running and
   reads the drop room every 5 s, as `pair --code-stdin --json` waited (§11.3). It stops when a
   delivery arrives, the request expires, or the user cancels. Three rules end it with the interference
   warning, "Capsule couldn't read Lucille's answer, and the code may be known to someone else. Start
   again.", and not with plain "The code expired":
   - **A read that succeeds but holds no hello is interference** (§11.4, "The wire"), and ends the request
     at once. The host's hello outlives the request (`ttl=1500`), so while the request is live a room without
     it has lost posts, which an honest hub that keeps its posts does not do.
   - **A request whose last read before the expiry failed with a hub error** ends with the warning at the
     expiry.
   - **A delivery read while the request is live, with the expiry passing before the host redeems it**,
     ends with the warning too. The host does not redeem after the expiry (step 4), and a delivery it saw
     and could not use is no plain expiry.

   A read's instant, for all three, is when it completed, by the computer's own clock. A read that completes
   after the expiry counts for none of them, so a Mac that sleeps with a read in flight raises no false alarm.

   Together they catch a holder of `C`, working alone, who redeems Lucille's code first and then hides the
   delivery from the host (§11.7). A delivery outlives the request too, so a read that succeeds after it
   either finds it or finds the room emptied of its hello. To hide it otherwise, every read from then on must
   fail at the hub, the last one too; a hub that drops the room's posts after the code holder has read the
   delivery fails the hello check. A network blip that ends before the expiry raises no warning. One still
   going at the expiry, an honest hub restarted onto an empty database, or a clock stepped during the wait by
   more than about 300 s, the computer's back or the hub's forward, shows the warning where the truth was
   plain expiry: a false alarm, whose cost is a wrong message, since the user starts again either way.
   Three limits remain:
   - **A hub that keeps the hello and hides only the delivery** is not caught: the request ends with plain
     "The code expired". The hub cannot open the room's posts, so this takes a hub working with a holder of
     `C`, and no rule on the host can tell a hidden post from one never sent (§11.7).
   - **A cancel shows no warning**, whatever the reads before it ended in: the user asked to stop, and the
     app says nothing more.
   - **The warning can come up to 20 minutes late**: where the reads fail at the hub, the host learns of the
     hidden delivery only at the expiry, and Lucille may have delivered near the request's start. Lucille's
     side is exposed from the code holder's redemption on, so what protects it is the recommendations to
     Lucille in §11.7, not this warning.

   If the app is relaunched, `pair status --json`
   takes up the wait from the stored request. On the command line, `lucille-host pair` with no code runs
   `begin`, prints the code, and waits.
6. **Lucille's side** (Lucille policy, not proven by this repository):
   - The chat command is `connect <code>`. Lucille stretches the code the same way and reads the drop rooms
     of all four epochs a request up to 20 minutes old could have used, allowing for clocks 300 s apart: `E`,
     `E-1`, `E+1` and `E-2` of its own clock. It reads all four, and does not stop at the first with a hello:
     a holder of `C` could otherwise plant a decoy hello in one room while the computer waits in another. A
     code is no use to Lucille past those four, whatever the hub's clock says.
   - It handles one `connect` at a time per drop room, keyed on `K`, so that two commands for one code, typed
     in any of its accepted spellings, cannot both pass the checks below before either delivers.
   - It answers in the chat by the table of answers in the wire rules below (§11.4, "The wire"), which gives
     every case exactly one answer. All of its checks but one come before `pairing.start`; the last, on
     `Started.verifiable`, comes after it, and Lucille then forgets that pairing and delivers nothing.
   - When the table says to deliver, it starts a pairing (`pairing.start`), with the code's note set to
     `lucille-host/2 n=<N>`, `<N>` as 32 lowercase hex digits, and posts the code into the drop room with its
     signature and `from` (§11.5). The note must match this exactly:
     `^lucille-host/2 n=[0-9a-f]{32}$`.
   - It shows its number in the chat once it has collected the computer's answer.
   - The note stays in both sides' pair records, as before (sb `pairing.py:1451-1462`, `:1604-1605`). That is
     harmless, since `N` is single-use and already spent on the host.
7. **The host's checks on a delivery.**
   - **A delivery** is a post in the drop room, other than the host's own hello, that opens under the room's
     key and holds the JSON object of §11.5, in its form, with a signature that verifies (§11.5). Any other
     post that opens is ignored and logged, and neither spends the request nor ends the wait. A post that
     makes the read fail other than by a hub failure is interference (§11.4, "The wire"), and ends the
     request. The same delivery posted twice counts once: the same code, byte for byte, under the same key id,
   for the same account and handle. The same code signed for two accounts is two deliveries.
   - A post opens only under the room's key, so a delivery shows that its writer held `C`, or `K`, as well as
     Lucille's key.
   - If the room holds more than one delivery when the host reads it, the host refuses them all, and the
     request is spent. Since only deliveries that verify count, that takes Lucille's key, misused (§11.5).
   - The signed `"from"` and `"handle"` must name the service and the username the user typed (§11.5).
     Otherwise the Connect ends: the request is spent, nothing is redeemed, and the app names no account
     (§11.5).
   - Otherwise `pair` runs today's hub and token checks on the delivered code, then parses its note against a
     strict grammar. It refuses unless the nonce matches the stored request's (in constant time), and the
     request is unexpired and unused.
8. It marks the request used, and fsyncs, **before** `pairing.accept`. Otherwise it refuses with "This
   connection wasn't started on this Mac. Nothing was connected", with no store write and no spawn. The
   host's answer carries no note (the library writes one only when given one, `:1606-1608`), so whoever
   holds the drop room learns nothing of the computer from it.
9. The app shows the account the code came from, as Lucille signed it, "Connecting as @ada on Telegram", then
   the number with four digits hidden (§11.2).
10. **`pair` refuses while a pair is held.** The user disconnects first.

**The wire, which both sides must build alike.** Each item below is decided, not left to either builder:
- **The room and the client.** Both sides open the drop room with the library's public API, with the room's
  three values from `pairing.handshake_room(K)` and no token of their own, so that the managed hub's published
  one applies (`ClientConfig.effective_token`):

  ```python
  room = pairing.handshake_room(K)
  config = ClientConfig(
      url=LUCILLE_HUB,
      workspace=room.workspace,
      key=room.key,
      write_key=room.write_key,
      peer_log="",
      stash_db="",
  )
  client = Client(config, agent_id=pairing.throwaway_agent("connect"))
  ```

  `LUCILLE_HUB` is the URL in the host's core constant, and Lucille uses the same one.
- **The channel** is `lucille-host/connect`. Every post goes there through `Client.post`, with `ttl=1500`:
  the 20 minutes and the 300 s of skew. Both sides read it through `Client.history`, with `limit=50`.
- **What a read may end in.** Only a hub failure is tried again: an exception of a class in
  `pairing.hub_errors()`, public in agent-switchboard 2.6.0 and there `SwitchboardError`, `OSError` and
  `httpx.HTTPError`. The host tries it again at its next poll; Lucille delivers nothing, and answers in the
  chat that it could not reach the computer, and to send the code again. **Any other exception from a read is
  interference**, whatever its class, and so is a read that returns 50 or more posts. For the host, so is a
  read that succeeds and holds no hello (§11.4, step 5). In 2.6.0,
  `Client.history` raises `DecryptionError`, a `CryptoError`, when a post does not open under the room's key;
  it raises `json.JSONDecodeError`, a `ValueError` and no `CryptoError`, when a post opens but its plaintext
  is not JSON, which anyone who holds `C` can seal; and it never returns more than `limit` posts. The rule
  names what is retried, not what is interference, so that an exception no one listed is interference too. On
  interference the host ends the request, spent, and the app says the code may be known to someone else.
  Anyone who holds `C`, and the hub, can cause it: a denial of service, nothing more.
- **Lucille's answers, in order.** Lucille takes the first row that applies to its four reads and answers
  with it, so that every combination of cases has exactly one answer, and it delivers in the last row only:

  | # | When | Lucille's answer in the chat | Delivers |
  |---|---|---|---|
  | 1 | a room holds a delivery that Lucille signed (below) | "That code has already been used. Start again in Capsule." | no |
  | 2 | any read is interference (an exception not of `pairing.hub_errors()`, or 50 or more posts); or more than one hello among the four rooms, in one room or several; or the hello's room holds any other post | "That code can't be used. Start again in Capsule." | no |
  | 3 | any read failed with a hub error | "Lucille couldn't reach your computer just now. Send the code again in a minute." | no |
  | 4 | no room holds a hello (a hello whose `created_at` does not parse, has no offset, or is more than 300 s ahead of Lucille's clock is no hello) | "No Capsule is waiting with that code. Check it in Capsule." | no |
  | 5 | the one hello is more than 1,200 s old by Lucille's clock | "That code expired. Start again in Capsule." | no |
  | 6 | `pairing.start` returns `Started.verifiable` false | as row 3 | no; it forgets the pairing |
  | 7 | none of the above | its number, once the computer answers | yes |

  The rows' words are Lucille's to change (Lucille policy, not proven by this repository); their order and
  which ones deliver are not.
- **The hello** is the post whose body is the object `{"t": "lucille-host/hello/1"}` and nothing else. Its
  `created_at` is the hub's time of it, an ISO 8601 string ending in `Z` as the hub writes it, read as UTC by
  `datetime.fromisoformat` after a final `Z` is replaced by `+00:00`. One that does not parse, or that parses
  with no offset (a naive time, which cannot be compared with an aware one), makes it no hello. The host tells
  its own hello by that body, and posts one only. A room holds exactly one: a second hello in a room is
  interference.
- **A delivery** is a post whose body is a string: the text of the JSON object of §11.5, at most 4,096 bytes
  in UTF-8. The host parses that string itself, so that it can refuse duplicate keys and check sizes before it
  parses.
- **"That code expired"**: Lucille says so when its own clock is more than 1,200 s past the `created_at` of
  the room's one hello. It treats a `created_at` more than 300 s ahead of its own clock as no hello.
- **"A delivery that Lucille signed"** (row 1): a post whose body is a string that the checks of §11.5 accept
  under Lucille's own key, a valid signature over that room's `N` among them. Any post besides the room's
  one hello, whatever it is, is row 2's "any other post"; row 1 comes first, so a room holding Lucille's
  delivery gets row 1's answer. Lucille checks both before `pairing.start`, and then delivers nothing. Where
  this list and the table differ, the table governs.
- **`pairing.start`'s arguments**, on Lucille's side, with no `name`:

  ```python
  pairing.start(
      ClientConfig(url=LUCILLE_HUB),
      store=lucille_store,
      note=f"lucille-host/2 n={nonce.hex()}",
      ttl=900,
      with_token=False,
  )
  ```

  The code then names Lucille's hub, carries no token, and has the library's hello (`p` is 1). Lucille checks
  `Started.verifiable` before it delivers, and delivers nothing when it is false.
  The host refuses a delivered code whose `p` is 0, as well as one that carries a token or names another hub.
- **Telegram's `from` and `handle`.** `"from"` is `telegram:` followed by the sender's `User.id` in ASCII
  decimal, with no sign and no leading zeros. `"handle"` is `@` followed by the sender's `User.username` on
  that very `connect` message, in the case Telegram gives it, or `""` when it has none. `User.username` is the
  account's primary username; an account's other, collectible usernames are not signed. The host lowers ASCII
  case on both sides (§11.5), so Telegram's case does not matter to the check.

**Lucille policy, for its builder to fix and document** (not proven by this repository):
- how the `connect` command is parsed: the keyword's case, the whitespace around the code, and which Telegram
  updates count. A private chat with the user only: not a group, an edited message, a message with a
  `sender_chat`, or a forwarded one, so that `from` is always the person who typed the command;
- the rate limit on `connect`, and its value;
- the chat's words when a second delivery is refused, and when an account has no username.

The core refuses every code without its own nonce, in every shell (`link.Session.accept`, built). The
conformance suite's and the end-to-end tests' fake Lucille must do what Lucille does: read the connect
code from `pair begin`, and deliver into the drop room a code whose note holds the nonce.

**What the connect code carries, and why ten symbols.**
- **It carries 50 random bits, and nothing else.** The hub is Lucille's, a core constant, and the format is
  the salt's version. It names no computer and no account, neither of which `PRIVACY.md` lists.
- **It must not be guessed within its 20 minutes** by anyone who does not see the chat. Each guess costs a
  stretch (128 MiB, and about a quarter of a second, not yet measured on a Mac) and a read on the hub. A
  million guesses at one request succeed with probability 10^6 / 2^50, about 1 in 10^9. Against requests
  live at once, multiply by their number.
- **The hub sees the drop room's name, not `C`.** To read the delivered code, and with it the handshake
  secret (§11.1), or to post a code of its own, the hub must find `C` from the room's name: up to 2^50
  stretches.
  - **Started cold**, at a quarter of a second each, a million cores cover about 1 in 230,000 of them in 20
    minutes.
  - **Built in advance**, a table over the codes is good for one epoch only (step 2). Each 20-minute epoch
    costs the whole 2^50 stretches again: about 9.5 million core-years, at the 0.27 s per stretch a review
    measured on one x86 core. Aiming one at a user means knowing in advance when they will Connect.
  - Without the stretch or the epoch, or with a shorter code, the hub would read every delivered code, and
    against a hub in the middle only the four digits would stand.
- **What the hub does see:** the drop room's name, when the hello and each post arrive, and their sizes.
  Their contents are sealed. Nothing about the room expires from the hub's view, so a code found offline
  after its window still shows that request's note (`n=`), the chat account it came from (`from`), and
  its timing. That is a privacy cost
  only: the nonce is spent, and the handshake secret by then opens nothing.
- **A guess or a crack that lands still meets the typed digits** (§11.2).
- **A mistyped code** finds no hello, and Lucille says so (Lucille policy, not proven by this repository). It
  does not spend the request, and it reaches another computer's request only at the guessing odds above.
- **The stretch has a cost on Lucille's side too**: up to four per `connect` command, one per epoch tried.
  Lucille limits how often a chat account may send one (Lucille policy, not proven by this repository).

### 11.5 Lucille's signing key, pinned; no URL scheme

**Decided by the maintainer on 2026-11-21. The host's checks on a delivery are built (`delivery.py`), and
`connect.judge` makes them on each post of every read `pair begin`, `pair resume` and `pair status`
make.** The host refuses any peer that cannot prove it
holds Lucille's signing key, before it redeems a code, and so before its gate exists and before any number is
shown.

**The key.** Each host release carries Lucille's public signing key as a core constant: an Ed25519 key, with a
short key id. Ed25519 is in the `cryptography` package the library already uses for room write keys
(sb `writekey.py:60-61`), so this adds no dependency. The constant is `LUCILLE_SIGNING_KEYS` in
`lucille_host._switchboard`, a read-only map from each key id to its 32 raw bytes, with at most two entries
(rotation, below). The key pinned first has id `491e2cd6f9c3555d`. When the host loads, it checks that a
release pins one or two keys, each 32 raw bytes under the id its bytes give, none of them revoked; a release
that breaks one of these does not start. A test recomputes each id from its key's bytes, and checks that each
key is a point of Ed25519's prime-order group.

**The delivery, byte for byte.** A delivery is one sealed post in the drop room (§11.4, step 7), of at most
4 KiB, holding this JSON object, and no other key. The host checks the size before it parses, refuses a
duplicate key (Python's `json.loads` would keep the last one silently), and refuses any value that is not a
string:
- `"t"`: `"lucille-host/delivery/1"`;
- `"code"`: the pairing code, as `pairing.start` returned it;
- `"kid"`: the key id, 16 lowercase hex digits, matching `^[0-9a-f]{16}$` before it is decoded: the first 8
  bytes of the SHA-256 of the 32-byte raw public key;
- `"from"`: the chat account that sent the `connect` command, in a canonical form of ASCII only,
  `<service>:<id>`. Here `<service>` is 1 to 16 of `a-z`, and `<id>` is 1 to 64 of `0-9`, `A-Z`, `a-z`, `_`
  and `-`: the service's stable identifier, for Telegram the numeric user id, never a display name;
- `"handle"`: what the app shows beside it, `""` or `@` followed by a letter and then up to 63 of `A-Z`,
  `a-z`, `0-9` and `_`, the typed username's grammar (below);
- `"sig"`: the Ed25519 signature, 64 bytes in unpadded base64url, matching `^[A-Za-z0-9_-]{86}$` and equal to
  its own re-encoding, since base64url decoding drops characters outside its alphabet and accepts more than
  one last character for the same bytes.

The signature is over these bytes, in this order: the ASCII bytes of `lucille-host/connect-sig/v1`; one zero
byte; the 8 raw bytes of the key id; the 16 raw bytes of `N`; the 32-byte SHA-256 of the UTF-8 bytes of the
`"code"` field as transmitted; then `"from"` and then `"handle"`, each as a 2-byte big-endian length followed
by its ASCII bytes. Every field before `"from"` has a fixed length, and the two that follow are each prefixed
with theirs, so the bytes split one way only. The host verifies with the `cryptography` package's
`Ed25519PublicKey.verify` (RFC 8032, which refuses a non-canonical signature), over a 32-byte key and a
64-byte signature. It reaches it through the library's `signing.verify`, which calls exactly that, so that
the host's own code imports no `cryptography` (the Switchboard-surface lint names it).

**The code is taken only in its one encoding.** The library's decoder strips whitespace, and its base64
reading drops characters outside the alphabet (sb `pairing.py:293-294`, `:550`), so many strings decode to
one code. The host takes a code only if decoding and encoding it again gives the same string, byte for byte,
as every code the library makes does (`:533-546`). It hashes, and redeems, exactly the bytes of the `"code"`
field. "The same code" means byte equality. A re-encoded code would only ever name the same pairing, so this
closes ambiguity, not a forgery.

**Why it cannot be replayed into another pairing.**
- **Another request:** the signature names `N`, which is single-use and belongs to one Connect on one
  computer.
- **Another code:** the signature names the code, and the code fixes the initiator's key, the handshake secret
  and the commitment. The library binds the pair's transcript, and so the pair secret, to exactly those
  (sb `pairing.py:464-467`, `:470-478`). A signature lifted onto any other code fails.
- **The same code again:** the library redeems a code once (`:1508-1526`), and the host spends `N` before it
  redeems (§11.4, step 8).
- **Who signed:** the label keeps a signature made for anything else from passing as one of these, and the key
  id names which pinned key to check.
- **Malleability:** nothing is keyed on the signature's bytes. A delivery is told apart by its code, so a
  second valid signature over the same bytes would gain nothing.
- **Who is at the other end:** the code names the initiator's public key, and only the side that started the
  pairing holds its private half (`:1427-1428`). A pair made from a signed code is therefore with the signer,
  even if someone else passed the code along: they could redeem it only in the computer's place, and then
  the computer's own redemption is refused as already answered (`:1508-1526`).

**What the host checks.** In step 7 of §11.4, before the nonce:
- the post is a delivery in the form above, its `"from"` and `"handle"` in their grammar, and its code in its
  one encoding;
- `"kid"` names a key the release pins, and one it does not list as revoked;
- the signature verifies under that key, over the bytes above, with this request's `N`.

**What a refused post does.**
- A post that opens but fails any of these checks is not a delivery. It is ignored and logged. It does not
  spend the request, and the wait goes on, so anyone who holds `C` can no longer spend a request with junk
  that opens. A post that makes the read fail other than by a hub failure is interference (§11.4, "The wire"),
  which ends the request: a denial of service, which the hub or a holder of `C` can cause.
- Only posts that pass count for the more-than-one rule. Two of them would need Lucille to deliver twice into
  one room, which it does not (below), so two that pass mean the key is misused. The host then refuses both
  and spends the request.
- **A holder of `C` can still spend a request through the real Lucille**, by sending `connect` from its own
  account first: Lucille signs for that account, and the username check below ends the Connect. That is a
  denial of service, which the user is told of; it cannot make the computer pair.
- **What is logged:** for an ignored post, only that one was ignored and why, nothing from the post; for a
  mismatch, the signed `"from"` of the other account, its service and numeric id, and never its `"handle"` or
  the typed username. The numeric id is safe to show: a Telegram username starts with a letter, so an id can
  never read as one, and no one can choose theirs. Whether each other chat service's id is as safe to log is
  decided with that service's `from` (Not decided yet). The app shows the host's log (Activity › Show the
  Host's Log, §2), its standard error under Details, and Copy Diagnostics carries the log (§15), so nothing
  the host writes, to its log, its standard error, `status` or `diagnostics`, carries the other account's
  handle.
- **A key id the release does not know** is ignored like a bad signature. If the request expires with only
  such posts in the room, the app says "Lucille may need a newer Capsule. Get it from where you got this one."
  It names no link: anyone who holds `C` can cause this message, so it must never point to a link from the
  chat.

**The user's own username, typed first.** The maintainer decided on 2026-11-21 that, before connecting, the
user types their own chat username into Capsule, and the host refuses a delivery whose signed `"from"` and
`"handle"` do not name it. This replaces an "Is that you?" question about the sender; showing the sender
stays.
- **What the user gives:** the chat service, from the services the core lists (Telegram today, chosen for
  them), and their username there. The app asks for both before it shows the connect code, so the account
  the code came from is never on screen before the user has said which it should be.
- **Normalizing,** on both sides and in this order: refuse any character outside ASCII; drop the spaces
  (U+0020) around the name; drop a leading `<service>:`, matched without regard to ASCII case, which must then
  name the chosen service; drop one leading `@`; lower ASCII letters only (never a Unicode lowering, which
  maps the Kelvin sign to `k`), as Telegram usernames ignore case. The result must start with a letter, as
  Telegram usernames do, and be 1 to 64 of `a-z`, `0-9` and `_`. So `telegram:@Ada`, `@ada` and `ADA` are one
  name, and `@telegram:ada` is refused. The service is compared too: the same name on another chat service is
  another account, and a name free there could be taken by anyone. Confusable letters do not matter to the
  check: the typed name must equal the signed one exactly, and a service keeps its usernames unique, so a
  look-alike name is simply another name, and no screen shows the other account. The comparison runs in
  constant time; nothing in it is secret, but nothing is lost by it.
- **An account with no public username cannot connect.** Lucille signs `"handle"` as `""` for it, which
  matches no typed name, and Lucille tells such a user in the chat to set a username first (Lucille policy,
  not proven by this repository). The alternatives were a value the user learns from the chat, such as their
  numeric id, which a look-alike could hand them as easily as Lucille, and so would prove nothing.
- **A mismatch ends the Connect; it is not a wrong entry.** The request is spent and nothing is redeemed. A
  mismatch means the code reached Lucille from another account, which is the relay this check is for, or
  the user mistyped their own name. A retry against the same delivery would show the other account's name
  and invite the user to type it. So the user starts again.
- **The warning names no account.** The other account's handle is the attacker's to choose (it could read
  `@Lucille_support`), and the same screen follows a relay and a slip of the user's own. So no screen shows
  it, and none offers a name to type: "This code was sent to Lucille from a different account. Nothing was
  connected. Check that you sent it to the official Lucille account, then start again." The host's log keeps
  only the signed `"from"`, a service and a numeric id, never the handle, since the app shows the log.
- **Privacy:** the typed username is checked on the computer and sent nowhere. The host keeps it, normalized,
  with the request in the state folder, and deletes it when the request ends. After a pairing, the pair record
  keeps the key id and the signed `"from"` and `"handle"`, which the app shows as "Connected as @ada on
  Telegram", the handle as it was signed when the pair was made; a later change of username is not seen there.
  Nothing leaves the computer that did not already.
- **The handle at pairing, the stable id after.** The handle is checked once, when the pair is made. From then
  on, the pair record keeps the signed `"from"`, and Lucille binds the pair to that stable id, so a later
  change of username changes nothing. A user who changes their username between typing it and sending the code
  gets a mismatch, a cost to availability only.

From the release that adds `pair begin`, the core refuses every unsigned code, in every shell. The end-to-end
tests and the conformance suite's fake Lucille sign with a test key, which they name through a flag the app
never passes, as `--hub` is today.

**Rotation.**
- **A new key comes only in a new host release.**
- **During a changeover, a release may carry two keys**, the old and the new, each under its own id; never
  more than two. Lucille signs each delivery with one key and names it.
- **The order:**
  1. A release adds the new key beside the old one.
  2. Once it has been out for a stated time, Lucille signs with the new key.
  3. A later release drops the old one.
- **A host not updated in time** cannot make a new pair once Lucille stops using its key. It says "Lucille
  needs a newer Capsule to connect", and the existing pair is unaffected.
- **A key that leaks** is dropped in the next release at once, and listed there as revoked. A revoked key id
  stays listed in every later release, so a pair made under it never outlives an update. The list is
  `LUCILLE_REVOKED_KEY_IDS` beside the keys, a set of key ids, empty so far; a delivery under one is refused
  before its key is looked up. The time a new key is out before Lucille uses it is not decided yet.

**Existing pairs when the key changes.**
- **A rotation leaves them alone.** The key is checked when a pair is made; after that, the pair secret
  authenticates its traffic, and no key is consulted.
- **A revocation ends them.** A pair made under a revoked key id ends when the host starts on the release that
  revokes it. It ends as Disconnect does, with "Lucille's key changed for safety. Connect again", and a new
  pair starts from the fresh policy (§11.6).

**What Lucille must do** (Lucille policy, not proven by this repository):
- keep the private key in a signing service apart from the chat and the hub, so that neither can sign;
- sign only a delivery that answers a `connect` command, with the account that sent it as `from`, in its
  canonical form, and as `handle` that account's current username as the chat service reports it on that very
  `connect` message, or `""` when it has none: never text the sender typed;
- bind the pair to exactly that account: work for the computer comes only from the account the signed `from`
  names;
- deliver at most once into a drop room, and refuse to deliver into one that already holds a delivery,
  telling the sender in the chat that the code has already been used;
- announce a key change before it signs with the new key, and stop using a revoked key at once.

**No URL scheme.** Struck on 2026-11-21. With Connect in Lucille's chat (§11.4), nothing outside the app hands
it a code. The app registers no URL scheme, and Lucille needs no connect page. The Mac lint keeps refusing a
URL scheme and a handler for a URL (§20), with no exception for a later release.

### 11.6 Every new pair starts from the fresh policy

This changes 0001. The policy file is per profile, not per pair, so a second pairing would inherit the first's
folders and operations. When `pair` accepts a new code, the core moves the current policy, unless it is the
fresh one already, to `policy.previous.toml` (in its own folder) and starts from the fresh one: only
`host.describe`, no folders. `pair` says "the policy is reset" when it moved one. Only then does the app read
that file through `policy previous --json` and offer its folders and operations as **unchecked** boxes; a box
the user checks becomes an ordinary `roots add` or `ops enable`. It does so only for a pairing started in
this app session: its own `pair` child said so (`policy_reset`), They Match confirmed that same attempt,
and the file was set aside at or after the second the app started it. After a relaunch nothing is
offered, since the app keeps nothing of its own; the file stays, and `policy previous` lists it. A
pairing from the fresh policy moves nothing, and the file then still holds the policy of an earlier
pairing, which the app does not offer. This covers
every way a pair ends: Disconnect, removal on Lucille's side, rejection, the deadline, a deleted Keychain item.
`THREAT_MODEL.md`'s "only `host.describe` enabled after pairing" becomes true for every pairing.

### 11.7 What is left

- **Live social engineering** that gets a user to read out a connect code or a number.
- **A look-alike that delivers its own code: closed by the signature.** Someone who runs an account that
  looks like Lucille's, a bot with a near name in Telegram say, and is sent the code, holds the drop room.
  Before §11.5 it could deliver its own code, be honestly the other end, and show a number that matched. Now
  the host refuses its code before any number exists, since it cannot sign as Lucille.
- **A look-alike that passes the code on to the real Lucille: closed by the typed username.** It sends
  `connect` from an account of its own, and so does anyone else who learns the code first: a chat reader,
  someone looking over the user's shoulder, a hub that finds it. Lucille signs, but for that account, and the
  host refuses a delivery whose signed account is not the username the user typed before connecting
  (§11.5). The typed digits would not have helped: Lucille shows the matching number in that account's chat,
  and it passes the four digits on. Also in place:
  - **Lucille binding the pair to exactly the signed account** (Lucille policy, not proven by this
    repository);
  - **Lucille refusing a second delivery into a room**, and telling the later sender that the code has already
    been used (Lucille policy, not proven by this repository);
  - the chat accounts that Capsule names as Lucille's, from a list in the core.

  What is left: a user talked into typing the attacker's username by the attacker, since neither a screen nor
  the host's log shows it (§11.5); and an attacker who holds the user's own chat account, who is then the user
  as far as any check here can tell.
- **What stays open on Lucille's side: a code holder that redeems Lucille's code first.** Whoever holds the
  connect code can read Lucille's signed code in the drop room and redeem it before the computer does. The
  computer's own redemption is then refused, and it says the code may have been used by someone else; or the
  code holder makes every later read of the room fail at the hub, or a hub working with the code holder
  drops the room's posts, and the request ends with the same warning, up to 20 minutes late (§11.4,
  step 5). A hub working with the code holder can instead keep the hello and hide only the delivery, and
  the request then ends with plain "The code expired": the host cannot see it. Either way
  Lucille holds a pair with the code holder. A decoy hello in another epoch's room cannot draw Lucille's code
  away from the computer's room unseen: Lucille reads all four rooms and refuses when more than one holds a
  hello (§11.4, step 6). The signature protects the computer, not Lucille: Lucille's side
  is exposed (the job arguments it sends, the results it trusts) until the user removes that computer in
  Lucille. Lucille should send no work to a pair until the user confirms in the chat, from the account the
  signed `from` names, that Capsule said "Matches". It should tell the user in the chat when its delivered
  code was redeemed by a computer that never reached "Matches", so the user removes that computer (both a
  recommendation to Lucille; Lucille policy, not proven by this repository).
- **Lucille's key, stolen or misused.** Whoever holds it can sign. The typed digits (§11.2) bound it only
  when it sits in the middle of the user's chat with the real Lucille. With a channel of its own to the user,
  a look-alike account or a page, it signs its own code, the gate opens for certain, and the typed username
  does not help either: it signs whatever account the user typed, which its look-alike sees in the chat. The
  defences are then the key's custody, the chat accounts Capsule names as Lucille's, and revocation. A key
  that leaks is revoked in the next release, and the pairs made under it end (§11.5). A host that is not
  updated keeps trusting it, since there is no auto-update.
- **A connect code from someone else's Capsule, sent to the user's own Lucille.** This is the shape §11.8
  names.
  - A scammer runs Capsule, and talks the user into sending its code to their Lucille. Lucille then pairs with
    the scammer's computer, whose gate the scammer opens itself.
  - The user's files are not at risk, but Lucille's side is: the job arguments it sends, and the results it
    trusts.
  - Before it delivers, Lucille's `connect` command should say what connecting does, and ask whether the
    computer is in front of the user. That is a recommendation to Lucille (Lucille policy, not proven by this
    repository).
- **A compromised Lucille** receives the nonce and can make any code. It is the intended peer anyway, and the
  local policy bounds it, as before.
- **A compromised hub** sees the drop room's name and must find the code within its 20 minutes (§11.4),
  against a salt bound to the epoch. It cannot stretch the window (§11.4, step 4). Failing that, it can only
  delay, reorder or withhold posts, which spends the request or leaves it to expire. It cannot forge one:
  posts are sealed and signed under keys from `K`.
- **A code seen over the user's shoulder, or in a screenshot**, is the case of a chat reader (§11.2, "Why
  typed on the computer"), and the race favours the watcher, since the user still has to send the code. The
  typed digits bound it, and the warning after repeated unfinished Connects (§11.2) names it.
- **The chat keeps the connect code** in its history. The code works once, for 20 minutes, and is worthless
  once used. **It keeps Lucille's whole number too**, which is harmless once the pairing is done or forgotten:
  a number proves nothing outside its own pairing.

### 11.8 What we did not choose, and why

- **A connect page on Lucille's website, opened through a URL scheme**, this record's earlier §11.4 and
  §11.5. The maintainer chose the chat instead on 2026-11-21. The page bound the request to Lucille's web
  origin over TLS, which a chat account cannot do; the pinned key (§11.5) gives that binding back.
- **The computer starts the pairing, and the user enters a code on Lucille.** This record first set that
  aside as the classic device-code phishing shape, which reverses who starts a pairing. The maintainer
  chose the chat flow on 2026-11-21, and for the person it has that shape: the code goes from the computer to
  Lucille. Lucille still starts the pairing itself, as the library's initiator, so the library's roles do not
  change. The shape's own risk is §11.7's code from someone else's Capsule.
- **Typing the whole number**, this record's earlier §11.2: about 1 in 10^8 rather than 1 in 10,000. The
  maintainer chose four digits, for the user's sake.
- **A shorter connect code, such as six digits.** That is 20 bits: a hub finds it from the room's name within
  the 20 minutes, even stretched, and outsiders' guesses add up across users.
- **Signing in to Lucille from the app.** It would put a Lucille credential on the computer; the pair is meant
  to be the only one.
- **Leaving codes unsigned.** It left the look-alike account open, with only a masked account against it. The
  maintainer chose the pinned key on 2026-11-21 (§11.5). It adds an Ed25519 signature and its check, from a
  package the library already depends on, and a key to keep.
- **Asking "Is that you?" about the signed sender**, this record's previous draft. Many chat users do not know
  their own id or handle, and a question with the answer on screen is answered yes. The maintainer chose the
  typed username on 2026-11-21 (§11.5).
- **Counting a username mismatch as a wrong entry**, with retries. A retry after the other account is shown
  invites the user to type it; the Connect ends instead (§11.5).
- **Showing the masked account** (first character, `•••`, domain), this record's earlier check. It carried
  almost nothing; the signed `from` replaces it.
- **A QR code.** It does not suit a single computer whose screen shows both ends.

### 11.9 The accept order in the spec

The order in which the host runs its accept checks on a room offer is settled, as
[spec/PROTOCOL.md](../spec/PROTOCOL.md) §6 and 0001 ("The read loop") state it: the host accepts the offer, then
checks that the room's hub is the one its pairing code named and that the offer carries no hub token, and
leaves the room at once if either fails. The hub check compares the two URLs as spec §6 states; this record
does not change it. Nothing in this record moves a check or changes their order: the nonce is checked when a
code is redeemed, before any pair exists, and §6's checks run on room offers after it.

A room the host leaves this way is not replaced (spec §9), so the computer runs nothing until it is paired
again. The app shows that state, and one **Connect Again** button pairs again; as after any new pair that set
a policy aside, the previous folders and operations come back as unchecked boxes (§11.6).

## 12. Folders and macOS privacy

- **Choose a Folder…** first says what macOS may ask ("macOS may ask whether Capsule can access files in
  your Documents folder. Click Allow."), then opens the standard Open panel: folders only, one at a time,
  starting at Documents.
- The app asks the core for an alias (`roots add --suggest-alias`), shows "Lucille will know this folder as
  **documents**. It never learns where the folder is on your Mac", lets the user change it, then runs
  `roots add -- <alias> <path>` and `roots check <alias>`.
- **Broad folders.** If the core refuses because the folder is the home folder or holds it, a second sheet says
  "This gives Lucille your whole home folder, including Documents, Desktop, Downloads and your Library. Most
  people choose one folder instead." Its default button is **Choose a Smaller Folder**; only
  **Allow My Whole Home Folder** passes `--allow-home-or-root`. The app refuses `/` and the Data volume
  (`/System/Volumes/Data`) outright; the command line keeps them behind its flag.
- **Who macOS holds responsible: an inference, not yet tested on a Mac.** No Apple documentation read
  describes how macOS's privacy system picks the process it holds responsible. Qt's write-up ("The curious
  case of the responsible process") reports that "permissions are inherited by child processes": a child
  inherits its parent's responsibility unless it disclaims it. From that, we infer that the app is the
  responsible process for what the host and its children read, so a prompt would carry the app's name and
  usage text and the decision would be recorded for the app. One report points the
  other way for a similar shape: a child with its own Developer ID signature, started from an app bundle,
  drew prompts in its own name, and a Full Disk Access grant to the app did not help (a public bug report
  against another vendor's developer tool, 2026; its cause is unconfirmed, and that child sat outside the
  bundle). Our interpreter has its own
  signing identifier, so the first candidate records which name a prompt carries when the child, not the
  app, touches Documents.
- **What the Open panel grants.** Apple's usage-description keys say: "The user implicitly grants your app
  access to a file in the Documents folder when selecting the file in an Open or Save panel … Your app can
  access that file right away and any time in the future." That is said of a file. That choosing a folder
  grants its contents, and that the grant reaches the child, are inferences no source read establishes. That
  is why `roots check` runs right after the add, so any prompt or refusal happens during setup, not at an
  unpredictable request from Lucille, and why the first candidate runs `roots check` on a Documents subfolder
  again after the app is relaunched (not yet tested on a Mac).
- `denied_by_macos` shows "macOS is blocking Capsule from this folder" with **Open Privacy Settings**.
  Lucille still sees `path_outside_root`; the protocol does not change.
- **Cloud folders.** iCloud Drive and other cloud-provider folders may be denied even after the panel. The app
  warns when a folder is under `~/Library/Mobile Documents` or `~/Library/CloudStorage`.
- **Removing a folder** removes it from the policy, which is what stops access. The app never says it revokes
  macOS's grant; it cannot.
- **A moved, renamed or unplugged folder** shows as `missing` in `roots check`, at launch and in Folders, with
  **Choose Again**. A different folder later made at the same path would be taken as the same root; whether
  `roots add` should record the folder's identity so `roots check` reports that is not decided yet.
- **Usage descriptions** for Documents, Desktop, Downloads, removable and network volumes and file providers
  are in the app's `Info.plist`: "Capsule runs the operations you turned on, only inside folders you added.
  macOS asks once before it can open this location." The first build has all six keys
  (`NSDocumentsFolderUsageDescription`, `NSDesktopFolderUsageDescription`,
  `NSDownloadsFolderUsageDescription`, `NSRemovableVolumesUsageDescription`,
  `NSNetworkVolumesUsageDescription` and `NSFileProviderDomainUsageDescription`, each name as Apple's
  Information Property List documentation gives it, read 2026-11-01), each with the sentences on what
  Capsule is for rather than the one above: "Capsule lets Lucille use only the folders you
  choose on this Mac, and only for the abilities you turn on. Lucille can also see which abilities are on,
  and the names you gave your folders." The second sentence is there because `host.describe` is on by
  default (§13).
  Whether macOS shows these words, and under which name, is not yet tested on a Mac (see "Who macOS holds
  responsible", above).
- **No Full Disk Access, ever.** It is system-wide and covers far more than the user's folders.

## 13. Operations

- **One switch per operation, all off,** from `ops list --json`: the switch's position from `enabled`, the
  words from the core's `summary` and `sends`. For `files.sha256`: "Check a file's fingerprint. Lucille gets a
  code that identifies the file's exact contents, not the contents."
- **`host.describe` is on by default**: it is the catalog's only default-enabled operation
  (`ops/__init__.py`), and `ops disable host.describe` turns it off like any other. The app shows its real
  state, with: "Tells Lucille this Mac's host version and which operations and folder names are on."
- **An operation whose `sends_file_content` is true needs an acknowledgement** before its switch turns on. For
  `files.search`: "Matching lines are sent to Lucille, where Lucille's assistant and its AI provider can read
  them." **[I understand, turn on]**.
- **Diagnostic operations** (`host.sleep`) are hidden behind "Show diagnostic operations".
- **Turned off by an update** (0001, "Upgrades") shows once after the update, with **Review and Turn On**.
- **The app never suggests turning something on because Lucille asked.** A `not_enabled` refusal appears in
  Activity as a fact, with no button. A compromised Lucille must not be able to nudge the user through the app.
- **Search on a stock Mac.** `files.search` needs `rg`, which a Mac without Homebrew lacks. The app ships
  ripgrep, built from a pinned source commit on the release runner, signed with the app, at
  `Contents/Helpers/rg`. The catalog lists `/Applications/Capsule.app/Contents/Helpers/rg` among its macOS
  paths from the first release that has `files.search`, so shipping the binary later changes no definition hash
  and turns nothing off. This is why the app must live at exactly `/Applications/Capsule.app`: it refuses
  to run anywhere else and asks to be moved there. A copy anywhere else, or one renamed there, says why and
  how to fix that, and offers Quit; it starts no host verb, makes no login-item call, and opens nothing
  but, from its **Show Applications Folder** button, the Applications folder (any copy the app judges not
  to be in it, §20).
  That path holds the app's name, so after that release the name cannot change without a catalog change
  (0001, "Upgrades": an enabled entry that changes turns off).

## 14. Stop controls

| Menu item | Verb | Shows |
|---|---|---|
| Pause Lucille | `pause` | A pause badge, and a note: "Paused. Lucille's requests will be turned away until you resume." Works offline. |
| Resume Lucille | `resume` | |
| Stop What's Running | `kill` | Shown only while an operation runs: from its request's `started` to its `finished`. Afterwards: "Stopped, and paused. Resume when you're ready." Nothing resumes but the user's Resume. |
| Quit Capsule | close the pipe (drain); **Stop now** runs `kill`, which also pauses | §9 |
| Disconnect from Lucille… (Settings) | `forget` | "Disconnected. Lucille was told." or "Lucille wasn't reachable. In Lucille, open Computers and remove this Mac." |
| Reset Settings… (Settings) | `policy reset` | Shown when the settings file is invalid (§10). It asks first, with Cancel the default: "Reset Capsule's settings?" Afterwards: "Settings reset", the old file set aside as `policy.invalid.toml`; or, for `not_invalid`, "Nothing needed resetting" |
| Remove Capsule… (Settings) | section 17 | |

Nothing Lucille sends can unpause the host. The app offers no remote control of any kind.

## 15. Status, activity and diagnostics

- **The menu header** shows the latest state: Connected, Paused, Not connected, or Needs attention (clock skew,
  hub unreachable since a time, policy invalid, Keychain unavailable). From `run`'s `state` events
  (spec/CLI.md §13.2):
  - Connected: `confirmed`, not `paused`, `policy` `ok`, `clock` not `skewed`, a room `reading`, and a
    `last_hub_contact` less than 120 s old by the app's clock. With no room and no `last_left_because`:
    "Connected, waiting for Lucille" (a computer has one standing room, which Lucille offers first).
  - Paused: `paused`.
  - Needs attention: `clock` `skewed` (with Open Date & Time Settings); `policy` `invalid` (with Reset
    Settings…), or `checking` for more than 30 s ("A folder check is stuck"); `last_left_because` set ("This Mac
    left its room because …", in words); a room `read_stuck`; `last_hub_contact` 120 s old or more ("Lucille
    can't be reached since …"); no `state` at all for 120 s ("Capsule's host is not responding").
- **Activity** reads `log --limit 200` and the live `request` events, in words: the time in the user's own
  format ("10:42 AM"), then "Lucille asked to check a file's fingerprint: “report.pdf” in documents.
  Finished on this Mac." It never says Lucille received a reply:
  `finished` says the request finished on the computer. Each entry carries the app's own clock when its
  event arrived, since events carry no time. It is kept in memory only, at most 500 requests, the least
  recently seen dropped first and a running one last. What a request asked for is Lucille's text: its path
  is shown in quotes, cut in the middle past 60 characters, or as "a path that can't be shown" when it
  holds a control, format, line or paragraph separator character, a quotation mark that opens or closes
  (a curly quote or apostrophe, a guillemet), or another quotation mark, apostrophe or prime from a fixed
  list (a low-9 quote, a fullwidth one, a double prime): one could end the app's own quotes; its folder
  only by a valid alias. The list is chosen by name (every character whose Unicode 15.1 name holds
  QUOTATION MARK or APOSTROPHE, and the primes), so it is not every look-alike: a modifier letter double
  prime (U+02BA), a ditto mark (U+3003), a Hebrew gershayim (U+05F4) and the corner brackets (U+300C to
  U+300F) are still shown. A request that ended is never written again, so a `received` for a job id the host
  has forgotten (15 minutes after the request's deadline) starts an entry of its own. An entry has no
  button: a refusal for an ability that is off is a fact (§13). Many `host_too_old` events make one
  notice, with the highest `min_host_version` seen, cleared when the app is updated (§16).
- **The app writes no log of its own.** The child's standard error goes to an in-memory buffer shown under
  Details. Any system log line from the app carries state names only: no paths, arguments or output.
- **No automatic crash reports and no analytics.** Any upload would be a destination the claim does not list.
- **Copy Diagnostics** is the user's act. The core's `diagnostics` verb writes versions, macOS version,
  `status` with aliases only, and the last 20 audit lines with each path rewritten to
  `<alias>/<relative path>`. Never output bodies, keys, codes, room ids or absolute paths. The redaction runs in
  the core, so every shell redacts the same way. The screen says the redaction is best effort.
- **About** shows the app and host versions, the signing Team ID, the sha256 of `MANIFEST.json`, the claim
  verbatim from `status` (whose controls sentence names both shells from the release that adds the app,
  §21, so it never tells a user of the app to open Terminal), and a link to `VERIFYING.md`. It says:
  "Notarized by Apple: Apple scanned it for known malware. That is not a review of what it does." It never
  says "verified".

## 16. Updates

**What we chose: no auto-update, and no update check.** The app makes no network connection, so it never looks
for updates.
- **The host refuses with `host_too_old`.** `run` emits it as an event, and the app shows "Lucille needs
  Capsule 0.3.0 or newer", once however many requests say so, drawn with the highest version asked for by
  then; the menu's line, which shows it again, follows the highest.
  There is no **Download** button (the maintainer's decision of 2026-11-07): the notice says in words where
  to get the newer release, "Get the newer Capsule from where you got this one.", and offers **Not Now**
  and **Prepare to Update**. Lucille's page can show the same from the job's refusal (Lucille policy as of
  2026-10-29; not proven by this repository).
- **Updating, not yet tested on a Mac.** The Finder stops you deleting an app that is open (Rogue Amoeba,
  "The Finder Really Should Prevent Moving Running Applications", 2019), and users replacing a running app
  report "The operation can't be completed because the item … is in use" (Mozilla's support forum, for
  Firefox). The app runs from login, so a
  drag over it would usually be refused. And the new copy cannot quit the old one, because it refuses to run
  anywhere but `/Applications/Capsule.app` (§13), which the old copy still occupies. So the app does it:
  the notice says "When you have it, click **Prepare to Update**. Capsule will finish its current task and
  quit. Then open the download, drag Capsule into Applications, and choose **Replace**." **Prepare to
  Update** drains, like Quit, and quits, with no Quit question. The hardware tests record what the Finder
  says when the new app is dragged over a running old one (§19).
- **What an update keeps.** The same Team ID and identifiers. For macOS's privacy grants: Apple TN3127, "A
  privilege, like microphone access, acquired by an existing version of your app is still available to a
  new version", because the new version satisfies the original designated requirement, which checks the
  identifier and the Team ID. For the Keychain: an item is tagged with the designated requirement of the app
  that created it, and a later version must satisfy it (Apple's Quinn, developer forums thread 98484, who
  adds that his understanding may be out of date). keyring's macOS backend uses the `SecItem` calls without
  choosing a keychain (keyring 25.7.0, read), and `SecItem` "defaults to targeting the file-based keychain";
  Apple adds that "The file-based keychain is on the road to deprecation" (TN3137): a future risk to this
  continuity. The same
  profile folder, so the pairing, folders and enabled operations carry over, except entries an update
  turned off.
- **Downgrades are refused.** `run` records the newest release that has started `run` on the profile in its
  state folder. A `run` older than that refuses to start (exit 25), and the app says "This Capsule is older than
  one that ran on this Mac before, so it won't start. Use the newer Capsule.", with no button: there is no
  Download button. `run --allow-downgrade` overrides it, from Terminal only, and
  leaves the record as it is. An older signed release can be a vulnerable one. So a bad release cannot be undone
  by going back in the app: the only fix is the next release, a new PATCH (spec/CLI.md §13.6). The record is
  per profile, so the app's and a `pipx` install's do not interfere (§9). Only a release is recorded: an ad-hoc
  build of the next version (§3.2) on the owner's Mac does not raise it, and one of the same version as the
  release recorded is refused, which `run --allow-downgrade` in Terminal gets past for testing.

**What we did not choose, and why.** An updater (Sparkle). "No auto-update" is a stated bound on a malicious
release (THREAT_MODEL.md; 0001 says "There is no auto-update"). An update channel is the strongest attack
path on every installed copy. **Not decided yet.** If one is ever added, it lives in the Swift app, never in the Python process; it checks and
asks, never installs on its own; its feed is signed, its signature failures never expire, it ships no delta
updates; its feed is on this repository's GitHub Pages; its signing key is held offline by the repository
owner; `PRIVACY.md` says what the check sends before it ships; and the install waits for the drain.

## 17. Removing

- **Disconnect from Lucille…** runs `forget` and shows whether Lucille was told. The app stays, and the
  login item is removed.
- **Remove Capsule…**
  1. Explains: "This disconnects this Mac from Lucille, deletes Capsule's saved connection and settings
     from this Mac, and moves the app to the Trash. Lucille keeps results it already received for up to 24
     hours, and its database backups are not blanked (Lucille policy as of 2026-10-29; not proven by this
     repository; see PRIVACY.md)." Offers **Save a Copy of the Activity Log…**.
  2. Pauses, then drains, with **Stop Now**.
  3. `forget`: leaves the pair's rooms, deletes the pair, tells Lucille best effort.
  4. `uninstall-data --yes` (new core verb), for the app's own profile only: deletes every Keychain item the
     host's stores own for that profile, then that profile's folders. It refuses while `run` holds its lock,
     and while a pair is held ("Disconnect first: run `forget`"), so a pair is never dropped without Lucille
     being told when it can be. A `pipx` install's `default` profile is left alone.
  5. Unregisters the login item, moves the app to the Trash, and says whether Lucille was told.

  Steps 1 to 4 are platform-neutral Python, so a Windows or Linux shell wraps the same verbs.
- **Dragging the app to the Trash** leaves the Keychain item (a dormant credential, same-user scope), the
  host's folder in `~/Library/Application Support/lucille-host`, the login entry, and Lucille's half of the
  pair. Deleting an app does not unregister its login registration (Apple's Quinn, developer forums thread
  738958, testing a launch agent on macOS 13), so the entry may stay listed in System Settings › General ›
  Login Items & Extensions; without the app it has nothing to start (not yet tested on a Mac). **Remove
  Capsule…** unregisters it. Lucille's page says: "If you removed Capsule from your Mac, Remove this
  computer here" (Lucille policy as of 2026-10-29; not proven by this repository). Reinstalling and choosing
  **Remove Capsule…** clears the rest.
- The app never says that Lucille deleted its copy.

## 18. Release pipeline

All on GitHub-hosted runners. Every `uses:` is pinned by commit SHA. No third-party signing or notarization
action: the signing steps use Apple's own tools and `gh`, which the images ship.

| Workflow | Trigger | What it produces |
|---|---|---|
| `ci.yml` | every pull request and push to `main` | Linux tests, the Swift library's tests on Linux, a macOS build signed ad hoc (without the hardened runtime, §7) with every check of §19, UI snapshots. No signing secret. No app is uploaded except on a manual run, and then ad-hoc signed only. |
| `macos-candidate.yml` | manual, on `main` or a `v*` tag, in environment `macos-release` | A signed, notarized candidate, uploaded only to a **draft** release that is never published, then checked by a separate job that holds no secret. Draft releases are visible only to people with write access. |
| `release.yml` | a protected `v*` tag | The wheel on PyPI (environment `pypi`, as 0001), then the Mac jobs below, then one immutable GitHub Release. |

**Built today: the Mac jobs in `ci.yml`.** The first build's own workflow, `macos-app.yml`, is gone, and its
job is now in `ci.yml`, so there is one macOS build pipeline. It runs on every pull request and every push
to `main`, with no path filter; a new push to a pull request cancels that pull request's older run.
- **`macos-app`**, on `macos-15`, selects the pinned Xcode, builds the host's wheel and the app, signs the
  app ad hoc and builds the disk image. The image it hands on is a verified copy of the file `hdiutil
  create` wrote, never that file (`build_app.py`, `make_dmg`; `macos/README.md`, "Building it on a Mac",
  says why). It runs every check of §19 on them, and the host's whole test suite
  on a copy of the bundled runtime. Then, with that copy's interpreter, which holds Switchboard's hub and the
  test harness, it runs the end-to-end check of pairing and supervision (`check_app.py pairing`) against a
  hub of its own on a loopback port and a stand-in for Lucille. Then it builds the unsigned app a second
  time, in another folder, and compares the two (below). Each step that drives the app or runs long (the
  self-test, the copy in another folder, the placement check, the menu, the suite, pairing) has a time limit
  of its own, well inside the job's, so a hang fails that step and the logs and snapshots are still
  uploaded.
- **`macos-smoke`**, on `macos-26` and on `xcode-27`, runs the same disk image, and the Swift self-test that
  `macos-app` compiled, through the checks that need no build (§19). It builds nothing. It does not run the
  pairing check: it has no copy of the runtime with the test harness, and making one would mean installing
  the suite's dependencies there too. The probe of the host's verbs, printed only, runs in both jobs.
  **Both legs gate.** From 2026-11-02 the `xcode-27` leg did not (the maintainer's decision): the job was
  `continue-on-error` on that leg alone, so it ran and showed its result, but its failure did not fail the
  workflow run. It gates since 2026-11-18, after six push runs on main passed it, each with the line that
  says the control's gate was held by the run record: 44165228392 (attempt 2), 44176144359, 44290082086
  (attempt 2), 44332530002, 44355868493 and 44357737718. Every job gates now.
- **Python 3.14** joined the `test` job's matrix on 2026-11-20, pinned to 3.14.6. Since then every minor
  version the job runs is pinned to one patch of uv's own build (VERIFYING.md says which, and who moves
  them). Before that, 3.14 ran in an advisory workflow of its own, `python-next`, so that every job of
  `ci.yml` still gated. That workflow passed on five pushes to main in a row, each on the 3.14 already on
  the runner's image (3.14.4 on Ubuntu, 3.14.10 on macOS), not the pin:
  - 44610103643 (#75);
  - 44620689486 (#77);
  - 44662919738 (#79);
  - 44695686652 (#78);
  - 44714447129 (#80).

  It is gone now.
- Neither job holds a secret, has an `environment`, signs with anything but `-` (ad hoc), or notarizes. The
  only secret `ci.yml` names is the private-string list, in its `guards` job.

**How the smoke jobs get the bytes.** `macos-app` puts the disk image and the compiled self-test in the
Actions cache, under a key for its run and attempt, and gives the key and the sha256 of both files as job
outputs. Each smoke job restores exactly that key and, as its first step after the restore, refuses any file
whose sha256 differs. So the smoke jobs test the bytes `macos-app` built, and compile nothing with another
Xcode. This record reads a cache entry as not an upload: a person cannot download one from GitHub's web
pages or its API, and only a workflow run of this repository can restore it (a reading of GitHub's
documentation of the cache; not tested here). The residual: a pull request's run, a fork's included, can
restore entries that runs on `main` saved, while they are kept, and could upload what it restored as an
artifact of its own run. That run could equally build the same app from the same source, so the cache
exposes nothing a fork could not make itself. **The maintainer accepted this reading, with its residual, on
2026-11-02:** an Actions cache entry is not an upload.

**Uploads.** Every run uploads its logs and UI snapshots (the PNG, text and JSON files `check_app.py` writes
in `build/macos/check/`), kept 7 days; never the `~/Library` snapshots, and never the self-test program.
The ad-hoc disk image is uploaded only by a manual run (`workflow_dispatch`) whose every check passed,
kept 3 days, for the maintainer's own Mac. A fork's pull request runs the fork's copy of the workflow,
which can upload anything (`macos/README.md`, "The disk image from CI").

**The unsigned tarball.** Before it signs anything, the build writes `Capsule-unsigned-macOS-arm64.tar.gz`:
the app's files and folders in sorted order, each with the commit's time, owner and group 0 with no names,
and mode 0755 or 0644, in a gzip file with no name or time in its header. `macos-app` compares its two
builds' tarballs by the sha256 of the gzip file and of the tar inside it, and writes SAME, DIFFERENT or
FAILED to the job summary. It holds the `.pyc` files, so `compare` covers them. That is recorded, not a
gate, until `macos-payload-repro` below exists. Seen in CI with the `.pyc` files (`macos-15`, run
42341849296, 2026-11-07): both builds printed the gzip file's sha256
`00d573cd68807f2e80a570c1053cbb55aad3a5a293ed0ea66b7ee902ff26fae4` and the tar's
`8de6f270265d8392dd342cb505a8a9ecf32d00e3f4b0766504b1153cdb298e8c`, which `compare` writes as SAME, and
each build wrote 860 `.pyc` files and found the same bytes in 860 of 860. In main's run at b727d3f (run
42343639399, 2026-11-07), both builds printed the gzip file's sha256
`17403c6fb8d53f287bc720e065f064cddebbabf45b3c582bbc52d5db0a12c6cb` and the tar's
`5143773c3ef078382d6167346362cc30bf7e5e09ba1942a3a5fe500be14b3718`, which `compare` writes as SAME, and
each build wrote 860 `.pyc` files and found the same bytes in 860 of 860. Those digests differ from the
first run's, which built another commit (inferred: the tarball holds the commit's time, and `MANIFEST.json`
the commit, §6). Seen in CI before the build wrote them (`macos-15`, run 41407347108, 2026-11-02): both
builds printed the gzip file's sha256 `67729981ad8b616c6335b3bbf1bc6ae4b20157797b0cba3b355d4b4c698b456e`
and the tar's `cdb1d07d7edc1c499bdafea0f3e5f0f5f5c94c081f8c5cfc9339a48938acb924`, which `compare` writes
as SAME. (Its verdict goes to the job summary, which the API does not return; in each run the two digests
are in the job's log.) Each is two builds in one job, on one machine; whether another machine gives the
same bytes is what the rebuild job below shows, for every pull request, and `macos-payload-repro` will
show for a release.

**Built today: the rebuild job, `macos-rebuild`.** The reproducibility check §25 step 3 calls for, in its
smallest form: a job of `ci.yml`, not of `release.yml`, which builds no release yet (it has no Mac jobs).
It runs on every pull request and push to `main`, once `macos-app` has handed on its disk image.
- `macos-app` keeps its unsigned tarball, the file the build wrote before signing, in an Actions cache
  entry of its own (its hand-off key with `-unsigned` added), and gives the key, the tarball's sha256
  and the host wheel's sha256 as job outputs.
- `macos-rebuild`, on another `macos-15` runner, from the same commit and with the same run number,
  builds the host's wheel and runs `build_app.py assemble`: the same build, unsigned, with no download
  cache of `macos-app`'s. It restores `macos-app`'s tarball and refuses it unless its sha256 is the one
  output. Then `build_app.py compare` writes SAME or DIFFERENT to the job summary, with both digests and
  up to 50 files that differ, and the host wheel's two sha256s with their verdict.
- **A difference is recorded, not a gate**, and is also shown as a warning on the run's page, until the
  build has been seen to be byte-reproducible across runners; a build that fails, a cache miss, or a
  tarball that is not `macos-app`'s fails the job. "Reproducible" is claimed for nothing while it only
  records (VERIFYING.md).
- What §18 leaves open, and the choice made: the second machine is another runner of the same image,
  `macos-15`, since that image pins the Xcode the build runs; another image would test another
  toolchain, not the build. It is not a rebuild by a third party: it runs this repository's workflow on
  GitHub's runners, as `macos-app` does.

**Built today: `verify_app.py`, the user's check** (§21, VERIFYING.md's step 4 for the Mac app). Run as
`uv run --no-project python tools/macos/verify_app.py PATH` from a checkout, with `PATH` the app or, on a
Mac only, its disk image, which it mounts read-only. Its module docstring is the reference. In short:
- **The source is the checkout.** It refuses to go on unless the checkout's `HEAD` is the commit
  `MANIFEST.json` names and no tracked file has a change. It reads the pins, `prune.txt`, `uv.lock`
  (through `uv export`, as the build does), `__version__` and the icons from there, and makes what the
  build makes with the build's own functions.
- **The downloads.** The wheels `payload.planned_wheels` chooses from the lock for the app's runtime (the
  build's own choice, now one function both call), each from the lock's URL with the lock's sha256; the
  host's wheel from PyPI, by the sha256 and URL PyPI's JSON lists for the version, or from
  `--host-wheel` for a build that is not on PyPI; and the runtime archive by the pin. `--offline` reads
  them only from the cache, and refuses a cached file whose sha256 is not the pin, without deleting it.
- **What it checks.** `MANIFEST.json`, field by field, against what the build writes for that source and
  those downloads, and in the build's form; site-packages against the wheels' `RECORD` files (M10, the
  build's own check, with the `.pyc` files admitted by name); every other file against a reference app
  made in a temporary folder from the pinned runtime, the source and the build's functions, byte for byte
  and with its execute bit, nothing missing and nothing added; the bytecode's layout; on a Mac,
  `codesign --verify --deep --strict`, and a disk image that holds the app and a link to
  `/Applications`. Admitted by name only: the app's own executable (the Swift app, compared only by the
  rebuild job), codesign's `Contents/_CodeSignature/CodeResources`, and the `.pyc` files, whose contents
  `check_app.py bytecode` judges. A link anywhere fails.
- **Mach-O files.** Signing rewrites them in place. Each that differs from its reference (the runtime's,
  or its wheel's) is compared again after `codesign --remove-signature` on a copy of both. Seen on
  2026-11-27, on a Mac with Apple's command line tools and an app made by the build's own functions and
  signed ad hoc as the build signs (not a CI build): the copies were then the same size and differed in
  one field only, the `vmsize` of the `__LINKEDIT` segment, which `--remove-signature` leaves as signing
  grew it. So that field is set aside, at the places the load commands give in both files, and nothing
  else. All four of that app's signed files (the interpreter, `_dbm`, and the two wheel extensions) were
  then SAME, and one byte changed in an extension's code, then signed again, was DIFFERENT. On a Mac a
  file that is DIFFERENT, or that codesign cannot strip, fails the check; elsewhere `codesign` is not
  there and the files are listed as not compared, and when every other check passed the last line says
  how many. Whether a Developer ID signature, or Apple's notarization, leaves
  anything else is not yet seen: the first candidate settles it.
- **What §18 left open, and the choice made**, the smallest safe form each time: the source is a clean
  checkout of the commit, not files fetched by the script; it runs nothing from the app; it has no
  network but PyPI's, the lock's URLs and the pin's; and a stapled app's ticket, which §7 adds only if the
  offline first launch needs it, is not admitted until it is. `macos-app` runs it on every pull request
  on its own disk image, with `--host-wheel` the wheel that job built, which is not on PyPI.
- **What fails, and the exit codes.** Anything in the app that is not a file, a folder or a link (a FIFO,
  a socket, a device) fails before any file is read, since reading one could block. `build.commit`
  must be the 12 or more hex digits the build writes. It exits 0 when every check that ran passed, 1
  when one failed, the source check included (a folder that is not a clean checkout of the commit, or
  not a git checkout at all), and 2 on a usage error or a disk image off a Mac.
- **Its limits, stated where users read them** (the docstring and `macos/README.md`): off a Mac a
  changed Mach-O file still exits 0, with the count of those not compared on the last line when every
  other check passed; the app's
  executable and every `.pyc` file are admitted by name only; `codesign --verify` accepts any
  consistent ad hoc signature. What it cannot establish is in §21, step 5.

**The Mac jobs in `release.yml`.**
1. `macos-payload` (macOS 15, no secrets): downloads the exact wheel PyPI published and checks its sha256;
   assembles the runtime; builds the Swift app and `rg`; runs §19's checks; tars the **unsigned** app; attests
   the tarball; outputs its sha256.
2. `macos-payload-repro` (macOS 15, no secrets): the same build, independently, compared by sha256.
   "Reproducible" is claimed for the unsigned payload only while this is green, and never for the signed disk
   image. `ci.yml`'s `macos-rebuild` (above) is its form for every pull request; this job is that one, with
   a difference made a gate once the build has been seen to be reproducible across runners.
3. `macos-sign` (macOS 15, environment `macos-release`, which needs the repository owner's approval):
   - **runs no package manager, no compiler and no test harness, and no code but Apple's tools, `gh`, and one
     reviewed standard-library Python script;**
   - checks the tarball's sha256; creates a temporary keychain with a password generated in the job; writes the
     API key to `$RUNNER_TEMP` (0600); deletes both in an `always()` step;
   - signs inside out; checks that every Mach-O is signed with the runtime flag and the Team ID and that no
     executable has entitlements;
   - builds and signs the disk image from the signed app, notarizes and staples the disk image, and keeps
     the notarization log (the app is notarized and stapled first only if the offline first-launch test of
     §7 requires it);
   - attests the final, stapled disk image (stapling changes the bytes);
   - passes it on as a workflow artifact kept one day, with its sha256 as a job output. These are the bytes the
     release publishes minutes later.
4. `macos-verify` (macOS 15, macOS 26, and macOS 27 on the `xcode-27` image; no secrets): checks the sha256;
   adds a quarantine attribute as a browser would; `spctl` and `stapler validate`; installs into
   `/Applications`; `--version` equals the tag; the
   wheel inside equals PyPI's; runs the end-to-end test and the conformance suite against the bundled host;
   and, from the second release on, pairs with the previous release's app and reads the Keychain item with the
   new one, with a timeout, so an unexpected Keychain prompt fails the job.
5. `github-release` (Linux, `contents: write`, no package manager): checks each asset's sha256 against the jobs'
   outputs, uploads the wheel, the sdist, the disk image, `MANIFEST.json` and `SHA256SUMS`, and publishes the
   release, immutable.

**When a Mac job fails after PyPI published.** PyPI publishes first, so a version can exist on PyPI with no
disk image. The rule:
- A GitHub release is marked latest only if it carries the disk image. A version whose Mac jobs failed is
  published without it and with `make_latest` false ("Specifies whether this release should be set as the
  latest release", GitHub's REST reference), so `releases/latest/download/Capsule-macOS-arm64.dmg`
  keeps naming the last release that has one.
- The Mac fix ships as the next patch release, on PyPI and as a disk image together. A failed version is never
  rebuilt under the same number.
- Lucille's minimum host version never names a version with no disk image (Lucille policy as of 2026-10-29;
  not proven by this repository), so a Mac user is never told to update to a build that does not exist.
- Lucille's download button also links the releases page, for the case where the direct link fails.

**Three kinds of build, and who gets each.**
- **Ad-hoc builds** come from `ci.yml`, signed with no certificate. Until the project's Apple Developer
  membership exists they are the only app builds, and the repository owner tries them on their own Mac only
  (§3.2). They are never offered to anyone else. macOS refuses to open one without an explicit override, and
  each is a new code identity to macOS.
- **Candidates** are for the repository owner: the first signed builds, the paste form (§3.2), and acceptance
  runs before a release. They never leave the draft. Their automated checks (the bundled interpreter's
  imports under the hardened runtime, and the Keychain) run in a separate job that holds no secret and reads
  the draft, never in the signing job, which runs no code but Apple's tools, `gh` and one reviewed script.
  Whether a job token with read access to contents can download a draft asset is not yet tested ("Only users
  with push access will receive listings for draft releases", GitHub's REST reference). If it cannot, that
  job gets write access to contents, holds no signing secret, and the residual is named: a compromised locked
  dependency could use that token.
- **The first public disk image** ships only in a release whose core has the Connect binding (§11.4), and only
  once the release that adds a rebuild job and `lucille-host verify` exists (0001: "Before anyone other than the
  repository owner pairs a computer"). The asset name is fixed, `Capsule-macOS-arm64.dmg`, so a link to the
  latest release always works.

**The environment `macos-release`** holds the Developer ID certificate and its password, and the App Store
Connect API key, its id and issuer id, as environment secrets, never repository-wide. Deployments are limited to
`main` and `v*` tags. A release then needs two approvals from the repository owner: `pypi` and `macos-release`.

## 19. Testing without a Mac

**On Linux, in seconds** (any contributor, and `ubuntu-latest`):
- every verb's `--json` output against the schemas and fixtures; the lifeline, lock and exit codes; reload on
  change; `--suggest-alias`; `roots check`'s mapping (EACCES by permissions, EPERM by a stub); the nonce, the
  typed gate, refuse-while-held, the fresh policy on a new pair, `uninstall-data`, `diagnostics`;
- the M13 test: an audit hook records process creation across pair, resolve, touch and a request;
- the build script's pure logic: `Info.plist` rendering, version rules, the prune plan, signing order, the
  manifest, and the Linux-side assembly of `site-packages`; and the disk-image step (`make_dmg`) against
  stand-ins for `ditto` and `hdiutil`, with real processes holding files under `flock`;
- the Swift library's tests (Foundation only), driving the **real** Python CLI;
- the guards (§20).

**On GitHub-hosted macOS, every pull request and every push to `main`.**

Built today, by `ci.yml`'s `macos-app` job on `macos-15` (§18; `macos/README.md`, "What CI checks"), each
check from `tools/macos/check_app.py`:
- the Swift build, and a bundle assembled with the real pinned runtime, signed ad hoc without the hardened
  runtime (§7; library validation against a Team ID is exercised only on signed candidates);
- the bundle: no symbolic link; exactly the expected Mach-O files, each signed ad hoc by
  the build, not only by the linker, with its own identifier; the icons, which must be the files the build
  makes from `macos/Icons/`, the 16 and 32 pixel images as 24-bit RGB and a mask that read back to
  their PNGs' pixels, `iconutil`'s read of the icon file into exactly the ten files its entries' slots
  name, each a PNG of its name's size (a rule not yet run on a Mac, nor on a file with those types, §6),
  and AppKit's load of each glyph from the bundle by its name; the signature, again after every other
  check;
- each `.pyc`: where the build writes one, `checked-hash`, and byte for byte the bundled interpreter's
  compile of the `.py` beside it; and the host's modules loaded from them (§6);
- M10 on the signed bundle (§6), and M11: the version rule and `MANIFEST.json`;
- the libraries each Mach-O file loads, and what the app's executable imports;
- the wrapper runs on the app's profile, and it and the app's flags write nothing into a writable copy;
- the bundle made read-only (`chmod -R a-w`) for the runs, then `codesign --verify --strict` again (M8);
- M6: nothing in the environment changes what the runtime loads, each vector with a control that shows it
  would have loaded without `-I`;
- the app's Swift code against the real command line, also from a copy in another folder;
- a read-only copy of the bundle put at `/Applications/Capsule.app` and held to M8 there (`install`): the
  copy the placement check, the launch, the menu and the end-to-end check open, each refusing to run unless
  it is this build;
- the System Settings pages the app's one opener may show (§20; `places`): the check, not the app, opens
  each with `/usr/bin/open`, prints the names of System Settings' windows and takes a screenshot, then quits
  System Settings by its name; it gates on the window's title, which is not yet seen on a Mac;
- only that copy acts (§13; `placement`): first the control, that copy opened starts the host, or a child
  that runs its runtime, and the check sees it within 30 s: by its arguments, a host process on the app's
  profile whose command line `pgrep -f` or `ps` matches, or by its executable, where `ps` read the process
  table and, from the watch's start to its end (up to 5 s after the check found the gate held, at the end
  of the reading that showed it), read the arguments of no child of the app that the pattern did not
  match: a child whose arguments `ps` did not read, which has the runtime's name (its first 15
  characters, where `lsof -c` found it) and maps that copy's bundled runtime, by `lsof` (which proves
  neither that the child is the host, which is inferred from the app's code, nor that the listers' pattern
  matches, nor that the child ran on the app's profile: any
  child of the app that runs that copy's runtime passes this way, whatever its arguments, and the check
  says so), not merely a child of the app; neither way checks which of the host's commands ran; then the
  build's own copy, and
  a copy named `Capsule 2.app` in `/Applications` with `/Applications/Capsule.app` there and then moved
  aside, each say why they can't run and how to fix that, start no host process of the app's profile, nor
  any child, nor, whatever its parent, a process `ps` shows only as `(lucille-host-run)`, its arguments
  unreadable, whatever `lsof` says it maps (the check's own aside), for 10 s, and
  change nothing in its folder. The check says that nothing started only if `ps` read the process table and
  no stretch of more than 2 s went without a reading, counted from the start of one lister's call to the
  end of the next one's, from the watch's first call on; a lister that fails is blind, never "none" (so
  the waits for no host process between steps take a look as clean only where `ps` read the process
  table in it), and a blind watch fails once, leaving unjudged whether the copy started anything, unless a
  reading saw that it
  did or that it stopped. Each stretch of more than 0.35 s is printed on its own, recorded, not a gate (in
  a refusing copy's watch, one of more than 2 s where it fails it). The 2 s are set from run 42681859860,
  the check's first run on all three images, with no lister error: the longest stretch was 0.30 to 0.37 s
  (macos-15), 0.24 to 0.30 s (macos-26) and 0.32 to 0.41 s (xcode-27) in the refusing copies' watches, and
  0.29, 0.36 and 0.95 s in the controls', where calls took up to 0.71 s (xcode-27) while the app launched;
  a bound of 0.35 s failed two refusing copies in whose watches no reading saw a host process or a child
  (that they started nothing is inferred). 2 s is more than twice 0.95 s. It no longer proves that a burst
  of host processes shorter than 2 s between two readings was seen: in that run the app's launch, from the
  first host process seen to when the check saw the end of its first status read, took 0.38 s, 0.50 s and
  0.95 s. What a refusing copy's watch shows against a launch is its own line, not the limit: its lister
  errors, and its longest stretch with no reading by `ps` alone, which it gives, not as a gate. A host
  process that ran for longer than that had a whole `ps` reading inside its run, which would have counted
  it, as a child if not by its command line (inferred; not yet seen in such a watch); a shorter one could
  be missed. The longest stretch over both listers says less, since a `pgrep` reading of none can be wrong.
  The pattern ends at the profile's name and a space or the end of the command line; Apple's `pgrep` is not
  yet seen to read it. When the control fails, it records what tells the causes apart. In run 42700559897
  (xcode-27) that record showed, seen: a child of the app from 1.04 s that `ps` showed only as
  `(lucille-host-run)`, the app's first status read ended by 2.21 s, and neither `ps` nor `pgrep -f`
  matching a host process by its command line in 60 s, with no lister error. Inferred: that these were
  host processes (from the app's code), and that neither lister could read their arguments (from adv_cmds'
  `ps/print.c` and `pkill.c`). A start held for about 30 s does not fit it. Why the arguments could not be
  read is not known, and whether the four failures before it (macos/README.md, `placement`) had that cause
  is inferred. So the control's watch also asks `lsof` by name, on a thread of its own, for each process
  of the runtime's name and its parent, so that a slow `ps` does not hold the lookup back. When the
  control passes, it records the burst of host processes as the listers saw it. The
  renamed copy offers only Quit, and quits when Quit is pressed;
  the build's own copy offers only Show Applications Folder and Quit, in either order (the check prints
  the order it reads, which is not yet seen on a Mac), and Show Applications Folder quits it and shows a
  Finder window, which the check prints and closes, and whose name, Applications, is not yet seen on a
  Mac, so that only this job gates on it;
- the menu driven through System Events, with screenshots kept as a CI artifact, the last checked step
  Reset Settings… on a settings file the check makes unreadable and then puts back; then, best effort and
  failing nothing, a folder added in Documents, which macOS protects: if macOS asks, the check reads the
  question, answers Don't Allow (only where the question names the app or its interpreter and is the one
  window of the process that draws it), presses Open Privacy Settings on the note that follows, prints what
  System Settings shows, and takes the answer back; a question it does not answer it leaves on screen, and
  says so. That part ends inside the ui step's limit, its clean-up included, so that it cannot time the
  step out;
- a snapshot of `~/Library` before the app runs and after, diffed against an allowlist (M12; §22 says what
  it cannot see);
- the start-up time as shipped and with every `.pyc` removed (§6), and the unsigned app built twice and
  compared (§18), both recorded in the job summary, not gates;
- the host's whole test suite against a copy of the bundled runtime, with the test dependencies installed
  into the copy only, in three parts, each a step with a limit of its own: part K runs every third test
  from the Kth, so the parts together are the whole suite and each takes about a third of its time
  (`tests/_shard.py`);
- end to end, with that copy's interpreter, a hub of the check's own on 127.0.0.1 and a stand-in for
  Lucille: the app's profile paired through the command line with the SAS left pending, then, driven
  through System Events, They Match on 0001's gate, `run` as the app's child reading an offered room,
  a `files.sha256` request while that ability is off, which Activity shows turned away with no button but
  its disclosure (M18), then `files.sha256` answered, `run` restarted after SIGKILL, `run` drained when
  the app is killed, Quit with its drain, Stop What's Running from the menu (`kill`, the host still paused
  10 s later, then Resume from the menu), a request that needs a newer release (`host_too_old`): one
  update notice, which neither a second request while it is up nor a third once it is closed brings back,
  the menu's line with the highest version, and Prepare to Update… from the menu, which asks no Quit
  question and drains `run` before the app quits; then Stop now (`kill`, then paused at the next launch)
  and Disconnect (`forget` after the drain);
- a probe of the verbs the app uses, run as the app runs them, printed only.

And by its `macos-smoke` jobs on `macos-26` and `xcode-27`, on the same disk image: the disk image, the
bundle, bytecode and signature checks, the wrapper, the read-only runs, M6, the Swift self-test that
`macos-app` compiled, the probe, the copy in `/Applications`, the System Settings pages (recorded, not a
gate, with `--record-only`: what each page is called there is not yet known), the placement check, the
launch, the menu, and the `~/Library` diff; not the end-to-end check,
which needs the suite's copy of the runtime (§18). There, a machine where System Events cannot
drive the menu is recorded, not failed; `macos-app` fails it. Where it can, every driven step is checked
as in `macos-app`, and one that fails fails the job. They skip the build and these checks, which
`macos-app` ran on the same bytes: M10, M11, the libraries, the copy in another folder, the start-up time
and the test suite. So on those jobs M6's `.pth` half reads the installed `RECORD` files only, which
`macos-app` compared with the wheels'.

Planned:
- the conformance suite against the bundled host (a `--host-command` option names it);
- end to end through the bundle with the typed digits (§11.2), once they are built, and with the app's own
  `pair begin` reaching the SAS (the built check connects through the command line, with `--hub`,
  `--test-key` and `--store-file`, which the app never passes);
- the Keychain for real, through a temporary default keychain;
- `lsof` sampling: no listener anywhere, no connection from the app, only the hub from the host;
- crafted deliveries in the drop room (no nonce, a wrong one, two at once, an option-shaped code, a 1 MiB
  post): the policy digest is unchanged and no verb but `pair` ran;
- UI snapshots: each screen state rendered to PNG in light and dark, kept as CI artifacts for review. The
  first build's screenshots show only the states the `ui` check drives to, in whatever appearance the
  runner has.

**On the signed build** (§18), on macOS 15, 26 and 27 (`xcode-27`): signing checks, library validation
against a Team ID for the first time (on a runner that may show nothing, §7, inferred; the run by hand
below settles it), notarization logs, Gatekeeper's view with quarantine, the
end-to-end test through the signed bundle, Keychain continuity between releases.

**On a Mac, by hand.** Runners may not be able to answer a privacy, Keychain or Login Items prompt (the menu
check tries once, best effort, for Documents, and fails nothing), cannot show what a first-time user sees
after a real browser download, and cannot show what the menu bar does when a person
hides an icon. Everything else, macOS 27 included, runs on runners (the lifeline, Quit's drain and a
force-quit's included, through M14's test), except what macOS lets the bundle load: the runners loaded, under
the ad-hoc hardened runtime, the extension a real Mac refused (§7). So a person runs, on macOS 26 and 27, only
what needs a person or real hardware, or what a runner did not show: the bundled interpreter's import of
`cryptography` and a pairing with a real code from Lucille, on the first build after any change to how it is
signed (the maintainer reported both running once, on 2026-11-09, on their Mac with macOS 26.2, for the disk image of run
42531994220, §7, and not yet on macOS 27); the first-launch dialog after a Safari and a Chrome download;
a first launch with no network;
adding Documents, an iCloud Drive folder and an external disk, and which name each prompt carries; the
Keychain and Login Items prompts, if any; a lid close; dragging the next build over a **running** old app,
recording the Finder's message, then the update flow of §16; the Finder's real Keep Both, a copy opened from
the disk image, and a copy opened from Downloads after a browser download (App Translocation), recording
what each copy says and that it starts nothing; hiding the menu-bar icon; how the app icon and the
menu-bar glyph look, on a Retina and a non-Retina screen, in a light and a dark menu bar, on macOS 26 and
27, the app icon at 16 and 32 points on a non-Retina screen among them, where macOS is reported to use
the 1x 16 point icon, here the RGB and mask entries, and is inferred to use the 1x 32 point one (§6);
the app beside a
`pipx` install; and deleting the app instead of Remove, recording what Login Items & Extensions lists
afterwards. With Open at Login on: a real login, recording that the app opens at it and the notice macOS
shows; then the item turned off in System Settings, recording which state macOS then gives, and the next
launch's note with Open Login Items Settings and Keep It Off. Stop now, Quit, Disconnect and Remove are
run once by hand as well, to see the screens a user sees. A MacBook Neo is a target no test has run on yet. A virtual machine restored to a snapshot between
privacy tests is the reliable way to repeat them.

**With people.** Before anyone but the repository owner is offered the app: three people who have never used
Terminal, given only a link to Lucille's Computers page, watched and not helped. Recorded: time to connected,
every stall, every dialog they hesitated on. Pass: all three connect, add one folder and turn on one operation
in 10 minutes or less.

## 20. Guards and repository hygiene

- **`tools/guards/macos_lint.py`** (built, tested like the others; `VERIFYING.md` says what it reads, and its
  docstring lists every rule). It replaced the Swift scans in the first build's `tests/test_macos_build.py`
  and kept their lists; `check_app.py links` still reads what the built executable imports. It reads every
  Swift file in the repository, the Python files and pins under `tools/macos/`, any plist, entitlements or
  strings file, and every workflow:
  - in Swift, read three ways (the text with its comments, the code with its comments blanked so that
    `connect/**/(` is still a call, and each string literal decoded so that `https:\u{2F}/` is still a
    URL): no `URLSession`, `NW*` or `import Network`, `WebKit` or `WK*`, `NSXPCConnection`,
    `NSXPCListener`, `xpc_*`, `bootstrap_*`, `CFSocket`, `NSStream`, `InputStream`, `OutputStream`,
    `DistributedNotificationCenter` (or `CFNotificationCenterGetDistributedCenter`), `NSAppleScript`,
    `posix_spawn`, `system(`, `/bin/sh`, `/bin/zsh`, `/bin/bash`, `/usr/bin/env` or `osascript`; none of the
    other ways to start a process or use the network that the first build's tests listed, nor `LSOpen*`,
    `LSSetDefault*`, `LSRegister*`, `AESend*`, `NSAppleEventDescriptor`, `forceTerminate`,
    `runningApplications(withBundleIdentifier`, `NSRunningApplication(processIdentifier`,
    `NSSharingService`, `ShareLink`, `requestAuthorization`, `FileManager(authorization:` or any
    `NSUser*Task`; no way to open a URL that SwiftUI or a link gives (`openURL`, `OpenURLAction`, `Link(`,
    a `.link` attribute, `markdown:`, or a Markdown link inside a string literal); no button pressed by
    code (`performClick`), and no function reached by its symbol or put in another's place
    (`_silgen_name`, `_cdecl`, `_dynamicReplacement`); no bundle's code loaded (`.load()`,
    `loadAndReturnError`, `principalClass`, as `dlopen` and `dlsym`); no `NSWorkspace`, and no
    `URL(string:` or `URL.init(string:`, outside the one opener below; no other URL made from data or text
    (`URL(dataRepresentation:`, `URL(absoluteURLWithDataRepresentation:`, `CFURLCreateWithString`,
    `CFURLCreateWithBytes`, `CFURLCreateAbsoluteURLWithBytes`, `NSURL(scheme:`), and no `.init(string:`
    with its type left out, after a symbol or after `return`, `in`, `try`, `await` or `yield`; no
    `UserDefaults`, since the app keeps no settings of its own, and no `SWITCHBOARD_`;
  - one exception to the shell names, for tests only, added with the pairing screen: in a Swift file under a
    `Tests` folder, `#!/bin/sh` alone on the first line of a multi-line string literal is not reported, where
    that literal is the only one that starts on its opening line, and that line's code, outside any comment,
    ends with the quotes that open it. The self-test checks the app's child runner (`HostChild`, in
    `HostCLI.swift`) against children that end as told: a signal, a partial line, a lifeline that closes, a
    code on standard input. It writes such a child as a short `sh` script in its temporary HOME and gives that
    file to `HostCLI` in place of the interpreter, so the script is started by the app's own `Process`, the
    one the `[process]` rule allows, and the self-test starts nothing itself. A Swift stand-in would need a
    second compiled program, or a `Process` in the self-test, which the rule forbids; a Python one would need
    an interpreter, while the self-test checks the child runner with `--home` alone, no app given, and a
    shebang cannot name the bundled runtime at a path with a space, which `relocate` uses. Nothing under
    `Tests` is in the app: the self-test is compiled to a file of its own and handed to the smoke jobs beside
    the disk image, and `check_app.py bundle` holds the bundle to its five Mach-O files.
    The exception is that one line: `/bin/bash`, `/bin/zsh`, `#!/bin/sh -e`, a shebang on any other line or in
    a one-line string, a comment, `/bin/sh` anywhere else in the file or the script, and a string that starts
    on the stand-in's opening line are all still reported (`tests/guards/test_macos_lint.py` plants each);
  - `Process` only in `macos/App/HostCLI.swift`, which must write the bundled runtime's path,
    `Contents/Resources/runtime/bin/lucille-host-runtime`, and its arguments,
    `["-I", "-B", "-X", "utf8", "-m", "lucille_host"]`, outside its comments. The lint sees that they are
    written there, not that the `Process` gets them; a build test pins the lines where it does;
  - no read of a pasteboard, or of what is dropped on the app (the user pastes into a field, §11.3; writing,
    for Copy Diagnostics, is allowed by this rule). Copy Diagnostics writes through a text view's own Copy,
    so a build test and `check_app.py links` still refuse `NSPasteboard` altogether, and a build test holds
    every call of a view's `copy(_:)` or `cut(_:)` by the app's code to that one, in
    `macos/App/DiagnosticsPanel.swift`;
  - no `http://`, `https://`, `ws://`, `wss://` or `ftp://` in Swift, but for the one web page below, as
    one exact string literal in the opener's file and nowhere else;
  - one exception for the app's one opener, added with Open Date & Time Settings, Open Privacy Settings and
    Show Applications Folder: `macos/App/SystemPlaces.swift`, that exact path, may name `NSWorkspace` and
    make a URL from a string, and no other file may (`[open]` and the denylist in the lint). It names
    `NSWorkspace` once, comments included, in one call, `NSWorkspace.shared.open(<a name>)`, with no
    `configuration:` and no `withApplicationAt`. Each `URL(string:` there takes one string literal and
    nothing else, and the three literals are the places it may open, each once: two System Settings
    pages, `x-apple.systempreferences:com.apple.Date-Time-Settings.extension` and
    `x-apple.systempreferences:com.apple.preference.security?Privacy_FilesAndFolders`, and, added with
    the Gmail window (decisions/0003, "Second use"), one web page, Google's App Passwords page,
    `https://myaccount.google.com/apppasswords`, which the Gmail window's Open Google's App Passwords
    Page button shows in the web browser, so that the user can make the app password that window saves
    (`OPENABLE` in the lint). The page is fixed, holds nothing of the user's, and no text or request
    from Lucille names it. Its one other URL is `URL(fileURLWithPath: "/Applications", isDirectory: true)`, with nothing
    taken from it or added to it. It holds no other string. Its code, comments aside and each one-line
    string read as one token, is the designed file's token for token (`OPEN_DESIGN`): one function,
    `open(_ place: SystemPlace) -> Bool`, a `switch` that makes one URL for each place, one `guard`, and the
    call as its last statement; so no second function, and no URL kept from a property, another object or
    a member another file adds, reaches the call. Its strings are the design's in order (`OPEN_LITERALS`),
    so that each place opens its own address and Open Date & Time Settings never opens Files & Folders.
    The places are a closed list, `SystemPlace`, in `macos/App/PlaceRules.swift`, whose cases carry no
    value, so that nothing read at run time can make an address or reach the call except as one of these
    four cases; what the app sees only picks among them. Which problem offers which place is decided
    there, from what the app itself sees: the clock state `run` reports (which the hub's refusals of the
    host's writes set, spec/CLI.md), macOS's refusal of a folder, where this copy is, and the host's
    `not_a_folder` for a folder the app itself was adding. No text or request from Lucille, and no
    refusal of a request, offers one. Every call of the opener is in a button's action, a note's, Set
    Up's or the Gmail window's: a build test reads each call by its text, and the lint holds every other file to naming the
    opener only in such a call, `SystemPlaces.open(`, and to no `extension` of `SystemPlaces`,
    `SystemPlace`, `URL`, `NSURL`, `Optional`, `Equatable` or `Sendable`, no `typealias` that names one of
    them, and no new declaration of `URL`, `NSURL` or `SystemPlaces`, any of which could change what the
    opener's code makes or opens; and to no backtick, its strings included, since a backticked word is a
    name those rules do not read (the app's code has none). The closure Set Up's window calls for its
    place buttons is called only by their action, and set once (a build test counts each use).
    Everywhere else `x-apple.systempreferences` is refused, in any case, comments included; and
    `Privacy_AllFiles`, Full Disk Access, is refused in every Swift file, the opener's included. A tree
    without the opener is clean: opening nothing is safe. The two pages' spellings are the best known for
    macOS 13 and later, not yet seen on a Mac: `check_app.py places` opens each, on macos-15 as a gate
    and on macOS 26 and 27 as a record, and prints the windows System Settings shows, and its first run
    settles them. `check_app.py
    links` no longer refuses the `NSWorkspace` class among what the app imports, and now refuses Launch
    Services' and the Apple Event Manager's C calls (`LSOpen*`, `LSSetDefault*`, `LSRegister*`,
    `AESend*`) and the `NSAppleEventDescriptor` and `NSSharingService` classes. The login item's own call,
    `SMAppService.openSystemSettingsLoginItems()` (§9), opens System Settings with no URL and is not this
    exception's: it is the app's one other call that opens anything;
  - no phrase from `PRIVACY.md`'s must-not-claim list in the app's decoded Swift string literals (the
    self-test's aside), in the strings of the functions that render `Info.plist`, in the pins' `[app]`
    values, or in any plist or strings file. The allowlist for sentences that negate one ("That is not a
    review…") exists and is empty;
  - no `CFBundleURLTypes` or `CFBundleURLSchemes` anywhere it reads, except in the build's set of keys an
    `Info.plist` must never carry, and no handler for a URL in Swift (`onOpenURL`, `kAEGetURL`, an
    `open` parameter of type `[URL]` or `Array<URL>`, whatever its name). In the build tools, string
    constants joined with `+`, and an f-string whose every part is constant, are read as the one string
    they make. No release relaxes this rule: there is no URL scheme (§11.5);
  - no daemon (`LaunchDaemon`, `SMAppService.daemon`, `SMJobBless`, `launchctl` and the like), and no
    installer package (a `*.pkg` file, or `.pkg`, `pkgbuild`, `productbuild`, `productsign` or
    `installer` with `-pkg` later on its line, in Swift, the build tools or a workflow);
  - like every guard here, it catches accidents, not a determined author. It cannot see a phrase split by an
    interpolation; a phrase, URL or name split across Swift literals joined with `+`; an invisible or
    look-alike character inside one; a function used without being called where it is named
    (`let make = socket`, then `make(...)`); a name built at run time, or an Objective-C runtime lookup;
    an extension, in another file, of a type or protocol the opener's code names other than those it
    refuses (`NSObject`, `Hashable`); a URL decoded from data; a way to open something that no name it
    lists spells; or shell quoting inside a word of a workflow (`pkg'build'`).
- **The workflow lint** has `macos-26` and `xcode-27`, and no longer the three `macos-14` labels, whose image
  GitHub retires on 2026-11-02. Since GitHub now keys a new macOS image by its Xcode version, the next macOS
  will most likely arrive under an `xcode-*` label, not as `macos-28` or as `macos-latest` moving (an
  inference from GitHub's statement): the lint's label list is reviewed when GitHub announces an image.
- **`.gitignore`** has `.build/` and `.swiftpm/`, so nothing SwiftPM or Xcode writes beside a Swift package
  reaches the AST lint: a link such as `.build/debug` would trip its symbolic-link rule, and a library built
  there its compiled-file rule (`.o` files are not among that rule's suffixes). What SwiftPM writes there is
  inferred, not seen; a test plants such a tree.
- **The build tooling** (`tools/macos/`) is Python under the repository's AST lint. Its pure parts run, and
  are tested, anywhere; `build_app.py assemble` and `build` and every check in `check_app.py` need an Apple
  silicon Mac. One pins file, `tools/macos/pins.toml`, holds the runtime's URL and sha256, the app's name and
  identifiers, the deployment target, the Xcode version, the ripgrep commit and the ad-hoc signing choice;
  the host wheel's build backend is pinned by hash beside it (§6 says why it is a separate file). The
  version rule is checked by the build and by `check_app.py version` (§7, M11), not by this lint, which
  reads source and not what the build computes.
- **The private-string check** reads Swift and plist files like any tracked file.

## 21. What changes in existing documents

- **0001 "Pairing"**: the host's gate is four typed digits of Lucille's number, and the whole number after a
  wrong entry (§11.2, decided on 2026-11-21); `pair` reads the code on standard input, refuses while a pair is
  held, and, from the Connect release, refuses a code without its own nonce, which only a pairing delivered
  for its own connect code carries (§11.4); a new pair starts from the fresh policy (§11.6).
- **0001 "Local policy and upgrades"**: reload on change, and idle instead of exit (§10).
- **0001 "CLI verbs"**: the verbs and flags of §8.
- **0001 "Packaging, releases and verification"**: the Mac app as a second channel beside PyPI, built from the
  same wheel. "There is no auto-update" stays.
- **0001 and THREAT_MODEL.md, the pairing-code threats**: against a code an attacker made, the SAS agrees and
  does not help. The nonce and the pinned key (§11.5) refuse such a code in every shell, and the residual is §11.7's look-alike
  that passes the code on to the real Lucille, which the signed `from` names.
- **THREAT_MODEL.md, who the host trusts**: adds the embedded runtime (pinned by sha256), ripgrep (pinned
  commit), and Apple's notarization as a second trust root for a first install. The malicious-release threat adds
  the Developer ID key and the `macos-release` environment. The question of how a release carries exact
  dependency pins to an install is answered for the Mac app: they are inside it.
- **THREAT_MODEL.md, a known gap**: a first install trusts the page that linked the download. A page that links
  another developer's notarized app cannot be told apart by someone who checks nothing. The README and the About
  window name the Team ID.
- **PRIVACY.md** gains two sentences: "The Capsule app connects to nothing itself; only the host inside it
  connects, and only to Lucille's hub, the one its pairing code names. To connect, you type your chat username
  into Capsule, which checks it on your computer, and send a short code from Capsule to Lucille in your chat
  with it." and "macOS may contact Apple to check the app's signature and notarization; that is Apple's
  behaviour, not this project's."
- **PRIVACY.md's controls sentences** name both shells, since About shows the claim verbatim, for example
  "a log on your computer (`lucille-host log`; Activity in Capsule shows the latest entries)", "Pause
  in Capsule, or `lucille-host pause`", "Stop What's Running, or `lucille-host kill`", "Disconnect in
  Capsule, or `lucille-host forget`". README's copy of the claim and CLAIMS.md's entries for those
  sentences change in the same pull request.
- **CLAIMS.md and its guard tests**, from the Connect release: "A pairing completes only in answer to a
  Connect this computer asked for", as a guard entry mapped to the nonce tests. It is not a sentence of the
  claim, and Lucille still starts every pairing: the user adds the computer on Lucille's page (0001,
  "Pairing", step 1).
- **README.md**: "Install on a Mac", naming the download, the Team ID and the signer's name, and the rule
  "Until this README names a release, a disk image called Capsule did not come from this repository."
  It says to use either the app or a `pipx` install on one Mac, not both (§9).
- **VERIFYING.md**, a new section "The Mac app":
  1. `shasum -a 256` against `SHA256SUMS`, and `gh release verify-asset`.
  2. `gh attestation verify Capsule-macOS-arm64.dmg --repo gald33/lucille-host --signer-workflow
     gald33/lucille-host/.github/workflows/release.yml --source-ref refs/tags/vX.Y.Z --deny-self-hosted-runners`.
  3. Apple's view: `spctl -a -t open --context context:primary-signature -vv` and `xcrun stapler validate` on
     the image; `codesign -dv --verbose=4` (Team ID) on the app.
  4. The Python inside (built, §18): `tools/macos/verify_app.py "/Applications/Capsule.app"` downloads the
     listed wheels from PyPI, checks their hashes against the release's lock, and compares every file under
     `site-packages` with the wheels' `RECORD`, listing any file that came from none. The installer-written
     files of each `*.dist-info` (`INSTALLER`, `REQUESTED`, `direct_url.json`, and the rewritten `RECORD`)
     are named, and each `RECORD` is compared line by line with the wheel's own; a `.pyc` is admitted only
     by its name, one per listed `.py`, and `check_app.py bytecode` judges what it holds. The release wheel
     carries its PEP 740 attestation, as today.
  5. What this cannot establish: the Swift app, the runtime and ripgrep beyond review and their pins; what
     Apple's notarization looked for; whether the copy in Applications is still the one verified after a same-user
     process touched it (`codesign --verify --deep --strict` detects a changed sealed file).

## 22. Mac invariants and their tests

These join 0001's "Host invariants and their tests".

| # | Invariant | Test |
|---|---|---|
| M1 | No listener: neither the app nor the host opens a listening socket, a Mach service or an XPC listener | `lsof` on the end-to-end run; `macos_lint` |
| M2 | The app makes no network connection; the host connects only to its hub | `lsof` sampling against a loopback hub; `macos_lint` |
| M3 | Nothing from outside the keyboard changes policy: no link reaches the app, and a pairing delivered in the drop room reaches only `pair`, whose fresh policy (§11.6) is the one change it makes | `macos_lint`: no URL scheme, no handler for a URL; core tests: refused deliveries leave the policy digest unchanged |
| M4 | From the Connect release, the host redeems only a code answering its own pending request, and signed with a key the release pins | core tests: no nonce, wrong, reused, expired, two deliveries at once; no signature, an unknown key id, another key, a signature over another code, another nonce or another `from`; a signed account that is not the typed username, which ends the Connect; each refused before `pairing.accept`, with no store write and no spawn; a pair made under a revoked key id ends at start |
| M5 | The host's gate opens only on Lucille's number, typed: the first entry is its last four digits, once; every entry after a wrong one is all eight. It never shows its own last four before | core tests: a wrong entry, then only the whole number taken, four digits then refused without counting, three wrong entries forget, the right entry opens; `pair status` carries the first four digits only, and none after a wrong entry |
| M6 | Nothing in the environment changes what the bundled runtime loads | `check_app.py environment`: with `PYTHONPATH`, `PYTHONHOME`, `PYTHONSTARTUP`, a user site, `PYTHONUSERBASE` and the working folder each set to load a planted module, the runtime run with the app's flags loads none; for each, a control run without `-I` must load it, or the check fails. `PYTHONSTARTUP` is read only by an interactive interpreter, so no run the app makes (`-m lucille_host`) could load it even without `-I`; its control runs `-i`. With `PYTHONPYCACHEPREFIX` set, the runtime run with the app's flags reads `.pyc` files from no other tree; its control, without `-I`, names the prefix. No `.pth` file ships beyond the installed `RECORD` files, which `check_app.py record` compares with the wheels'. On the ad-hoc bundle (signed without the hardened runtime, §7) on macOS 15, 26 and 27, and again on every signed build in `macos-verify`. That covers the Python variables and files above only: no check plants a `DYLD_*` variable, and without the hardened runtime dyld may honour one in the interpreter (from memory of Apple's hardened runtime documentation; not read in a source here and not tested). The runs the app starts get only `HOME`, `PATH`, `LANG`, `USER`, `LOGNAME` and `TMPDIR` (`HostCLI.swift`, `environment()`) |
| M7 | Developer ID builds: hardened runtime, no entitlements, every Mach-O signed by the team | signing-job checks, on signed builds only: an ad-hoc build has neither the hardened runtime nor a Team ID (§7), so library validation against a Team ID is checked only on signed builds |
| M8 | The bundle is never written at run time | `check_app.py readonly`, after `chmod -R a-w`: the host runs, nothing in the bundle changes, no `.pyc` appears or changes, and `codesign --verify --strict` passes after; the signature is checked again after every other check; the read-only end-to-end run once it exists. On the ad-hoc bundle on macOS 15, 26 and 27, and on every signed build |
| M9 | Nothing runs as root, at install or at run time | no `.pkg`, no daemon (`macos_lint`); uid 0 refused (0001) |
| M10 | The wheel inside is PyPI's; every file under `site-packages` is a file of a wheel's `RECORD`, except the named installer-written files, and the only `.pyc` there are the build's, one `checked-hash` file per `.py` a `RECORD` lists | the build guard, byte for byte before signing (`payload.record_problems`, also run on Linux); `check_app.py record` on the signed bundle, which holds each wheel `MANIFEST.json` names to `uv.lock` and the host wheel to the sha256 the wheel step output, and where each Mach-O file is compared with its wheel's after both signatures are removed, and that comparison is reported, not failed (§6); `check_app.py bytecode`, which compares each `.pyc` with what the bundled interpreter compiles; post-release checks; `verify_app.py`, built, which holds site-packages to the wheels it downloads again, and every other file to the pinned runtime and the source (§18) |
| M11 | A build from a tag has one version number; any other build records its real version in `MANIFEST.json` | the build's version rule (`bundle_versions`, tested on Linux); `check_app.py version` on the built app |
| M12 | The app writes nothing outside the host's own folders except what macOS writes for any app | the `~/Library` diff (`check_app.py library-diff`): a changed path that names the bundle identifier, the app's name or `lucille` must match `tools/macos/library-allowlist.txt`; every other change is printed, not gated; the state folder of the app's profile (`mac-app`) must be among the changes. What it cannot see is below the table |
| M13 | Pairing and the read loop start no process | the audit-hook test, on Linux and macOS |
| M14 | No host outlives its app unseen | close the pipe: `run` drains and exits 0 |
| M15 | One host per profile | a second `run` exits 21 |
| M16 | A policy change applies to the next decision | remove a folder while `run` runs; the next request for it is refused `path_outside_root` |
| M17 | Every new pair starts from the fresh policy | pair, enable, forget, pair again: only `host.describe`, no folders |
| M18 | The app never offers to widen access in answer to Lucille | review, and a UI snapshot of a `not_enabled` entry with no button: the pairing check's `p-activity-not-enabled.png`, where Activity's only button is its disclosure |
| M19 | Text from Lucille is shown only in Activity, its path and operation in quotes and its folder only as a valid alias, and reaches no argument, menu line, button or note. The one exception is `host_too_old`'s `min_host_version`, which the app reads only as MAJOR.MINOR.PATCH digits (`HostObject.isMinHostVersion`, spec/PROTOCOL.md §10) and shows only in the update notice's title and in the menu's line that shows the notice again (§16) | `tests/test_macos_build.py`: only `HostJSON.swift`, which decodes a request's op, folder and path, and `RequestLog.swift`, which keeps them `fileprivate`, read them, and only the Activity panel shows `RequestText`'s words; `HostJSON.swift` decodes `host_too_old` only when `isMinHostVersion` holds; the self-test: its list of minimums not in that form (`checkJSON`), each dropped, and a path with a control, format, line or paragraph separator character, a quotation mark that opens or closes, or a quotation mark, apostrophe or prime of the fixed list `RequestText.quoteLookalikes` (which `tests/test_macos_build.py` makes again from Python's `unicodedata`), is not shown, and a long one is cut. The list is chosen by name, not by looks: a modifier letter double prime (U+02BA), a ditto mark (U+3003), a Hebrew gershayim (U+05F4) and the corner brackets are still shown |
| M20 | The app's one opener opens only the four places §20 lists, each from a click: two System Settings pages, Google's App Passwords page and the Applications folder, never Full Disk Access, and none in answer to a text or request of Lucille's; the app's one other call that opens anything is the login item's `openSystemSettingsLoginItems()` (§9) | `macos_lint` (`[open]` and the denylist): in `macos/App/SystemPlaces.swift`, one call, in the designed code token for token, of the URLs written there, each place its own, and in every other file no call that opens, the opener named only in a call, and no extension of a type its code names; the denylist's other ways to open a URL or another application, which the lint lists and says what it cannot see; `tests/test_macos_build.py`: the places are a closed `SystemPlace`, each URL is its place's, every call of the opener is in a button's action and opens only from that button, and the files that decode or show Lucille's requests and the pairing (`HostJSON`, `RequestLog`, Activity, `Pairing` and its window, `Supervisor`) name none of the opener's types; the self-test (`checkPlaces`): which problem offers which place, and that no refusal of a request offers one; `check_app.py places`, which opens each System Settings page and reads its window (a gate on macOS 15, a record on 26 and 27); `placement`, which presses Show Applications Folder and reads the Finder's window; `ui`, best effort, which presses Open Privacy Settings where macOS asks about a folder in Documents |

**What M12's check cannot see.** It is weaker than the invariant. It walks `~/Library` before the app is
launched and after the menu has been driven, and fails only on a new, changed or removed path whose name
holds the bundle identifier, the app's name or "lucille", in any case, and that the allowlist does not
allow. The allowlist starts with the host's own folder (`Application Support/lucille-host/`) and the app's
`Preferences` file, and gains a line only after a run shows the path, with the run and the reason. So it
does not catch a write to a path whose name says nothing of the app, which it only prints; nor anything
under `~/Library/Developer` or `~/Library/Android`, which it skips because the runner images keep their
own tools there; nor a folder macOS does not let it read, which it lists; nor anything outside
`~/Library`; nor what the app writes in a run that does not take the paths CI drives. In `macos-app`, a
second snapshot and diff around the `pairing` check see what that check makes the app write (the Set Up
window shown, and what registering the login item writes under `~/Library`; macOS keeps the item's own
record elsewhere, believed to be outside `~/Library`, which no diff sees). The smoke jobs do not run
`pairing`, so there those paths stay unseen. The state folder of
the app's profile (`mac-app`) must appear among the changes, so a walk that saw nothing, of the wrong
folder say, fails rather than passes. On the smoke jobs, where the menu may not be driven, the check makes
those writes itself first (`pause`, then `resume`).

## 23. Threats the Mac app adds or bounds

| Threat | What bounds it | What is left |
|---|---|---|
| A website or another app hands the app a code | the app registers no URL scheme and never reads the pasteboard itself (§11.3, §11.5); the core refuses a code without its own nonce | none known beyond §11.7 |
| A scam that hands the user a code made with the public library | the nonce refuses it in every shell; the paste form was never published, and is gone (§11.3) | a user talked into reading out codes |
| A connect code or a pairing code intercepted, in the chat or the drop room | Lucille's signature, which only a holder of the pinned key can make (§11.5): the interceptor cannot deliver a code the computer takes, and the commitment's collision gives it no lever; the typed digits against a key holder in the middle of the user's chat with the real Lucille (§11.2) | spending the request; redeeming Lucille's code first, which exposes Lucille's side, not the computer (§11.7); with Lucille's key too, 1 in 10,000 per Connect, or 2 in 10,000 with a collision |
| A look-alike chat account is sent the connect code, and delivers its own | the pinned key: the host refuses a code Lucille did not sign, before any number (§11.5) | none from the look-alike itself |
| A look-alike, or anyone who learns the code, sends it to the real Lucille from its own account | the username the user types before connecting, which the signed `from` and `handle` must name, or the Connect ends (§11.5); Lucille binding the pair to that account and refusing a second delivery (Lucille policy); Capsule naming Lucille's chat accounts (§11.7) | a user talked into typing the attacker's username by the attacker, since neither a screen nor the host's log shows it (§11.5); an attacker who holds the user's own chat account |
| Lucille's signing key stolen or misused | a separate signing service (Lucille policy); revocation in the next release, kept in every later one, which ends the pairs made under it (§11.5); the typed digits, only against a key holder in the middle of the user's chat with the real Lucille | a key holder with its own channel to the user, against which the gate opens for certain and the typed username does not help; hosts not updated, since there is no auto-update |
| A connect code from someone else's Capsule, sent to the user's Lucille | Lucille's `connect` command says what connecting does, and asks (a recommendation to Lucille, §11.7) | Lucille's side: the job arguments it sends and the results it trusts, not the user's files |
| A compromised hub | the drop room is named and sealed from a 50-bit code stretched with a salt bound to the epoch; the expiry bounded by the computer's clock (§11.4); the typed digits | delaying or withholding posts; the request's note and timing, to an offline search after the window |
| Compromised build or signing path (runner image, action, dependency, runtime tarball) | hosted runners; SHA-pinned actions; sha256-pinned runtime, wheels and ripgrep; a signing job that runs only Apple's tools and one reviewed script; the owner's approval | a malicious runner image or Xcode; provenance is SLSA build level 2 |
| A leaked Developer ID key or API key | environment secrets, used only in the signing job, deleted at its end; certificate revocation; notarization's audit trail | software signed under this project's name until revocation |
| A Lucille page that links a different app | the link targets this repository's releases; README and About name the Team ID | a user who checks nothing |
| Apple | trusted for Gatekeeper only; copy never says "verified" | Apple can revoke the certificate or a ticket |
| The app's one opener sends the user somewhere they did not choose | a closed list of four places, whose URLs are written in one file, each its place's; one call, from a button's click; no text or request from Lucille, and no refusal of a request, offers a place (§20, M20); `check_app.py links` refuses Launch Services' and the Apple Event Manager's C calls | what `NSWorkspace` does with the URL, which is macOS's; the two pages' addresses, not yet seen on a Mac, may open another page or none; a hub that refuses the host's writes makes the app offer Date & Time Settings, since the clock's place follows the clock state `run` reports |
| macOS prompts at a moment the user did not cause | `roots check` during setup; the inference, not yet tested on a Mac, that the app is the responsible process (§12) | a prompt in the interpreter's own name, or a folder whose grant does not reach the child (§12) |
| Same-user malware | out of scope, as before; on Developer ID builds only (§7), hardened runtime and library validation are defence in depth, never claimed | it can run the bundled interpreter and read the host's Keychain items, run verbs, and rewrite the log |

## 24. Windows and Linux

- **The seam is the CLI contract**, not the Swift code. Any shell starts `run --json-events
  --exit-on-stdin-eof` as its child, reads events and calls verbs. The lifeline works over pipes on every OS.
- **The runtime build is generic.** The pins file is keyed by target triple, and `uv pip install
  --python-platform <triple>` already accepts Windows and Linux triples.
- **Logic every shell needs is in the core:** alias rules, operation copy, the claim, URLs, the nonce,
  Lucille's pinned key and its check, the typed gate, the fresh policy, reload on change, downgrade refusal,
  `uninstall-data` and `diagnostics`. A second shell is views plus OS calls.
- **The core's Windows port is its own work.** `os.lockf`, SIGHUP, process groups and the `O_NOFOLLOW` walk are
  POSIX, and `os_family: windows` is a protocol change Lucille must accept first. A Windows shell would be a
  signed per-user installer with a per-user startup entry and keyring's Windows backend. Not designed here.
- **Linux** users are mostly served by `pipx`, plus a `systemd --user` unit the core could write later. From
  the Connect release, a command-line user pairs the same way: `lucille-host pair` prints a connect code to
  send to Lucille in the chat, waits for Lucille's pairing, and reads the four digits (§11.4).
- **Not reused:** the Swift code. It is small on purpose.

## 25. Delivery order

1. **The contract and the pipeline.** `--json` for the built verbs, `roots check`, alias suggestion, operation
   copy; the Swift app without pairing (Welcome, Folders, Operations, Pause, About); the build tooling, CI and
   the candidate workflow. Exit: CI green on Linux and macOS, and a notarized candidate in a draft release that
   settles the layout, library validation under the hardened runtime, the entitlement, the offline first
   launch and the Keychain questions. That candidate needs the project's Apple Developer membership; it does
   not gate step 2's ad-hoc builds on the repository owner's Mac.
2. **The repository owner's Mac.** With the release that adds pairing: the paste form, the typed gate,
   supervision, open at login, Activity, Quit, Disconnect, the fresh policy. Ad-hoc builds on the owner's Mac
   until the project's Apple Developer membership exists (§3.2), then candidates only.
3. **The first public disk image.** Connect from Lucille's chat, Remove, Copy Diagnostics,
   bundled ripgrep, the Mac jobs in `release.yml`, `verify_app.py`, the reproducibility job (`verify_app.py`
   and the rebuild job are built, the rebuild job in `ci.yml`, recording a difference without failing,
   §18). Gated on the test
   with three people (§19) and on the rebuild job and `lucille-host verify` (0001).
4. **Later.** An updater, if ever decided; Windows; a Linux tray shell.

## Not decided yet

- Whether notarization accepts Mach-O files under `Contents/Resources`, or they move to `Contents/Frameworks`
  and the interpreter to `Contents/Helpers` (§6).
- Whether the Developer ID-signed bundle loads under library validation and the hardened runtime, which
  only a candidate exercises (§7). An ad-hoc build signed with the hardened runtime did not load
  `cryptography`'s extension on a real Mac, and the maintainer reported one signed without it loading it,
  on the same Mac (§7).
- Whether the interpreter needs `allow-unsigned-executable-memory` under the hardened runtime (§7).
- Whether a first launch works with no network when only the disk image is notarized and stapled (§7).
- Whether macOS holds the app responsible for its child's file access, which name a prompt carries, and
  whether an Open-panel grant of a folder reaches its contents and the child (§12).
- Whether `roots add` records a folder's identity, so a different folder later made at the same path is
  reported (§12).
- What the Finder does when the new app is dragged over a running old one (§16).
- The Keychain's file-based implementation, which keyring's macOS backend uses and Apple calls "on the road
  to deprecation" (§16).
- Localization and right-to-left layout; the first version is English only (§1).
- Whether the Keychain's delete-then-add on each save, about 288 times a day from the 5-minute touch, ever
  prompts under the signed interpreter, and what it costs.
- macOS 27's treatment of a menu-bar app whose icon the user hides (§9).
- The chat accounts that are Lucille's, which the core lists and the app names (§11.4, §11.7).
- What the connect code's stretch costs on a Mac and on Lucille's side (§11.4); the parameters stand until
  it is measured.
- A check symbol in the connect code (Crockford's mod-37 symbol), which would tell a typo from no Capsule
  waiting, at one more symbol to type (§11.4). A review recommends keeping ten symbols for the code and
  spending an eleventh, if any, on this.
- The canonical `from` for chat services other than Telegram, whose form §11.5 fixes, and whether each such
  service's id may be logged.
- How long a new key is out before Lucille signs with it, and the format of the list of revoked key ids
  (§11.5).
- A full 32-byte commitment in the library, which would take the collision out of §11.2's bound against a
  holder of Lucille's key; it is the library's to change.
- Two hub changes, also the library's: refusing at post time a body the hub cannot serve back (a 2.6.0 hub
  stores an unsealed body nested about 300 lists deep, then fails every read of its room with a 500, which
  the client reports as a hub error), and capping a post's size (a 2.6.0 hub accepted one of 64 MB). Until
  then the host's warning on an expiry after hub-failed reads (§11.4, step 5) stands in for them.
- Intel Macs (§5).
- An updater (§16).
- A launcher embedding Python in place of the renamed interpreter (§6).
- The exact wording of each macOS dialog, which the app's announcements quote.
