"""The WhatsApp operations' child: read WhatsApp's messages from the Mac app's own database, in a
folder the user added.

WhatsApp has no interface a program may use to read a person's own chats. Its Mac app keeps them in
one SQLite database, ``ChatStorage.sqlite``, in its shared container
(``~/Library/Group Containers/group.net.whatsapp.WhatsApp.shared``). This child reads a private
copy of that file and nothing else: it never contacts WhatsApp, never adds a linked device, never
sends, and never writes the app's files. What it can read is what the Mac app has on disk.

Where the database is, is the user's choice, not the catalog's: the folder is a root the user added
like any other (``roots add``; the app's folder picker), and every operation takes it as ``root``.
The catalog runs the child in that folder (it walks the root: no ``path``) as ``<the host's
interpreter> -I -B -W ignore -X utf8 -m lucille_host.whatsapp -- <operation> <args as JSON>``. No
folder of the user's is named by this release, and no permission beyond the folder's is asked for:
decisions/0002 rules out Full Disk Access, and this child needs none.

What it does, in order, each refusal writing one fixed line on standard error that holds no value
and nothing the database holds:

0. It reads its arguments by position and checks the args again against the catalog's schema;
   anything malformed, or any exception it does not raise on purpose, is :data:`INTERNAL_LINE`
   and exit 6.
1. It opens :data:`DATABASE` in its working folder, and the database's write-ahead log beside it
   when there is one, with ``O_NOFOLLOW``: a link is refused, and so is anything that is not a
   regular file (exit 2 when there is no database, or it is not a file). Past :data:`SIZE_CAP` it
   exits 5.
2. It copies both, from the descriptors it opened, into a private temporary folder (mode 0700),
   and compares each file's size and modification time before and after. The app writes the log
   as it runs, and a copy taken while it wrote may be torn, so a copy that changed is taken again,
   at most :data:`COPY_TRIES` times (exit 5 after that). The shared-memory index (``-shm``) is not
   copied: SQLite builds it again from the log.
3. It opens the copy, which is its own, with ``PRAGMA query_only``: no statement can write, and
   only the copy could be written. Opening a database whose log is present lets SQLite fold the log
   into the copy as it would its own; nothing of that reaches the app's files. The copy is removed
   before the child exits, whatever happened.
4. It checks that the tables and columns it reads are there (:data:`NEEDED`); a database in a
   form this release does not read is exit 3, and so is a chat ``whatsapp.read`` names that is not
   there. WhatsApp changes its database without notice; a release that reads a new form is a new
   release.
5. It writes one JSON document on standard output on success. Every string has the host's own
   redaction applied to it alone, so that no private-key block runs past its string, then each is
   cut to its limit, and the document is made to fit :data:`DOCUMENT_CAP` as rule
   ``stream-size`` measures it, by dropping messages or chats from its end (``truncated``).
   Descriptors 1 and 2 point at the null device from its start, and it ends with ``os._exit``.

What Lucille gets: chats by name and number (the database's own row number), never the phone
number or WhatsApp id behind a chat or a sender; messages' dates, whether you sent them, the name
WhatsApp shows for a group's sender, and their text, cut to :data:`TEXT_CAP`. Media, documents and
voice notes are never read: a message of that kind comes with its kind and no content.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, NoReturn

from lucille_host import nesting, proxy
from lucille_host._output import PRIVATE_KEY_MARK, redact_to_end

__all__ = [
    "DATABASE",
    "INTERNAL_LINE",
    "NEEDED",
    "OPERATIONS",
    "Reply",
    "main",
    "run",
]

OPERATIONS: Final = ("whatsapp.chats", "whatsapp.search", "whatsapp.read")
DATABASE: Final = "ChatStorage.sqlite"
WAL_SUFFIX: Final = "-wal"

# The largest database (and, apart, the largest log) this child copies.
SIZE_CAP: Final = 4 * 1024 * 1024 * 1024
COPY_TRIES: Final = 3
COPY_CHUNK: Final = 1024 * 1024
TEXT_CAP: Final = 4 * 1024
NAME_CAP: Final = 256
# The most of rule stream-size's 64 KiB a document may take (spec/PROTOCOL.md section 13).
DOCUMENT_CAP: Final = 60 * 1024

CHATS_DEFAULT: Final = 50
SEARCH_DEFAULT: Final = 20
READ_DEFAULT: Final = 50

# Core Data's epoch, 2001-01-01T00:00:00Z, in Unix seconds: the database's dates count from it.
APPLE_EPOCH: Final = 978307200

# The tables and columns read: a database without any of them is not one this release reads.
NEEDED: Final = {
    "ZWACHATSESSION": (
        "Z_PK",
        "ZCONTACTJID",
        "ZPARTNERNAME",
        "ZLASTMESSAGEDATE",
        "ZSESSIONTYPE",
    ),
    "ZWAMESSAGE": ("Z_PK", "ZCHATSESSION", "ZISFROMME", "ZMESSAGEDATE", "ZTEXT"),
}
# Read when the database has them, and left out when it has not.
OPTIONAL: Final = {
    "ZWACHATSESSION": ("ZUNREADCOUNT", "ZARCHIVED"),
    "ZWAMESSAGE": ("ZMESSAGETYPE", "ZGROUPMEMBER", "ZPUSHNAME"),
    "ZWAGROUPMEMBER": ("Z_PK", "ZCONTACTNAME"),
}
# A chat that is not a conversation: WhatsApp's status updates.
STATUS_JID: Final = "status@broadcast"
# ZSESSIONTYPE: 1 is a group; 0 a person; anything else is said as "other".
_KINDS: Final = {0: "direct", 1: "group"}
# ZMESSAGETYPE: 0 is text. The others are named, and their content never read.
_MESSAGE_KINDS: Final = {
    0: "text",
    1: "image",
    2: "video",
    3: "voice",
    4: "contact",
    5: "location",
    7: "link",
    8: "document",
    15: "sticker",
}

OK: Final = 0
ABSENT: Final = 2
REFUSED: Final = 3
CAP: Final = 5
INTERNAL: Final = 6

_LINE: Final = "lucille-host whatsapp: "
INTERNAL_LINE: Final = _LINE + "internal error"
_LINES: Final = {
    "absent": f"no {DATABASE} in this folder, or it is not a file",
    "form": "WhatsApp's database is in a form this release does not read",
    "chat": "no such chat",
    "message": "no such message in that chat",
    "size": "the database is larger than this release copies",
    "moving": "WhatsApp kept writing its database while it was copied; try again",
    "internal": "internal error",
}
_SURROGATE: Final = re.compile("[\ud800-\udfff]")


class _Stop(Exception):
    """A fixed refusal: its exit code and the key of its line."""

    def __init__(self, code: int, key: str) -> None:
        super().__init__(key)
        self.code = code
        self.line = _LINE + _LINES[key]


@dataclass(frozen=True)
class Reply:
    code: int
    stdout: bytes
    stderr: bytes


# --- arguments --------------------------------------------------------------------------------


def _arguments(argv: Sequence[str]) -> tuple[str, dict[str, Any]]:
    """(operation, args), by position. Anything else is internal."""
    if len(argv) != 3 or argv[0] != "--":
        raise _Stop(INTERNAL, "internal")
    operation, text = argv[1], argv[2]
    from lucille_host import ops

    if operation not in OPERATIONS or nesting.json_deeper(text):
        raise _Stop(INTERNAL, "internal")
    try:
        args = json.loads(text)
    except (ValueError, RecursionError):
        raise _Stop(INTERNAL, "internal") from None
    if not ops.args_valid(ops.OPERATIONS[operation], args):
        raise _Stop(INTERNAL, "internal")
    return operation, args


# --- the snapshot -----------------------------------------------------------------------------


def _open(name: str, *, needed: bool) -> int | None:
    """A read-only descriptor on ``name`` in the working folder, never through a link; None when
    it is not there and not ``needed``."""
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    try:
        fd = os.open(name, flags)
    except FileNotFoundError:
        if needed:
            raise _Stop(ABSENT, "absent") from None
        return None
    except OSError:
        # ELOOP for a link, EACCES, and anything else that is not a file this child may read.
        raise _Stop(ABSENT, "absent") from None
    info = os.fstat(fd)
    if not stat.S_ISREG(info.st_mode):
        os.close(fd)
        raise _Stop(ABSENT, "absent")
    if info.st_size > SIZE_CAP:
        os.close(fd)
        raise _Stop(CAP, "size")
    return fd


def _mark(fd: int) -> tuple[int, int]:
    info = os.fstat(fd)
    return info.st_size, info.st_mtime_ns


def _copy(fd: int, dest: str) -> None:
    os.lseek(fd, 0, os.SEEK_SET)
    out = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        copied = 0
        while chunk := os.read(fd, COPY_CHUNK):
            copied += len(chunk)
            if copied > SIZE_CAP:
                raise _Stop(CAP, "size")
            proxy.write_all(out, chunk)
    finally:
        os.close(out)


def snapshot(folder: str) -> str:
    """Copy the database, and its log when there is one, from the working folder into
    ``folder``; the copy's path. A copy during which either file changed is taken again."""
    copy = os.path.join(folder, "c.sqlite")
    for _ in range(COPY_TRIES):
        for leftover in (copy, copy + WAL_SUFFIX):
            if os.path.lexists(leftover):
                os.unlink(leftover)
        database = _open(DATABASE, needed=True)
        assert database is not None
        log = _open(DATABASE + WAL_SUFFIX, needed=False)
        try:
            before = (_mark(database), None if log is None else _mark(log))
            if log is not None:
                _copy(log, copy + WAL_SUFFIX)
            _copy(database, copy)
            after = (_mark(database), None if log is None else _mark(log))
        finally:
            os.close(database)
            if log is not None:
                os.close(log)
        if before == after:
            return copy
    raise _Stop(CAP, "moving")


