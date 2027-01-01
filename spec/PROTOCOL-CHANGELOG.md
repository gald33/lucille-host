# lucille.exec protocol changelog

Every change to the protocol in [PROTOCOL.md](PROTOCOL.md), its JSON Schemas and its fixtures is recorded
here, newest first, in the same pull request as the change.

## The versioning rule

- A version is `MAJOR.MINOR`. The `v` field of every message names only the major: `lucille.exec/1`.
- **A minor change is additive.** It adds a field, a code or an operation, and changes or removes nothing.
- **An editorial change** only corrects a fixture to agree with the prose and the schemas (where a fixture
  disagrees with them, the fixture is wrong), or makes the prose clearer, and changes nothing either side may
  send or must do. It is recorded here and changes no version.
- Every schema is closed, so an older receiver refuses anything a minor change adds. A sender therefore uses
  an addition only once the receiver is known to accept it:
  - Lucille sends a new request field or a new operation only with `min_host_version` set to the first host
    release that accepts it.
  - A host sends a new reply field or a new code only in a release made after Lucille accepts it.
- **A major change ships only after Lucille supports both majors.** Anything that is neither additive nor
  editorial is a major change: a new `v`, and its own schemas under its own `v<major>/` directory, beside
  the old ones.
- Each additive or major entry names the host release that first accepts the change, and, for a change
  Lucille must accept first, the date Lucille's side reported accepting it; an editorial entry names none.
  This repository cannot prove that date.

## 1.0 (draft, unreleased)

The first version.

- **Transport.** Requests and replies travel on the channel `lucille.exec`, as Switchboard notes with no
  thread, only in a work room that Lucille minted with `sharing.share_new` and offered over that one
  computer's pair; the host acts only on requests in a room it accepted. `pair:<name>` carries only the
  Switchboard library's own notes, which the host reads as wakes.
