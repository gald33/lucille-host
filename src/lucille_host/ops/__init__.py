"""The closed set of operations this release of the host can run.

:data:`OPERATIONS` is the complete list. Lucille can ask the host to run an operation only if it is
named here; nothing Lucille sends can add an entry. The host never runs a command line or code it
was sent, with one exception: ``shell.run``, an entry that exists only in a hosted sandbox
(:attr:`Operation.hosted_only`, ``hosted.py``, decisions/0006). The ``browser.``
entries exist only there too (decisions/0007). Each entry is a reviewed catalog
definition: an argv template per OS whose first element is an absolute executable, the operation's
parameter schema, and its time limit. A new operation means a new public release. The local
policy file can only enable entries and map folder aliases to paths.

The parameter schema of each entry is the operation's ``args`` schema in ``spec/PROTOCOL.md``
(section 10), with ``$ref`` resolved and descriptions left out; ``tests/test_catalog.py`` holds the
two equal. :func:`args_valid` checks a request's ``args`` against that schema by interpreting it,
so the check and the schema cannot drift apart. The interpreter knows only the keywords these
schemas use, and refuses at import any schema that uses another.

An argv template is a tuple of literal strings and placeholders. A placeholder is an element that
is exactly ``{name}`` for an argument ``name``; it is replaced by that argument's value as one
whole argv element, never spliced into a string. A string argument comes after ``--``. An integer
argument may come before it: it is rendered with ``str()`` from an integer the schema bounds below
by 1, so it cannot begin with ``-``. (``host.sleep`` needs that: macOS's ``/bin/sleep`` takes no
``--``.) A boolean argument picks one of two flags: an element ``{name?--on:--off}`` is replaced by
``--on`` when the argument is true and by ``--off`` when it is false. Both are literal flags of the
catalog's, never a request's text, and the element comes before ``--``.

Three elements of a template are filled by the host, never from a request (decisions/0003,
"First use"): :data:`HOST_PYTHON`, the interpreter the host runs on; :data:`HOST_STATE`, the
profile's state folder; and :data:`HOST_PROFILE`, the profile's name. An entry whose program is
:data:`HOST_PYTHON` runs only where the host knows its interpreter: ``run`` does, and a program
that embeds the host (``library.py``) does not, so there it is unavailable. An entry may also
name, per OS, variables of the host's own environment that its child gets beside
:data:`CHILD_ENV` (:attr:`Operation.env_copy`).

An entry that runs a child may name a form its standard output is read in other than text
(:attr:`Operation.output`): ``files.search``'s is ``ripgrep_json``, ripgrep's ``--json``
messages, which the host reads after the child exits and turns into a document of its own
(``_ripgrep.py``). Any other entry's output is text, decoded, redacted and capped.

Each entry's :attr:`Operation.definition_hash` covers everything that decides what the entry does
when it is enabled. The local policy stores it beside each enabled entry, and an upgrade that
changes an enabled entry disables it until the user enables it again.

An entry is one of three kinds: an argv template (it runs a child), :class:`InProcess` (it calls a
reviewed module-level function in the host's own process), or neither (``host.describe``, whose
reply the host builds itself). An in-process entry is for an operation whose inputs cannot go in an
argv, such as a token held by the process that embeds the host. Its definition hash covers the
function's module and qualified name, and the name and SHA-256 of each source file the entry names
as on its path, its own module's among them, read when the entry is defined. A release that
changes any of those files turns an enabled entry off, as a changed argv does. What the hash does
NOT cover is any code the entry does not name: a module it imports and leaves out of ``files``, an
installed library and its version, ``lucille_host`` itself, the interpreter. Naming every file on
the path is the review's job; the host checks only that the function's own module is among them.
That gap is accepted only while no entry uses this kind: the first entry that does must close it
for its own code, by folding the versions of the libraries it calls into the hash (which needs
``importlib.metadata`` on the runtime's import allowlist, a reviewed change) or by a test that
every project-local import of its module is in its ``files``.

The function gets a :class:`Call` (read-only arguments, its time limit and deadline, and a ``stop``
it should poll) and returns a :class:`Result`; it raises :class:`TimedOut` when it ran past its
deadline and :class:`Stopped` when ``stop`` said so. The host runs it on a thread of its own and
bounds it whether or not it polls (``jobs._call_in_process``): past its deadline, or once killed or
abandoned, it gets a short grace to return, and then the host replies without it. A thread cannot
be killed, so a function that ignores ``stop`` runs on after that reply, and what it does then
still happens; while it does, no other call of that entry starts. No in-process entry takes a
folder alias.

Each entry also carries what a shell shows of it (:class:`About`, ``spec/CLI.md`` section 8): a few
plain words for what it does, what Lucille gets when it runs, whether a reply can carry the
contents of a file, and whether it is meant for testing. The words, and whether it is meant for
testing, describe the entry and decide none of it, so they are outside the hash and outside
:data:`CATALOG_VERSION`: a release that only changes them turns no operation off. Whether a reply
can carry file contents is what a shell asks the user to acknowledge, so it is in the hash when
it is true.
"""

from __future__ import annotations

import datetime
import functools
import hashlib
import json
import os
import re
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Final

from lucille_host import hosted
from lucille_host._exec import CHILD_ENV

__all__ = [
    "CATALOG_VERSION",
    "ARGS_JSON",
    "HOST_FILLED",
    "HOST_PROFILE",
    "HOST_PYTHON",
    "HOST_STATE",
    "About",
    "Call",
    "DEFAULT_TIMEOUT_S",
    "InProcess",
    "MAX_TIMEOUT_S",
    "OPERATIONS",
    "OS_FAMILIES",
    "OUTPUTS",
    "Operation",
    "Result",
    "Stopped",
    "TimedOut",
    "ARGS_RULES",
    "GMAIL_ID_MAX",
    "args_json",
    "args_valid",
    "catalog_version",
    "host_interpreter",
]

