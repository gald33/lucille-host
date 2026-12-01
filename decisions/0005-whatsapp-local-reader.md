# 0005: Reading WhatsApp from the Mac app's own database (draft)

**Status: the three operations, `whatsapp.chats`, `whatsapp.search` and `whatsapp.read`, built and
tested against a stand-in database; not yet run against a real WhatsApp database on a Mac.** The
operator asked for it on 2026-12-01 ("can Capsule include a local WhatsApp reader, logged as me").

## Why

WhatsApp gives a person no interface a program may use to read their own chats. The WhatsApp Business
API is for businesses' numbers, not a person's. What a person's Mac does have is the WhatsApp app's own
database: one SQLite file, `ChatStorage.sqlite`, in the app's shared container,
`~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared`.

## What was decided

- **Read the app's database; never act as a WhatsApp client.** The other way to read one's own chats is
  to sign in as a linked device with an unofficial client library (the multi-device protocol, as
  whatsmeow or Baileys speak it). That would hold a session key able to act as the user, would be able to
  send, and breaks WhatsApp's terms, for which Meta bans accounts. Reading the file the app already
  wrote holds no key, can send nothing, contacts no server, and can be done only on a computer the user
  is signed in to. What it reads is what the app has synced, no more.
- **The folder is a root the user adds.** No path is in the catalog. The user adds the app's container
  as a folder, like any other (`roots add`, or Capsule's folder picker), and each operation takes it as
  `root`; the host runs the child in that folder. So no permission beyond the folder's own is asked for,
  and decisions/0002's rule "No Full Disk Access, ever" holds.
- **A private copy, read only, in the host's own folder.** The child opens the database and its
  write-ahead log with `O_NOFOLLOW`, copies both from those descriptors into a folder of the host's
  state folder (`whatsapp-copy`, never `/tmp`), and copies again while either changed during the
  copy. A child killed on its timeout or by `kill` never reaches its own clean-up, so the host empties
  that folder once each such child has ended (the catalog entry's `scratch`, `jobs._clear_scratch`),
  and the next child empties it too before it copies (Reed's review of #141 reproduced a 199 MB copy
  left in `/tmp` after a SIGKILL). A copy of the database file alone would miss what is still in the log, and a copy taken while
  the app writes can be torn. It opens the copy, never the app's file, with `PRAGMA query_only`, and
  removes it before it exits. It does not copy `-shm`: SQLite builds it again from the log, and a
  stale one copied beside a newer log is what can make a reader fail.
- **No ids, no media.** A document names chats and messages by their row numbers and their names, never
  by the phone number or WhatsApp id behind them: no such column is selected. A name the app shows,
  or a message's text, may still hold a number. Only a text or link message's text is read; a photo, a voice note,
  a document, a sticker or a location comes with its kind alone, not even its caption.
- **Off by default, and a file's contents.** Each entry says it sends a file's contents
  (`sends_file_content`), so a shell asks the user to acknowledge that before it turns one on.

## Open

- **macOS's prompt.** macOS 15 guards other apps' containers with an "access data from other apps"
  prompt. Whether Capsule's folder picker grant reaches the child, and whether the prompt names
  Capsule or the embedded runtime (decisions/0002 §12, "Who macOS holds responsible"), is not yet tested
  on a Mac, for the app and for the command line alike. The first Mac run decides what the user is told.
- **The database's form.** It is WhatsApp's, undocumented, and changes without notice. The child reads
  the tables and columns in `whatsapp.NEEDED`, uses those in `OPTIONAL` when present, and exits 3 on a
  form it does not read. A change that keeps the names and changes their meaning is not caught.
- **Other people's words.** Most of what these operations return was written by someone else, who did
  not agree to its going to Lucille (PRIVACY.md, THREAT_MODEL.md). Whether Lucille should keep any of it
  beyond the answer it was asked for is Lucille's decision, not this program's.
- **Capsule's panel.** Capsule has no WhatsApp panel yet: the folder is added from Folders, and the
  three switches are in What Lucille may do.