# --- reading ----------------------------------------------------------------------------------


def _columns(db: sqlite3.Connection, table: str) -> set[str]:
    rows = db.execute("SELECT name FROM pragma_table_info(?)", (table,)).fetchall()
    return {row[0] for row in rows}


@dataclass(frozen=True)
class _Form:
    """Which optional columns this database has."""

    chats: frozenset[str]
    messages: frozenset[str]
    members: bool


def _form(db: sqlite3.Connection) -> _Form:
    found = {table: _columns(db, table) for table in (*NEEDED, "ZWAGROUPMEMBER")}
    for table, columns in NEEDED.items():
        if not set(columns) <= found[table]:
            raise _Stop(REFUSED, "form")
    return _Form(
        chats=frozenset(found["ZWACHATSESSION"] & set(OPTIONAL["ZWACHATSESSION"])),
        messages=frozenset(found["ZWAMESSAGE"] & set(OPTIONAL["ZWAMESSAGE"])),
        members=set(OPTIONAL["ZWAGROUPMEMBER"]) <= found["ZWAGROUPMEMBER"],
    )


def _connect(path: str) -> sqlite3.Connection:
    try:
        db = sqlite3.connect(path, isolation_level=None)
        db.execute("PRAGMA query_only = 1")
        db.execute("PRAGMA trusted_schema = 0")
        # A database this child cannot read as SQLite at all is not in a form it reads.
        db.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except sqlite3.DatabaseError:
        raise _Stop(REFUSED, "form") from None
    return db