# The operating systems this release runs on, by the names host.describe reports.
OS_FAMILIES: Final = ("linux", "macos")

# The forms of a child's standard output the host reads beside text (:attr:`Operation.output`).
OUTPUTS: Final = ("ripgrep_json",)

# A child's time limit: this by default, and never more than MAX_TIMEOUT_S.
DEFAULT_TIMEOUT_S: Final = 30
MAX_TIMEOUT_S: Final = 300

# The schema keywords args_valid interprets. A schema using any other keyword is refused at import.
_OBJECT_KEYWORDS = frozenset({"type", "additionalProperties", "required", "properties"})
_VALUE_KEYWORDS = frozenset({"type", "minimum", "maximum", "minLength", "maxLength", "pattern"})

_PLACEHOLDER = re.compile(r"\{([a-z_][a-z0-9_]*)\}", re.ASCII)
# A boolean argument's choice between two of the catalog's own flags: {name?--on:--off}.
_CHOICE = re.compile(r"\{([a-z_][a-z0-9_]*)\?(--[a-z][a-z0-9-]*):(--[a-z][a-z0-9-]*)\}", re.ASCII)

# Template elements the host fills itself, never from a request: the interpreter it runs on, the
# profile's state folder and the profile's name. The template holds these markers, which are what
# the definition hash covers, not the values, which differ from one computer to another.
HOST_PYTHON: Final = "{@python}"
HOST_STATE: Final = "{@state}"
HOST_PROFILE: Final = "{@profile}"
HOST_FILLED: Final = frozenset({HOST_PYTHON, HOST_STATE, HOST_PROFILE})
# The one template element filled from the request as a whole: its ``args``, which passed the
# schema and the entry's rule, written as compact JSON with sorted keys, in ASCII
# (decisions/0003, "Second use"). It always follows "--".
ARGS_JSON: Final = "{@args}"


def host_interpreter() -> str | None:
    """The interpreter this process runs on, as ``sys.executable`` gives it (never resolved
    through links: a virtual environment's interpreter keeps the environment), or None when it is
    not an absolute path to a file."""
    executable = sys.executable
    if not executable or not os.path.isabs(executable) or not os.path.isfile(executable):
        return None
    return executable


@dataclass(frozen=True)
class About:
    """What a shell shows of a catalog entry (``spec/CLI.md`` section 8)."""

    # A few plain words for what it does, at most 60 characters.
    summary: str
    # What Lucille gets when it runs, at most 300 characters.
    sends: str
    # Whether a reply can carry the contents of a file. A shell asks the user to acknowledge it
    # before it enables the entry. In the definition hash when true.
    sends_file_content: bool = False
    # Whether it is meant for testing; a shell may hide it.
    diagnostic: bool = False


@dataclass(frozen=True)
class Call:
    """What an in-process operation's function is given."""

    # The request's arguments, already checked against the entry's schema. Read-only.
    args: Mapping[str, Any]
    # The time limit in seconds, and when it runs out, by time.monotonic().
    timeout_s: int
    deadline: float
    # True once the user kills the operation or its room is abandoned: the function stops and
    # raises Stopped.
    stop: Callable[[], bool]


@dataclass(frozen=True)
class Result:
    """What an in-process operation returns: as a child's exit code and streams."""

    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""


class TimedOut(Exception):  # noqa: N818 - the name is the outcome it reports
    """Raised by an in-process function that ran past its deadline: the reply is failed timeout."""


class Stopped(Exception):  # noqa: N818 - the name is the outcome it reports
    """Raised by an in-process function that stopped because its call's ``stop`` said so."""


@dataclass(frozen=True)
class InProcess:
    """A reviewed function the host calls in its own process, and the source files of its code path.

    ``function`` is a module-level function, so its module and qualified name pin it. ``files`` are
    the source files its code runs through, its own module's among them (a module gives its own as
    ``Path(__file__)``). Each is read and hashed here, when the entry is defined, so the hash
    describes the code the process loaded; the hash holds each file's name and digest, never where
    it is, so it is the same on every computer. Which files are on the path is the review's to
    check. The host checks that one file's path ends with the function's dotted module path
    (``a/b/c.py`` or ``a/b/c/__init__.py`` for ``a.b.c``); it cannot see the module's file itself
    without the reflection the runtime does not use."""

    function: Callable[[Call], Result]
    files: tuple[Path, ...]
    # The function's "module:qualname", and each file's name with the SHA-256 of its bytes.
    name: str = field(init=False)
    sources: tuple[tuple[str, str], ...] = field(init=False)

    def __post_init__(self) -> None:
        module = getattr(self.function, "__module__", None)
        qualname = getattr(self.function, "__qualname__", None)
        if not isinstance(module, str) or not isinstance(qualname, str):
            raise ValueError("an in-process operation is a named module-level function")
        if not qualname.isidentifier():
            raise ValueError("an in-process operation is a named module-level function")
        parts = module.split(".")
        endings = ((*parts[:-1], parts[-1] + ".py"), (*parts, "__init__.py"))
        if not any(
            path.parts[-len(ending) :] == ending for path in self.files for ending in endings
        ):
            raise ValueError(
                f"the files of {module}:{qualname} do not include its module, "
                f"{'/'.join(endings[0])}"
            )
        sources = []
        for path in self.files:
            try:
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
            except OSError as exc:
                raise ValueError(f"{path.name} cannot be read to hash ({exc.strerror})") from None
            sources.append((path.name, digest))
        object.__setattr__(self, "name", f"{module}:{qualname}")
        object.__setattr__(self, "sources", tuple(sorted(sources)))