- **Offers.** The host's accept policy (five checks; the two that can run only after `sharing.accept` hold
  for every held room at every use and end in an immediate leave on a failure; a refusal by the other three
  is not final), a cap of two rooms, which room is newer (one that has passed the two later checks), no
  accept while several offers are pending, no re-accept, and the host's listening, touching and resolving
  rhythm (no touch before the host's SAS gate opens, then one every 5 minutes).
- **Rooms.** One standing work room per computer, replaced only on re-pair or a suspected leak (a heal or a
  lapse of `pair:<name>`), never on a schedule; what each side does with a replaced room, at re-pair, at the
  end of a pair, and with a room the host leaves on its own, which is not replaced; who leaves a room, and
  when.
- **Agent ids.** The host's local agent id is `lucille-host`, and Lucille's is never that. Agent ids are
  not authentication.
- **Messages.** The request envelope and the four operations of the v1 catalog (`host.describe`,
  `host.sleep`, `files.sha256`, `files.search`), each with its own closed `args` schema; the reply's three
  shapes; the closed status and code lists; the document `host.describe` returns in `stdout`, which no
  decoding, redaction or capping touches.
- **Rules.** The refusal order (`host_too_old` before the envelope check); which reply decides a job; the
  named rules `strings`, `integers`, `request-size`, `stream-size` and `not-after-range`; how size is
  measured; decoding, redaction and capping, and the host's rule `raw-ceiling` (at most 4 MiB of each
  stream's raw output is kept, and what is not kept sets the truncation flag); containment, which keeps
  paths out of the host's own folders and Linux's `/proc`, and off FIFOs, sockets and devices;
  `not_after`, TTLs and expiry; dedupe, restarts and transport failures; pause (read again just before a
  start), kill, timeout and drain.
- **Revised in the draft, with the host's first code.** These change what a side may send or must do:
  - `failed` means the host decided to run the operation and it did not finish; it was "it started and did
    not finish". `interrupted` now covers, besides a restart between the decision and the reply, a decision
    the host did not carry out because a pause or a drain came before the start, or because the process
    could not be started. So `interrupted` does not say whether the operation ran, and Lucille must not
    read it as either (§11).
  - SIGHUP drains as SIGTERM and Ctrl-C do, unless the host was started with it ignored; an operation
    decided but not yet started when the drain begins is not started (§16).
  - The pause flag is read again just before a start, and a pause set in between turns the decision into
    `failed` with `interrupted` (§16).
  - A stream's truncation flag is also set by output the host did not keep under `raw-ceiling` (§11, §13).
  - `path_outside_root` also covers a path into the host's own configuration or state folders, through
    Linux's `/proc`, or naming a FIFO, socket or device (§10).
  The reply schema's descriptions changed to match; no field, status or code was added or removed.
- **Added in the draft, 2027-01-01: `browser.open`, `browser.read`, `browser.act` and `browser.screenshot`,**
  a fifteenth to an eighteenth operation, in a hosted sandbox only (§10, decisions/0007): they open, read, use
  and picture a web page in the sandbox's own browser. An act that would pay, delete, sign in or send answers
  `needs_approval` and is done only when asked again with the token that answer gave. Their replies are a
  child's output, as any operation's; no field, status or code was added. Lucille sends them only to a host
  whose `host.describe` lists them, and with `min_host_version` set to the first release that has them.
  Lucille's side has not reported accepting this; this repository cannot prove that date.
- **Added in the draft, 2026-12-24: hosted mode, `shell.run`, and the `hosted` key of `host.describe`.**
  A host in a hosted sandbox (a file only root can make says so; §10, decisions/0006) has a fourteenth
  operation, `shell.run`, with `args` `{root, cmd, timeout_s}`: it runs a shell command Lucille wrote, in
  the folder `root` names. It exists only there: anywhere else it is refused `not_enabled`, whatever its
  arguments, and no policy can enable it. `host.describe`'s document gains an optional `hosted`, `true`,
  written only in a hosted sandbox. No status or code was added. This changes what a host may run for
  the first time (every operation before it runs a catalog program with request values after `--`), so
  Lucille sends `shell.run` only to a host whose `host.describe` says `hosted: true`, and with
  `min_host_version` set to the first release that has it. A receiver that has not accepted `hosted`
  never sees it: a host that is not in a sandbox does not write it. Lucille's side has not reported
  accepting this; this repository cannot prove that date.
- **Added in the draft, 2026-11-18: `github.read`,** a fifth operation, in the host's catalog from the
  development version after 2026-11-18 (its implementation). Its
  `args` are `{credential, path}`: a stored credential's name, and one of a fixed list of GitHub read
  endpoints, with a fixed set of query keys, which its schema's pattern holds (§10). Its reply is a child's
  output, as any operation's: GitHub's body on `stdout`, the HTTP status and any `Link` header on `stderr`,
  and an exit code that says how the call went (§11). No field, status or code was added. The host's side
  is in [decisions/0003](../decisions/0003-local-credentials.md) ("First use"). Lucille sends it only with
  `min_host_version` set to the first release whose catalog has it. With the implementation, §10's words
  on the credential changed from "which never leaves it" to say where it goes: to `api.github.com` alone,
  never to Lucille. The schema did not change.
- **Added in the draft, 2026-11-18: `gmail.check`, `gmail.mailboxes`, `gmail.search` and `gmail.read`,**
  four read-only operations that read Gmail over IMAP with an app password stored on the computer (§10). Their replies are a child's output: one JSON object on `stdout`, and an exit
  code that says how it went (§11). No field, status or code was added; one prose rule was, `gmail-args`
  (§10), which the host checks after the schema, before anything runs. The host's side is in
  [decisions/0003](../decisions/0003-local-credentials.md) ("Second use"). Lucille sends them only with
  `min_host_version` set to the first release whose catalog has them. With the implementation (2026-11-19)
  they joined the catalog, and §11's words on their documents changed: `gmail.read`'s document gained
  `attachments_truncated`; each document is fit to `stream-size`, leaving out, each with its flag, what does
  not fit; `truncated` in a search or mailbox list now also says that some were left out to fit; and a
  mailbox's name, an attachment's `content_type` and its `filename` have limits. The schema did not
  change.
- **Revised in the draft, after the 0.1.0 tag: `files.search.schema.json` states more of §11.** It now
  refuses a text path that is absolute or has an empty or `..` part (a pattern), and an `error` with a
  match or with `truncated` false (two closed shapes, in a `oneOf`). The byte bounds on paths and lines,
  which a schema counting characters cannot state, are a named rule, `search-bytes` (§11), which the
  fixtures name. The host now also refuses, as `unreadable_output`, a path of ripgrep's with an empty
  part, so that every document it writes is one the schema accepts. §11 says a client reads `error`
  first, since an error document can come with `exit_code` 0. No document the host wrote before is
  refused, but for a path with an empty part, which ripgrep does not write.
- **Revised in the draft, 2026-11-27: `files.search`'s reply is a document.** Its `stdout` was
  ripgrep's text output, `path:line:text` a line; a newline in a file's name wrote a line that read as
  a match. Now the host runs ripgrep with `--json` and returns, in `stdout`, a document held to a new
  schema, `files.search.schema.json`: `{"matches": [{"path", "line_number", "lines",
  "line_truncated"}], "truncated", "error"}`, each path and line as ripgrep gives it, `{"text": ...}`
  or `{"bytes": <base64>}` (§11). At most 1000 matches, each line cut at 1000 bytes, the document fit
  to the stream's cap; `truncated` says when not all is there, and the reply's `stdout_truncated` is
  the same. Output the host does not read as ripgrep's messages gives the document with no matches and
  `error` `unreadable_output`. A new fixture kind, `fixtures/files.search/`, and a reply fixture,
  `done-files-search`. The reply schema did not change: no field, status or code was added. This is a
  change to what the host sends, made in the draft: no host release has had `files.search`, and
  Lucille has accepted no version yet. §10 now says what "hidden" means (a name that starts with a
  dot, ripgrep's rule) and that ripgrep's standard input is `/dev/null`.
- **Added in the draft, 2026-11-27: `credential.ask`,** an operation that asks the user to save a
  credential on the computer, typed there into the host's own prompt (§10). Its `args` are `{service, name,
  reason?}`: a service the host has a template for (`github` or `gmail`), a credential's name, and Lucille's
  own words, shown apart. It carries no value and names no hosts: the host binds the credential to its
  service template's hosts alone. Its reply is a child's output, `{"answer": "saved"}` or `{"answer":
  "declined"}` (§11). No field, status or code was added; one prose rule was, `credential-ask-args` (§10),
  which refuses in `reason` the characters that would move, hide or blank out text, and runs of spaces.
  The host's side is in [decisions/0003](../decisions/0003-local-credentials.md) ("Entry"). Lucille sends it
  only with `min_host_version` set to the first release whose catalog has it.
- **Added in the draft, 2026-12-01: `whatsapp.chats`, `whatsapp.search` and `whatsapp.read`,** three
  read-only operations that read the WhatsApp Mac app's own database, `ChatStorage.sqlite`, in a folder the
  user added as a root (§10). They take `root` like `files.search`, and each reads a private copy of the
  database and its log, never the app's files and never WhatsApp's servers. Their replies are a child's
  output: one JSON object on `stdout`, and an exit code that says how it went (§11). No field, status or
  code was added; one prose rule was, `whatsapp-args` (§10), which the host checks after the schema, before
  anything runs. Lucille sends them only with `min_host_version` set to the first release whose catalog has
  them.
- **Files.** JSON Schemas (draft 2020-12) for the request, the reply and the `host.describe` document, closed
  at every level; golden fixtures for requests, replies, `host.describe` documents and decoding. Both ship
  in the wheel under `lucille_host/spec/v1/`.
- **Not specified in v1.** Detecting a leak of a room's key alone; re-finding an offer a crash hid; how a
  receiver treats a body with a duplicate key; a bound on how deeply a body nests
  ([PROTOCOL.md §19](PROTOCOL.md#19-not-specified-in-v1)).
- **Revised in the draft, after review.**
  - Check 3 of the accept policy compares the two hub URLs as strings once every `/` at the end of each
    is removed ([PROTOCOL.md §6](PROTOCOL.md#6-offers-and-the-hosts-accept-policy)). That is exactly how
    agent-switchboard 2.6.0 stores both: it removes them when it decodes a pairing code (sb
    `pairing.py:599`) and when it keeps an offered room (`sharing.py:1613`). The reviewed text removed one
    trailing `/` and compared the two "as URLs", which left open whether case, a default port or a query
    counted. Now a code or a room from any writer that adds `/` at the end compares equal, and the rest of
    each URL must match as written: case, a port, a query, a fragment, and a `/` before a query or a
    fragment, which is not at the end. 2.6.0 itself writes no `/` at the end of either URL
    (`pairing.py:1430`, `sharing.py:1433`), so between two 2.6.0 sides only the second half matters (see
    the next entry).
  - Lucille mints each work room with the same hub URL as the pairing code it gave that computer, every
    trailing `/` aside ([PROTOCOL.md §6](PROTOCOL.md#6-offers-and-the-hosts-accept-policy)). Check 3
    compares the two as strings, so a room minted on the same hub under another spelling of its URL, such as
    another case or a port, would fail it, and the host would leave the room for good.
  - Before the checks of the refusal order, `host_too_old` included, the host sets aside a body that is not
    a JSON object, has no `dir: "request"` or has no well-formed `job_id`, and posts nothing for it
    ([PROTOCOL.md §12](PROTOCOL.md#12-which-refusal-wins)). §10 already said the host posts nothing for
    such a body; §12 now says that this comes before the checks. Dedupe, the first check, can still end in
    no reply.
  - The prose now states the forms the schemas already held `host_version` and `catalog_version` to: a
    digit first for `host_version`, a letter or digit first for `catalog_version`, then letters, digits,
    `.`, `+`, `_` or `-`; and that neither list in the `host.describe` document names an entry twice
    ([PROTOCOL.md §11](PROTOCOL.md#11-replies)). This changes nothing either side may send.
  - Fixtures ([PROTOCOL.md §20](PROTOCOL.md#20-fixtures)). A fixture kind for the `host.describe`
    document, `fixtures/host.describe/`. Two fake job ids with a letter in every group join the numbered
    ones. §20 now lists what the fixtures are written to pin, and says that a change to a pattern that
    none of its lists names may pass every test, with examples. With the fixtures added, they now hold: a
    request with two faults for each two neighbouring checks of §12 that one request can fail together,
    and for each of four bodies the host does not answer with a `min_host_version` the host is older than;
    a body at and one past each numeric and length bound no pattern implies; and, for each pattern but the
    one that refuses only U+0000, in each message and document, the bodies `tools/spec/gen_fixtures.py` writes: an empty string, one character of each
    refused kind in each class's place, each separator left out, doubled or replaced, each counted
    repetition one past its bound, and each part of `min_host_version` empty or `00`. A test checks that
    the script writes exactly the committed files, and that each of their bodies has that one fault and no
    other. Some fixtures are renamed, so that the members of each family are named alike, and some are
    replaced by the script's.
  - Editorial: three citations of agent-switchboard 2.6.0 are corrected (the share wake at
    `sharing.py:1175-1186`, in §5; `ShareStore`'s owner-only text at `:263-273` and the `Store`
    interface's request to keep the store encrypted at rest at `:237-240`, in §18), and §10 gives `1.2`
    and `1.2-beta` as host versions that do not start with a numeric triple.
- **Revised in the draft, with the host's pairing and read loop.**
  - No re-accept ([PROTOCOL.md §6](PROTOCOL.md#6-offers-and-the-hosts-accept-policy)). The text said the
    host never accepts again a room it has left. Through the sharing calls the host uses, a pending offer
    shows no workspace, so the host can tell a room it left only once it has accepted it: it then leaves the
    room at once and never uses it, as it does a room that fails check 3 or 4. Lucille therefore sees an
    "accepted" record for such a room, and then the host's `left` record.
  - An accept that fails without refusing the offer, because the hub or the pair room could not be read, is
    tried again after the next touch that reads the pair room
    ([PROTOCOL.md §6](PROTOCOL.md#6-offers-and-the-hosts-accept-policy)). The text listed no such time, and
    the library reports an offer once, so such an offer waited for an unrelated event.
  - The host reads the library's notes from its own share store after every sharing call, a refused one
    included, so that an offer noted inside an accept that then refused is not lost
    ([PROTOCOL.md §6](PROTOCOL.md#6-offers-and-the-hosts-accept-policy) and
    [§19](PROTOCOL.md#19-not-specified-in-v1)).
  - A deeply nested body is a point v1 leaves open; meanwhile the host reads a body nested more than 64
    levels deep as one it cannot open, and posts nothing for it
    ([PROTOCOL.md §19](PROTOCOL.md#19-not-specified-in-v1)).
- **Revised in the draft, with the command line's `--json` contract** ([CLI.md](CLI.md)).
  - Editorial: `catalog_version` is said to change whenever any entry's definition, or whether a fresh
    install enables it, changes ([PROTOCOL.md §11](PROTOCOL.md#11-replies), and the description in
    `host.describe.schema.json`). Each catalog entry now carries words for a shell, which are outside it.
    The value is what it was: this changes nothing either side may send.
- **Revised in the draft, 2026-11-19, after the review of the Gmail operations.**
  - A truncation flag is also set when redaction took the end of a stream: an unterminated
    `BEGIN ... PRIVATE KEY` block, which runs to the end, left the rest of the output out of the reply with
    the flag false, so a reader could not tell that it was not whole
    ([PROTOCOL.md §11](PROTOCOL.md#11-replies) and [§13](PROTOCOL.md#13-strings-numbers-sizes-and-output),
    and the description in `reply.schema.json`). No field or value was added; the flag is true in more
    cases.
  - The Gmail operations' child redacts each string of its document itself before the host's pass, so a
    block in one message's text or subject ends with that string and the document stays JSON; so does
    `github.read`'s, for a body that is JSON and in one of whose strings a block begins: a block a
    string does not end goes on into the strings after it, keys and values alike, up to its end, each
    key it changes numbered so that no two are alike, and only the strings that change are written
    again (any other body goes as it came). In `gmail.read`'s document, a block that takes the end
    of the text sets `text_truncated`, and one that begins in another field and does not end there
    takes the text up to the first end of a block, or the whole text, so a key split between a
    subject and the text is not returned. Editorial: §11
    says that it is the child, not the host, that leaves out what does not fit its documents.
- First accepted by: no host release yet. Lucille: not yet.