def _date(value: Any) -> str | None:
    if not isinstance(value, (int, float)):
        return None
    try:
        moment = datetime.datetime.fromtimestamp(APPLE_EPOCH + value, tz=datetime.UTC)
    except (OverflowError, OSError, ValueError):
        return None
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _apple(day: str) -> float:
    """Seconds since Core Data's epoch at the start of ``day`` (YYYY-MM-DD), UTC."""
    moment = datetime.datetime.strptime(day, "%Y-%m-%d").replace(tzinfo=datetime.UTC)
    return moment.timestamp() - APPLE_EPOCH


def _chat_kind(value: Any) -> str:
    return _KINDS.get(value, "other") if isinstance(value, int) else "other"


def _like(text: str) -> str:
    """``text`` as a LIKE pattern that matches it anywhere, its wildcards escaped with ``\\``."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _chats(db: sqlite3.Connection, form: _Form, args: Mapping[str, Any]) -> dict[str, Any]:
    unread = "ZUNREADCOUNT" if "ZUNREADCOUNT" in form.chats else "NULL"
    archived = "ZARCHIVED" if "ZARCHIVED" in form.chats else "NULL"
    where = ["(ZCONTACTJID IS NULL OR ZCONTACTJID <> ?)"]
    params: list[Any] = [STATUS_JID]
    if "query" in args:
        where.append("ZPARTNERNAME LIKE ? ESCAPE '\\'")
        params.append(_like(args["query"]))
    condition = " AND ".join(where)
    total = db.execute(f"SELECT count(*) FROM ZWACHATSESSION WHERE {condition}", params).fetchone()
    rows = db.execute(
        f"SELECT Z_PK, ZPARTNERNAME, ZSESSIONTYPE, ZLASTMESSAGEDATE, {unread}, {archived} "
        f"FROM ZWACHATSESSION WHERE {condition} "
        "ORDER BY ZLASTMESSAGEDATE IS NULL, ZLASTMESSAGEDATE DESC, Z_PK DESC LIMIT ?",
        [*params, args.get("limit", CHATS_DEFAULT)],
    ).fetchall()
    chats = []
    for pk, name, kind, last, unread_count, is_archived in rows:
        chat: dict[str, Any] = {
            "id": pk,
            "name": name if isinstance(name, str) else "",
            "kind": _chat_kind(kind),
            "last_message_at": _date(last),
        }
        if isinstance(unread_count, int):
            chat["unread"] = max(unread_count, 0)
        if isinstance(is_archived, int):
            chat["archived"] = bool(is_archived)
        chats.append(chat)
    return {"total": total[0], "chats": chats, "truncated": len(chats) < total[0]}


def _message_select(form: _Form) -> tuple[str, str]:
    """The columns and joins a message is read with: (select list, from clause)."""
    kind = "m.ZMESSAGETYPE" if "ZMESSAGETYPE" in form.messages else "0"
    push = "m.ZPUSHNAME" if "ZPUSHNAME" in form.messages else "NULL"
    if form.members and "ZGROUPMEMBER" in form.messages:
        member, join = "g.ZCONTACTNAME", "LEFT JOIN ZWAGROUPMEMBER g ON g.Z_PK = m.ZGROUPMEMBER"
    else:
        member, join = "NULL", ""
    columns = (
        "m.Z_PK, m.ZCHATSESSION, c.ZPARTNERNAME, c.ZSESSIONTYPE, m.ZMESSAGEDATE, m.ZISFROMME, "
        f"m.ZTEXT, {kind}, {member}, {push}"
    )
    source = f"ZWAMESSAGE m JOIN ZWACHATSESSION c ON c.Z_PK = m.ZCHATSESSION {join}"
    return columns, source


def _message(row: Sequence[Any], *, with_chat: bool) -> dict[str, Any]:
    pk, chat, chat_name, chat_kind, when, from_me, text, kind, member, push = row
    message: dict[str, Any] = {"id": pk}
    if with_chat:
        message["chat"] = chat
        message["chat_name"] = chat_name if isinstance(chat_name, str) else ""
    message["date"] = _date(when)
    message["from_me"] = bool(from_me)
    if not from_me and _chat_kind(chat_kind) == "group":
        sender = member if isinstance(member, str) and member else push
        message["sender"] = sender if isinstance(sender, str) and sender else None
    kind_name = _MESSAGE_KINDS.get(kind, "other") if isinstance(kind, int) else "other"
    message["kind"] = kind_name
    # The text is read for a text message only: of any other kind, it may be a caption, a file
    # name or a link's preview, and the kind says enough.
    if kind_name in ("text", "link") and isinstance(text, str):
        message["text"] = text
    return message


def _search(db: sqlite3.Connection, form: _Form, args: Mapping[str, Any]) -> dict[str, Any]:
    columns, source = _message_select(form)
    where = ["m.ZTEXT LIKE ? ESCAPE '\\'", "(c.ZCONTACTJID IS NULL OR c.ZCONTACTJID <> ?)"]
    params: list[Any] = [_like(args["query"]), STATUS_JID]
    if "chat" in args:
        where.append("m.ZCHATSESSION = ?")
        params.append(args["chat"])
    if "since" in args:
        where.append("m.ZMESSAGEDATE >= ?")
        params.append(_apple(args["since"]))
    if "before" in args:
        where.append("m.ZMESSAGEDATE < ?")
        params.append(_apple(args["before"]))
    condition = " AND ".join(where)
    total = db.execute(
        "SELECT count(*) FROM ZWAMESSAGE m JOIN ZWACHATSESSION c ON c.Z_PK = m.ZCHATSESSION "
        f"WHERE {condition}",
        params,
    ).fetchone()
    rows = db.execute(
        f"SELECT {columns} FROM {source} WHERE {condition} "
        "ORDER BY m.ZMESSAGEDATE DESC, m.Z_PK DESC LIMIT ?",
        [*params, args.get("limit", SEARCH_DEFAULT)],
    ).fetchall()
    messages = [_message(row, with_chat=True) for row in rows]
    return {"total": total[0], "messages": messages, "truncated": len(messages) < total[0]}


def _read(db: sqlite3.Connection, form: _Form, args: Mapping[str, Any]) -> dict[str, Any]:
    chat = db.execute(
        "SELECT Z_PK, ZPARTNERNAME, ZSESSIONTYPE FROM ZWACHATSESSION WHERE Z_PK = ? "
        "AND (ZCONTACTJID IS NULL OR ZCONTACTJID <> ?)",
        (args["chat"], STATUS_JID),
    ).fetchone()
    if chat is None:
        raise _Stop(REFUSED, "chat")
    columns, source = _message_select(form)
    where = ["m.ZCHATSESSION = ?"]
    params: list[Any] = [args["chat"]]
    if "before_id" in args:
        mark = db.execute(
            "SELECT ZMESSAGEDATE FROM ZWAMESSAGE WHERE Z_PK = ? AND ZCHATSESSION = ?",
            (args["before_id"], args["chat"]),
        ).fetchone()
        if mark is None:
            raise _Stop(REFUSED, "message")
        where.append("(m.ZMESSAGEDATE < ? OR (m.ZMESSAGEDATE IS ? AND m.Z_PK < ?))")
        params.extend([mark[0], mark[0], args["before_id"]])
    limit = args.get("limit", READ_DEFAULT)
    rows = db.execute(
        f"SELECT {columns} FROM {source} WHERE {' AND '.join(where)} "
        "ORDER BY m.ZMESSAGEDATE DESC, m.Z_PK DESC LIMIT ?",
        [*params, limit + 1],
    ).fetchall()
    more = len(rows) > limit
    messages = [_message(row, with_chat=False) for row in reversed(rows[:limit])]
    return {
        "chat": {
            "id": chat[0],
            "name": chat[1] if isinstance(chat[1], str) else "",
            "kind": _chat_kind(chat[2]),
        },
        "more_before": more,
        "messages": messages,
        "truncated": False,
    }


def _operate(path: str, operation: str, args: Mapping[str, Any]) -> dict[str, Any]:
    db = _connect(path)
    try:
        try:
            form = _form(db)
            if operation == "whatsapp.chats":
                return _chats(db, form, args)
            if operation == "whatsapp.search":
                return _search(db, form, args)
            return _read(db, form, args)
        except sqlite3.DatabaseError:
            raise _Stop(REFUSED, "form") from None
    finally:
        db.close()


# --- the document -----------------------------------------------------------------------------


def _clean(value: Any) -> Any:
    """Every string redacted alone and cut to its limit; a message whose text was cut, or lost its
    end to an unended private-key block, says ``text_truncated``."""
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if not isinstance(value, dict):
        return value
    out: dict[str, Any] = {}
    for key, item in value.items():
        if not isinstance(item, str):
            out[key] = _clean(item)
            continue
        text, to_end = redact_to_end(_SURROGATE.sub("�", item))
        if to_end and not text.endswith(PRIVATE_KEY_MARK):
            text += PRIVATE_KEY_MARK
        cut = False
        most = TEXT_CAP if key == "text" else NAME_CAP
        raw = text.encode("utf-8")
        if len(raw) > most:
            text, cut = raw[:most].decode("utf-8", "ignore"), True
        out[key] = text
        if key == "text" and (cut or to_end):
            out["text_truncated"] = True
    return out


def _stream_size(stdout: str) -> int:
    """Rule ``stream-size`` of a standard output the host reads as ``stdout``: its JSON string,
    quotes included, every non-ASCII character escaped (``envelope.size``)."""
    return len(json.dumps(stdout, ensure_ascii=True, separators=(",", ":")))


def _encoded(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _fit(document: dict[str, Any], *, oldest_first: bool) -> str:
    """The document as JSON whose stream size is at most :data:`DOCUMENT_CAP`: past it, messages
    or chats are dropped, the oldest first, and ``truncated`` is set (a read's ``more_before`` too,
    since older messages are then left out). One item at its limits takes
    at most 23 KiB of the stream, so a document always fits once it holds one."""
    out = _encoded(document)
    key = "messages" if "messages" in document else "chats"
    while _stream_size(out) > DOCUMENT_CAP:
        items = document[key]
        if not items:
            raise _Stop(INTERNAL, "internal")
        items.pop(0 if oldest_first else -1)
        document["truncated"] = True
        if "more_before" in document:
            document["more_before"] = True
        out = _encoded(document)
    return out


def bounded(document: dict[str, Any], operation: str) -> bytes:
    """What the child writes for ``document``: cleaned, then fit to the stream."""
    cleaned = _clean(document)
    # whatsapp.read lists a chat's messages oldest first, so its oldest go first; the others list
    # their newest first, so their last are the oldest.
    return _fit(cleaned, oldest_first=operation == "whatsapp.read").encode("utf-8")


# --- the child --------------------------------------------------------------------------------


def main(argv: Sequence[str], *, temporary: Callable[[], str] | None = None) -> Reply:
    """What the child writes for ``argv``, reading the database in the working folder; where its
    private copy goes can be given (tests)."""
    folder: str | None = None
    try:
        operation, args = _arguments(argv)
        folder = (temporary or _temporary)()
        document = _operate(snapshot(folder), operation, args)
        return Reply(OK, bounded(document, operation), b"")
    except _Stop as stop:
        return Reply(stop.code, b"", (stop.line + "\n").encode("utf-8"))
    finally:
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)


def _temporary() -> str:
    return tempfile.mkdtemp(prefix="lucille-host-whatsapp-")


def run() -> NoReturn:
    """The child's entry point: streams set aside, a top-level handler, one write of each stream,
    ``os._exit``."""
    try:
        out, err = proxy.set_aside_streams()
    except OSError:
        os._exit(INTERNAL)
    try:
        reply = main(sys.argv[1:])
    except BaseException:  # noqa: BLE001 - its text could hold what the database holds
        reply = Reply(INTERNAL, b"", (INTERNAL_LINE + "\n").encode("ascii"))
    proxy.write_all(out, reply.stdout)
    proxy.write_all(err, reply.stderr)
    os._exit(reply.code)


if __name__ == "__main__":
    run()