@dataclass(frozen=True)
class Operation:
    """One catalog entry."""

    name: str
    # The parameter schema, as canonical JSON text (read it with params()).
    params_json: str
    # The argv template per OS family, or None for an operation that runs no process.
    argv: Mapping[str, tuple[str, ...]] | None
    # The child's time limit: timeout_s, plus the value of the argument timeout_plus_arg, if named.
    timeout_s: int
    timeout_plus_arg: str | None
    # Whether a fresh install enables it.
    default_enabled: bool
    # What a shell shows of it. Only ``sends_file_content``, when true, is in the hash.
    about: About
    # Arguments that name a file to the program. "-" is rendered "./-": most programs read
    # standard input for an operand "-", even after "--".
    file_operands: tuple[str, ...] = ()
    # Per OS family, names of variables copied from the host's own environment into the child's,
    # beside CHILD_ENV, each only when it is set there. None for none.
    env_copy: Mapping[str, tuple[str, ...]] | None = None
    # The function it calls in the host's own process, for an entry with no argv.
    in_process: InProcess | None = None
    # A rule beyond the schema that its args must hold to (:data:`ARGS_RULES`), by name, or None.
    args_rule: str | None = None
    # How the host reads its child's standard output (:data:`OUTPUTS`): None for text, decoded,
    # redacted and capped (spec/PROTOCOL.md section 13); "ripgrep_json" for ripgrep's --json
    # messages, which the host turns into files.search's document (``_ripgrep.document``).
    output: str | None = None
    # A folder of the host's own state folder, by name, that the child may write to and that the
    # host empties once the child has ended, however it ended: a child killed on its timeout or by
    # `kill` gets no chance to remove what it left there (``jobs._clear_scratch``). None for none.
    scratch: str | None = None
    # True for an entry that exists only in a hosted sandbox (``hosted.is_hosted``): anywhere else
    # it is unavailable, so a policy cannot enable it and a request for it is ``not_enabled``.
    hosted_only: bool = False

    def __post_init__(self) -> None:
        if self.hosted_only and (self.argv is None or self.in_process is not None):
            raise ValueError(f"{self.name}: a hosted-only entry runs a child")
        if self.output is not None and (self.output not in OUTPUTS or self.argv is None):
            raise ValueError(f"{self.name}: an output form is one of a child's: {OUTPUTS}")
        if self.scratch is not None and (
            self.argv is None or not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", self.scratch)
        ):
            raise ValueError(f"{self.name}: a scratch folder is a child's, and a plain name")
        if self.in_process is None:
            return
        if self.argv is not None:
            raise ValueError(f"{self.name}: an entry runs a child or calls a function, not both")
        if self.file_operands or "root" in self.params()["properties"]:
            raise ValueError(f"{self.name}: an in-process operation takes no folder")

    def params(self) -> dict[str, Any]:
        """The parameter schema, as a fresh dict."""
        value: dict[str, Any] = json.loads(self.params_json)
        return value

    @property
    def runs_child(self) -> bool:
        return self.argv is not None

    @property
    def uses_root(self) -> bool:
        """Whether the operation works inside a folder alias: it takes ``root``, and ``path`` too
        unless it works on the whole folder (:attr:`walks_root`)."""
        return "root" in self.params()["properties"]

    @property
    def walks_root(self) -> bool:
        """Whether the operation works on the whole folder ``root`` names, from its top: it takes
        ``root`` and no ``path``. Its child runs in the folder, and is given no path."""
        properties = self.params()["properties"]
        return "root" in properties and "path" not in properties

    @property
    def runs_host_python(self) -> bool:
        """Whether its program is the host's own interpreter (:data:`HOST_PYTHON`)."""
        return self.argv is not None and any(
            template[0] == HOST_PYTHON for template in self.argv.values()
        )

    def executable(self, os_family: str, interpreter: str | None = None) -> str | None:
        """The absolute executable this operation runs on that OS, or None if it runs none. For
        one whose program is the host's interpreter, that is ``interpreter``, by default this
        process's own (:func:`host_interpreter`)."""
        if self.argv is None:
            return None
        first = self.argv[os_family][0]
        if first == HOST_PYTHON:
            return interpreter if interpreter is not None else host_interpreter()
        return first

    def available(self, os_family: str, interpreter: str | None = None) -> bool:
        """Whether this computer can run it: False for a hosted-only entry outside a hosted
        sandbox; True for an operation with no process, else whether its executable is an
        executable regular file (for one whose program is the host's interpreter,
        ``interpreter``, by default this process's own)."""
        if self.hosted_only and not hosted.is_hosted():
            return False
        if self.argv is None:
            return True
        exe = self.executable(os_family, interpreter)
        if exe is None:
            return False
        return os.path.isfile(exe) and os.access(exe, os.X_OK)

    def child_env(self, os_family: str, environ: Mapping[str, str]) -> dict[str, str]:
        """The child's whole environment: :data:`CHILD_ENV`, and each name of this entry's
        :attr:`env_copy` for that OS that ``environ`` (the host's own) sets."""
        env = dict(CHILD_ENV)
        for name in (self.env_copy or {}).get(os_family, ()):
            value = environ.get(name)
            if value:
                env[name] = value
        return env

    def build_argv(
        self,
        os_family: str,
        args: Mapping[str, Any],
        host: Mapping[str, str] | None = None,
    ) -> tuple[str, ...]:
        """The argv for valid ``args`` (see :func:`args_valid`), from this OS's template. Each
        element in :data:`HOST_FILLED` is taken from ``host``, which the host builds itself, never
        from a request; one it lacks raises ``ValueError``."""
        if self.argv is None:
            raise ValueError(f"{self.name} runs no process")
        built = []
        for element in self.argv[os_family]:
            if element == ARGS_JSON:
                built.append(args_json(args))
                continue
            if element in HOST_FILLED:
                filled = (host or {}).get(element)
                if not filled:
                    raise ValueError(f"{self.name}: the host gives no value for {element}")
                built.append(filled)
                continue
            choice = _CHOICE.fullmatch(element)
            if choice is not None:
                value = args[choice.group(1)]
                if type(value) is not bool:
                    raise ValueError(f"{self.name}: {choice.group(1)} is not a boolean")
                built.append(choice.group(2) if value else choice.group(3))
                continue
            match = _PLACEHOLDER.fullmatch(element)
            if match is None:
                built.append(element)
                continue
            key = match.group(1)
            value = args[key]
            if key in self.file_operands and value == "-":
                value = "./-"
            built.append(value if isinstance(value, str) else str(value))
        return tuple(built)

    def timeout(self, args: Mapping[str, Any]) -> int:
        """The child's time limit in seconds for valid ``args``."""
        extra = int(args[self.timeout_plus_arg]) if self.timeout_plus_arg is not None else 0
        return min(self.timeout_s + extra, MAX_TIMEOUT_S)

    @property
    def definition_hash(self) -> str:
        """SHA-256 over what decides what this entry does when enabled: its name, parameter
        schema, argv templates and file operands, its time limit and the cap on it, where its
        child runs (the folder's real path, or ``/``), and the child's environment; for an
        in-process entry, its function and each source file on its code path; the form its
        child's output is read in, when it is not text (the name of the form, not the host's
        code that reads it, as for text); and, when a reply can carry the contents of a file,
        that it can. The words a shell shows are not in it."""
        return _sha256_json(self._definition())

    def _definition(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "params": self.params(),
            "argv": None if self.argv is None else {k: list(v) for k, v in self.argv.items()},
            "file_operands": list(self.file_operands),
            "timeout_s": self.timeout_s,
            "timeout_plus_arg": self.timeout_plus_arg,
            "max_timeout_s": MAX_TIMEOUT_S,
            "cwd": None if self.argv is None else ("root" if self.uses_root else "/"),
            "child_env": None if self.argv is None else dict(CHILD_ENV),
            # Written only when there are any, so that the hashes of entries that copy nothing are
            # the ones they had before the field existed.
            **(
                {"env_copy": {k: list(v) for k, v in sorted(self.env_copy.items())}}
                if self.env_copy
                else {}
            ),
            # Written only when there is one, for the same reason.
            **({"args_rule": self.args_rule} if self.args_rule else {}),
            # Written only when it is not text, for the same reason.
            **({"output": self.output} if self.output else {}),
            # Written only when there is one, for the same reason.
            **({"scratch": self.scratch} if self.scratch else {}),
            # Written only when true, for the same reason.
            **({"hosted_only": True} if self.hosted_only else {}),
            # Written only when true, so that the hashes of entries that send no file contents
            # are the ones they had before the field existed.
            **({"sends_file_content": True} if self.about.sends_file_content else {}),
            # Written only for an in-process entry, for the same reason.
            **(
                {}
                if self.in_process is None
                else {
                    "in_process": {
                        "function": self.in_process.name,
                        "sources": [list(pair) for pair in self.in_process.sources],
                    }
                }
            ),
        }


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True)


def _sha256_json(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("ascii")).hexdigest()


# The argument schemas, from spec/PROTOCOL.md section 10 (request.schema.json, $defs args.*).
_ROOT = {"type": "string", "minLength": 1, "maxLength": 32, "pattern": "^[a-z][a-z0-9_-]{0,31}$"}
_RELATIVE_PATH = {"type": "string", "minLength": 1, "maxLength": 1024, "pattern": "^[^\\u0000]*$"}
# github.read's path: GitHub's read endpoints and query keys (spec/PROTOCOL.md section 10).
_GITHUB_PATH = (
    "^/(user|user/repos|search/issues|repos/[A-Za-z0-9][A-Za-z0-9-]{0,38}/([A-Za-z0-9_-][A-Za-z"
    "0-9._-]{0,99}|\\.[A-Za-z0-9_-][A-Za-z0-9._-]{0,98}|\\.\\.[A-Za-z0-9._-]{1,98})(/issues(/[1-9]"
    "[0-9]{0,9}(/comments)?)?|/pulls(/[1-9][0-9]{0,9})?|/commits|/readme)?)(\\?(per_page=([1-9]|"
    "[1-9][0-9]|100)|page=[1-9][0-9]{0,4}|state=(open|closed|all)|sort=(created|updated|comment"
    "s|pushed|full_name)|direction=(asc|desc)|q=[A-Za-z0-9%+:._-]{1,256})(&(per_page=([1-9]|[1-"
    "9][0-9]|100)|page=[1-9][0-9]{0,4}|state=(open|closed|all)|sort=(created|updated|comments|p"
    "ushed|full_name)|direction=(asc|desc)|q=[A-Za-z0-9%+:._-]{1,256}))*)?$"
)


def _object(required: list[str], properties: dict[str, Any]) -> str:
    return _canonical(
        {
            "type": "object",
            "additionalProperties": False,
            "required": required,
            "properties": properties,
        }
    )


def _entry(
    name: str,
    params_json: str,
    argv: dict[str, tuple[str, ...]] | None,
    about: About,
    *,
    timeout_plus_arg: str | None = None,
    default_enabled: bool = False,
    file_operands: tuple[str, ...] = (),
    env_copy: dict[str, tuple[str, ...]] | None = None,
    args_rule: str | None = None,
    timeout_s: int = DEFAULT_TIMEOUT_S,
    output: str | None = None,
    scratch: str | None = None,
    hosted_only: bool = False,
) -> Operation:
    return Operation(
        name=name,
        params_json=params_json,
        argv=None if argv is None else MappingProxyType(argv),
        timeout_s=timeout_s,
        timeout_plus_arg=timeout_plus_arg,
        default_enabled=default_enabled,
        about=about,
        file_operands=file_operands,
        env_copy=None if env_copy is None else MappingProxyType(env_copy),
        args_rule=args_rule,
        output=output,
        scratch=scratch,
        hosted_only=hosted_only,
    )


# What a child that reads the keyring needs from the host's environment, per OS.
_KEYRING_ENV: Final = {"macos": ("HOME",), "linux": ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")}
_GMAIL_CREDENTIAL: Final = {
    "type": "string",
    "minLength": 1,
    "maxLength": 64,
    "pattern": "^[a-z0-9][a-z0-9._-]{0,63}$",
}
_NO_NUL: Final = "^[^\\u0000]*$"
# shell.run's program: bash with no startup file, reading its script from the request's `cmd`,
# which comes after "--" as every request string does.
_SHELL_ARGV: Final = ("/bin/bash", "--noprofile", "--norc", "-c", "--", "{cmd}")
# files.search's program, ripgrep, at the one place each OS's packages put it: Debian's, Ubuntu's
# and Fedora's /usr/bin, and Homebrew's on Apple silicon. Where it is not there, the operation is
# unavailable; the host never looks it up on PATH.
_RIPGREP: Final = {"linux": "/usr/bin/rg", "macos": "/opt/homebrew/bin/rg"}
# Run in the folder with no path, so every path it prints is relative to it. No configuration
# file, and no ignore file (a .ignore or .gitignore can name a hidden file to search, so with
# them hidden files would not always be skipped); hidden files (a name that starts with a dot)
# are skipped by name; no link is followed; one JSON message a line, by path, which the host
# reads (``_ripgrep``): --json gives each path and line as text or base64, so no name can make
# a line of output, and the host cuts each line at 1,000 bytes, since --max-columns does nothing
# under --json.
_SEARCH_FLAGS: Final = (
    "--json",
    "--no-config",
    "--no-ignore",
    "--no-follow",
    "--line-number",
    "--sort",
    "path",
    "{fixed_strings?--fixed-strings:--no-fixed-strings}",
    "--max-count",
    "{max_count}",
    "--",
    "{pattern}",
)
_DATE: Final = "^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])$"


def _text(most: int) -> dict[str, Any]:
    return {"type": "string", "minLength": 1, "maxLength": most, "pattern": _NO_NUL}


def _date() -> dict[str, Any]:
    return {"type": "string", "minLength": 10, "maxLength": 10, "pattern": _DATE}


def _gmail_argv(name: str) -> tuple[str, ...]:
    return (
        HOST_PYTHON,
        *("-I", "-B", "-W", "ignore", "-X", "utf8", "-m", "lucille_host.gmail"),
        *("--state", HOST_STATE, "--profile", HOST_PROFILE, "--", name, ARGS_JSON),
    )


# The browser operations' program, in the hosted image alone (decisions/0007, hosted/browser/). It
# gets the request's arguments as one JSON argument after "--", and no shell reads them.
_BROWSER: Final = "/usr/local/bin/lucille-browser"
_BROWSER_ENTRIES: Final = (
    (
        "browser.open",
        ["url"],
        {
            "url": {
                "type": "string",
                "minLength": 10,
                "maxLength": 1024,
                "pattern": "^https?://[!-\\[\\]-~]+$",
            }
        },
        About(
            summary="Open a web page (hosted sandbox only)",
            sends=(
                "Lucille gets the address, title and text of a web page it names, opened in this "
                "sandbox's own browser. Offered only inside a hosted sandbox, never on your own "
                "computer."
            ),
        ),
    ),
    (
        "browser.read",
        [],
        {"from": {"type": "integer", "minimum": 0, "maximum": 10000000}},
        About(
            summary="Read the open web page (hosted sandbox only)",
            sends=(
                "Lucille gets the address, title and text of the page open in this sandbox's own "
                "browser. Offered only inside a hosted sandbox, never on your own computer."
            ),
        ),
    ),
    (
        "browser.act",
        ["page", "action"],
        {
            "page": {
                "type": "string",
                "minLength": 12,
                "maxLength": 12,
                "pattern": "^[0-9a-f]{12}$",
            },
            "action": {
                "type": "string",
                "minLength": 4,
                "maxLength": 6,
                "pattern": "^(click|type|select|enter|scroll|back)$",
            },
            "ref": {"type": "integer", "minimum": 1, "maximum": 100000},
            "text": _text(1000),
            "approval": {
                "type": "string",
                "minLength": 32,
                "maxLength": 32,
                "pattern": "^[0-9a-f]{32}$",
            },
        },
        About(
            summary="Use the open web page (hosted sandbox only)",
            sends=(
                "Lucille clicks, types or scrolls in this sandbox's own browser and gets the page "
                "that results. What would pay, delete, sign in or send is first put back to "
                "Lucille to ask you. Offered only inside a hosted sandbox, never on your own "
                "computer."
            ),
        ),
    ),
    (
        "browser.screenshot",
        [],
        {},
        About(
            summary="Picture the open web page (hosted sandbox only)",
            sends=(
                "Lucille gets a picture of the page open in this sandbox's own browser. Offered "
                "only inside a hosted sandbox, never on your own computer."
            ),
        ),
    ),
)


_GMAIL_ENTRIES: Final = (
    (
        "gmail.check",
        ["credential"],
        {"credential": _GMAIL_CREDENTIAL},
        About(
            summary="Check that Gmail can be read",
            sends="Lucille learns whether the app password kept here still signs in to Gmail.",
        ),
    ),
    (
        "gmail.mailboxes",
        ["credential"],
        {"credential": _GMAIL_CREDENTIAL},
        About(
            summary="List your Gmail mailboxes",
            sends="Lucille gets the names of your Gmail mailboxes and labels.",
        ),
    ),
    (
        "gmail.search",
        ["credential"],
        {
            "credential": _GMAIL_CREDENTIAL,
            "mailbox": _text(128),
            "query": _text(256),
            "from": _text(128),
            "to": _text(128),
            "subject": _text(128),
            "since": _date(),
            "before": _date(),
            "unseen": {"type": "boolean"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
        },
        About(
            summary="Search your Gmail",
            sends=(
                "Lucille gets the sender, recipients, subject, date and size of up to 50 "
                "messages that match its search, never their text. The app password goes only "
                "to imap.gmail.com."
            ),
        ),
    ),
    (
        "gmail.read",
        ["credential", "id"],
        {
            "credential": _GMAIL_CREDENTIAL,
            "id": {
                "type": "string",
                "minLength": 1,
                "maxLength": 20,
                "pattern": "^[1-9][0-9]{0,19}$",
            },
        },
        About(
            summary="Read one Gmail message",
            sends=(
                "Lucille gets one message it names: its headers, up to 32 KB of its text, and "
                "its attachments' names, types and sizes, never their contents."
            ),
        ),
    ),
)


# Where the WhatsApp child copies the database: a folder of the host's state folder, which the
# host empties after each such child (lucille_host/whatsapp.py, SCRATCH, holds the same name).
WHATSAPP_SCRATCH: Final = "whatsapp-copy"


def _whatsapp_argv(name: str) -> tuple[str, ...]:
    return (
        HOST_PYTHON,
        *("-I", "-B", "-W", "ignore", "-X", "utf8", "-m", "lucille_host.whatsapp"),
        *("--state", HOST_STATE, "--", name, ARGS_JSON),
    )


_CHAT_ID: Final = {"type": "integer", "minimum": 1, "maximum": 2**31 - 1}

_WHATSAPP_ENTRIES: Final = (
    (
        "whatsapp.chats",
        ["root"],
        {
            "root": _ROOT,
            "query": _text(128),
            "limit": {"type": "integer", "minimum": 1, "maximum": 200},
        },
        About(
            summary="List your WhatsApp chats",
            sends=(
                "Lucille gets the names of up to 200 of your WhatsApp chats, whether each is a "
                "group, when its last message came and how many are unread, never the number or "
                "WhatsApp id behind a chat. It reads the WhatsApp app's database in the folder "
                "you chose, never WhatsApp's servers."
            ),
            sends_file_content=True,
        ),
    ),
    (
        "whatsapp.search",
        ["root", "query"],
        {
            "root": _ROOT,
            "query": _text(256),
            "chat": _CHAT_ID,
            "since": _date(),
            "before": _date(),
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
        },
        About(
            summary="Search your WhatsApp messages",
            sends=(
                "Lucille gets up to 50 messages whose text contains its words: each one's chat, "
                "date, sender's name and up to 4 KB of its text, never the number or id behind a "
                "sender, a photo, a voice note or a file."
            ),
            sends_file_content=True,
        ),
    ),
    (
        "whatsapp.read",
        ["root", "chat"],
        {
            "root": _ROOT,
            "chat": _CHAT_ID,
            "before_id": _CHAT_ID,
            "limit": {"type": "integer", "minimum": 1, "maximum": 200},
        },
        About(
            summary="Read one WhatsApp chat",
            sends=(
                "Lucille gets the latest messages of one chat it names, up to 200: each one's "
                "date, sender's name and up to 4 KB of its text, never the number or id behind a "
                "sender, a photo, a voice note or a file."
            ),
            sends_file_content=True,
        ),
    ),
)

_ENTRIES = (
    # Runs no process. Its reply is the document of spec/PROTOCOL.md section 11.
    _entry(
        "host.describe",
        _object([], {}),
        None,
        About(
            summary="Describe this computer's host",
            sends=(
                "Lucille gets the host's version and protocol, the operating system family, "
                "which release's catalog it has, which operations are on, the names you gave "
                "your folders (never where they are), and a fingerprint of the local policy."
            ),
        ),
        default_enabled=True,
    ),
    # Diagnostic: sleeps n seconds, to test waits, deploys and a closed lid. Its limit is n + 30 s.
    _entry(
        "host.sleep",
        _object(["n"], {"n": {"type": "integer", "minimum": 1, "maximum": 240}}),
        {"linux": ("/bin/sleep", "{n}"), "macos": ("/bin/sleep", "{n}")},
        About(
            summary="Wait up to 4 minutes, for testing",
            sends="Lucille gets how long the wait took and how it ended.",
            diagnostic=True,
        ),
        timeout_plus_arg="n",
    ),
    # The SHA-256 digest of one file under a folder alias. It shells out on purpose: the first
    # end-to-end run has to prove the exec path. The digest leaves the computer; the content does
    # not. The child runs with the root's realpath as its working directory.
    _entry(
        "files.sha256",
        _object(["root", "path"], {"root": _ROOT, "path": _RELATIVE_PATH}),
        {
            "linux": ("/usr/bin/sha256sum", "--", "{path}"),
            "macos": ("/usr/bin/shasum", "-a", "256", "--", "{path}"),
        },
        About(
            summary="Check a file's fingerprint",
            sends=(
                "Lucille gets a code that identifies the file's exact contents, not the contents."
            ),
        ),
        file_operands=("path",),
    ),
    # Searches the whole folder a root names, from its top, with ripgrep (decisions/0001, "The
    # closed operation set"). Its output carries lines of the files it searched.
    _entry(
        "files.search",
        _object(
            ["root", "pattern", "fixed_strings", "max_count"],
            {
                "root": _ROOT,
                "pattern": _text(256),
                "fixed_strings": {"type": "boolean"},
                "max_count": {"type": "integer", "minimum": 1, "maximum": 200},
            },
        ),
        {family: (rg, *_SEARCH_FLAGS) for family, rg in _RIPGREP.items()},
        About(
            summary="Search the files in a folder",
            sends=(
                "Lucille gets the lines that match its search in the files of one folder you "
                "added, with each file's path inside that folder, up to 200 lines a file. "
                "Hidden files are never searched."
            ),
            sends_file_content=True,
        ),
        output="ripgrep_json",
    ),
    # Reads one GitHub REST API endpoint with a credential stored on this computer
    # (decisions/0003, "First use"). Its program is the host's own interpreter running
    # lucille_host.proxy, which reads the credential, checks the address, makes the call and
    # removes the token from what it writes. The path schema holds GitHub's read endpoints only.
    _entry(
        "github.read",
        _object(
            ["credential", "path"],
            {
                "credential": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 64,
                    "pattern": "^[a-z0-9][a-z0-9._-]{0,63}$",
                },
                "path": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 1024,
                    "pattern": _GITHUB_PATH,
                },
            },
        ),
        {
            family: (
                HOST_PYTHON,
                "-I",
                "-B",
                "-W",
                "ignore",
                "-X",
                "utf8",
                "-m",
                "lucille_host.proxy",
                "--state",
                HOST_STATE,
                "--profile",
                HOST_PROFILE,
                "--",
                "{credential}",
                "{path}",
            )
            for family in OS_FAMILIES
        },
        About(
            summary="Read from GitHub with a token kept here",
            sends=(
                "Lucille gets GitHub's reply to one read it names: your repositories, issues, "
                "pull requests, commits or a README. The token goes only to api.github.com; "
                "Lucille learns only its name."
            ),
        ),
        env_copy={"macos": ("HOME",), "linux": ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR")},
    ),
    # Read Gmail over IMAP with an app password stored on this computer (decisions/0003, "Second
    # use"). Each runs lucille_host.gmail, which reads the credential, checks the address, signs
    # in over TLS, reads only, and removes the app password from what it writes.
    *(
        _entry(
            name,
            _object(required, properties),
            {family: _gmail_argv(name) for family in OS_FAMILIES},
            about,
            env_copy=_KEYRING_ENV,
            args_rule="gmail-args",
        )
        for name, required, properties, about in _GMAIL_ENTRIES
    ),
    # Asks the user to save a credential on this computer (decisions/0003, "Entry"). It carries no
    # value. Its program is the host's own interpreter running lucille_host.asks, which reads and
    # writes no credential: it leaves the ask for `lucille-host credential answer`, waits up to
    # asks.WAIT_S (240 s) for the user's answer, and writes only "saved" or "declined". The hosts
    # are the service's template's (services.py), never the request's.
    _entry(
        "credential.ask",
        _object(
            ["service", "name"],
            {
                "service": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 64,
                    "pattern": "^(github|gmail)$",
                },
                "name": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 64,
                    "pattern": "^[a-z0-9][a-z0-9._-]{0,63}$",
                },
                "reason": _text(300),
            },
        ),
        {
            family: (
                HOST_PYTHON,
                *("-I", "-B", "-W", "ignore", "-X", "utf8", "-m", "lucille_host.asks"),
                *("--state", HOST_STATE, "--profile", HOST_PROFILE, "--", ARGS_JSON),
            )
            for family in OS_FAMILIES
        },
        About(
            summary="Ask you to save a credential here",
            sends=(
                "Lucille learns only whether you saved the credential it asked for or declined. "
                "You type it on this computer; it is never sent to Lucille."
            ),
        ),
        args_rule="credential-ask-args",
        timeout_s=270,
    ),
    # Read WhatsApp's messages from the Mac app's own database, in a folder the user added
    # (lucille_host/whatsapp.py). Each runs lucille_host.whatsapp in that folder, which copies the
    # database and its log, reads the copy only, and never contacts WhatsApp.
    *(
        _entry(
            name,
            _object(required, properties),
            {family: _whatsapp_argv(name) for family in OS_FAMILIES},
            about,
            args_rule="whatsapp-args",
            timeout_s=60,
            scratch=WHATSAPP_SCRATCH,
        )
        for name, required, properties, about in _WHATSAPP_ENTRIES
    ),
    # Runs a command string in a folder alias, in a hosted sandbox only (decisions/0006). The one
    # entry that runs text Lucille sent: bash reads `cmd` as its script, after "--". Elsewhere it is
    # unavailable. Its time limit is the request's own `timeout_s`.
    _entry(
        "shell.run",
        _object(
            ["root", "cmd", "timeout_s"],
            {
                "root": _ROOT,
                "cmd": _text(1024),
                "timeout_s": {"type": "integer", "minimum": 1, "maximum": MAX_TIMEOUT_S},
            },
        ),
        {family: _SHELL_ARGV for family in OS_FAMILIES},
        About(
            summary="Run a shell command (hosted sandbox only)",
            sends=(
                "Lucille gets the output and exit code of a shell command it wrote, run in one "
                "folder of this sandbox. Offered only inside a hosted sandbox, never on your own "
                "computer."
            ),
            sends_file_content=True,
        ),
        timeout_s=0,
        timeout_plus_arg="timeout_s",
        env_copy={"linux": ("HOME",), "macos": ("HOME",)},
        hosted_only=True,
    ),
    # The hosted sandbox's own browser (decisions/0007). Each runs the image's driver, which keeps
    # one Chromium open between them.
    *(
        _entry(
            name,
            _object(required, properties),
            {
                family: (_BROWSER, "--", name.removeprefix("browser."), ARGS_JSON)
                for family in OS_FAMILIES
            },
            about,
            timeout_s=120,
            env_copy={"linux": ("HOME",), "macos": ("HOME",)},
            hosted_only=True,
        )
        for name, required, properties, about in _BROWSER_ENTRIES
    ),
)

OPERATIONS: Final[Mapping[str, Operation]] = MappingProxyType({op.name: op for op in _ENTRIES})


def catalog_version(entries: Iterable[Operation]) -> str:
    """Identifies a catalog: it changes whenever any entry's definition, or whether a fresh install
    enables it, changes. The words a shell shows for an entry are outside it."""
    return _sha256_json(
        {
            op.name: {"definition": op.definition_hash, "default_enabled": op.default_enabled}
            for op in entries
        }
    )


# Identifies this release's catalog.
CATALOG_VERSION: Final = catalog_version(_ENTRIES)


def _check_schema(name: str, schema: Mapping[str, Any]) -> None:
    if set(schema) - _OBJECT_KEYWORDS or schema.get("type") != "object":
        raise RuntimeError(f"{name}: the parameter schema is not a closed object args_valid reads")
    if schema.get("additionalProperties") is not False:
        raise RuntimeError(f"{name}: the parameter schema must set additionalProperties false")
    for key, sub in schema["properties"].items():
        if set(sub) - _VALUE_KEYWORDS or sub.get("type") not in ("integer", "string", "boolean"):
            raise RuntimeError(f"{name}.{key}: a keyword or type args_valid does not interpret")
        pattern = sub.get("pattern")
        if pattern is not None and not (pattern.startswith("^") and pattern.endswith("$")):
            raise RuntimeError(f"{name}.{key}: a pattern must be anchored at both ends")
        if pattern is not None and "$" in pattern[:-1]:
            raise RuntimeError(f"{name}.{key}: a pattern may hold '$' only at its end")


def _compile(pattern: str) -> re.Pattern[str]:
    # JSON Schema patterns are ECMA-262, where '$' (no 'm' flag) matches only at the very end.
    # Python's '$' also matches before a final newline, so it becomes '\Z'.
    return re.compile(pattern[:-1] + r"\Z")


@functools.lru_cache(maxsize=64)
def _patterns(name: str, params_json: str) -> Mapping[str, re.Pattern[str]]:
    schema = json.loads(params_json)
    _check_schema(name, schema)
    return MappingProxyType(
        {
            key: _compile(sub["pattern"])
            for key, sub in schema["properties"].items()
            if "pattern" in sub
        }
    )


def _check_argv(op: Operation) -> None:
    """Each boolean choice in ``op``'s templates names a boolean argument and comes before
    ``--``; a boolean argument is never placed any other way."""
    properties = op.params()["properties"]
    for family, template in (op.argv or {}).items():
        end = template.index("--") if "--" in template else len(template)
        for index, element in enumerate(template):
            choice = _CHOICE.fullmatch(element)
            plain = _PLACEHOLDER.fullmatch(element)
            if choice is not None:
                key = choice.group(1)
                if properties.get(key, {}).get("type") != "boolean":
                    raise RuntimeError(f"{op.name} {family}: {key} is not a boolean argument")
                if index >= end or choice.group(2) == choice.group(3):
                    raise RuntimeError(f"{op.name} {family}: a choice of two flags before --")
            elif plain is not None and properties[plain.group(1)]["type"] == "boolean":
                raise RuntimeError(f"{op.name} {family}: a boolean is placed only as a choice")


for _op in _ENTRIES:
    _patterns(_op.name, _op.params_json)
    _check_argv(_op)


GMAIL_ID_MAX: Final = 2**64 - 1
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f]")


def _gmail_args(args: Mapping[str, Any]) -> bool:
    """Rule gmail-args (spec/PROTOCOL.md section 10): no argument holds a control character, a
    date is one the calendar has, and an id is at most 2^64 - 1."""
    for key, value in args.items():
        if not isinstance(value, str):
            continue
        if _CONTROL.search(value):
            return False
        if key in ("since", "before"):
            try:
                datetime.date.fromisoformat(value)
            except ValueError:
                return False
        if key == "id" and int(value) > GMAIL_ID_MAX:
            return False
    return True


def _whatsapp_args(args: Mapping[str, Any]) -> bool:
    """Rule whatsapp-args (spec/PROTOCOL.md section 10): no argument holds a control character,
    and a date is one the calendar has."""
    for key, value in args.items():
        if not isinstance(value, str):
            continue
        if _CONTROL.search(value):
            return False
        if key in ("since", "before"):
            try:
                datetime.date.fromisoformat(value)
            except ValueError:
                return False
    return True


def _credential_ask_args(args: Mapping[str, Any]) -> bool:
    """Rule credential-ask-args (spec/PROTOCOL.md section 10): ``reason`` holds no character that
    would move, hide or blank out text where the host shows it (``asks.UNSHOWABLE``), no space at
    its start or end and no two in a row (``asks.SPACES``), and is not blank."""
    from lucille_host import asks  # noqa: PLC0415 - asks imports this module for its own check

    reason = args.get("reason")
    if reason is None:
        return True
    return asks.reason_showable(reason) and bool(reason.strip())


# The rules beyond the schema an entry's args may be held to, by the name its ``args_rule`` gives.
ARGS_RULES: Final[Mapping[str, Callable[[Mapping[str, Any]], bool]]] = MappingProxyType(
    {
        "gmail-args": _gmail_args,
        "whatsapp-args": _whatsapp_args,
        "credential-ask-args": _credential_ask_args,
    }
)


def args_json(args: Mapping[str, Any]) -> str:
    """``args`` as :data:`ARGS_JSON` writes it: compact, keys sorted, ASCII."""
    return json.dumps(dict(args), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def args_valid(op: Operation, args: Any) -> bool:
    """Whether ``args`` holds to the operation's parameter schema.

    ``args`` is the value as JSON decoding gave it. Integers must be ``int``, never ``bool`` or
    ``float`` (spec rule ``integers``: ``1.0`` is not an integer here). String lengths count code
    points, as JSON Schema does.
    """
    if type(args) is not dict:
        return False
    schema = op.params()
    properties: dict[str, Any] = schema["properties"]
    if set(args) - set(properties) or set(schema["required"]) - set(args):
        return False
    patterns = _patterns(op.name, op.params_json)
    for key, value in args.items():
        sub = properties[key]
        kind = sub["type"]
        if kind == "boolean":
            if type(value) is not bool:
                return False
        elif kind == "integer":
            if type(value) is not int:
                return False
            if value < sub.get("minimum", value) or value > sub.get("maximum", value):
                return False
        elif kind == "string":
            if type(value) is not str:
                return False
            length = len(value)
            if length < sub.get("minLength", 0) or length > sub.get("maxLength", length):
                return False
            pattern = patterns.get(key)
            if pattern is not None and pattern.search(value) is None:
                return False
    if op.args_rule is not None and not ARGS_RULES[op.args_rule](args):
        return False
    return True
