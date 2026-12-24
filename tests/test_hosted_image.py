"""The hosted image (hosted/Dockerfile): what its file says, always; and, where a Docker daemon
answers, the image built from it: its user, its marker, its policy and what its layers hold.

The second half builds the image, which needs the network (Debian's packages, PyPI) and a few
minutes. It runs when ``docker info`` answers and is skipped otherwise; set
``LUCILLE_HOST_IMAGE_TEST=0`` to skip it where Docker answers, or ``LUCILLE_HOST_IMAGE`` to an
image already built, to test that one.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from lucille_host import hosted

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "hosted" / "Dockerfile"
ENTRYPOINT = ROOT / "hosted" / "entrypoint.sh"
CI = ROOT / ".github" / "workflows" / "ci.yml"

# What a secret looks like, whoever put it there: a GitHub token, a PEM private key, an AWS key id,
# a Switchboard invite or key.
SECRET = re.compile(
    rb"gh[pousr]_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}"
    rb"|sw" + b"b1_[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9]{32,}"
)
SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|API_?KEY|PRIVATE", re.I)


def _lines() -> list[str]:
    """The Dockerfile's instructions, each joined to its continuation lines, comments dropped."""
    out: list[str] = []
    pending = ""
    for raw in DOCKERFILE.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.endswith("\\"):
            pending += line[:-1].strip() + " "
            continue
        out.append((pending + line).strip())
        pending = ""
    assert not pending
    return out


# --- the file ------------------------------------------------------------------------------------


def test_every_base_image_is_pinned_by_digest() -> None:
    lines = _lines()
    args = dict(
        re.fullmatch(r"ARG (\w+)=(\S+)", line).groups()  # type: ignore[union-attr]
        for line in lines
        if line.startswith("ARG ")
    )
    froms = [line for line in lines if line.startswith("FROM ")]
    assert len(froms) == 2
    for line in froms:
        image = line.split()[1]
        image = re.sub(r"\$\{(\w+)\}", lambda m: args[m.group(1)], image)
        assert re.fullmatch(r"debian:bookworm-slim@sha256:[0-9a-f]{64}", image), image


def test_uv_is_the_version_ci_pins() -> None:
    pinned = set(
        re.findall(r"(?m)^\s+version: \"(\d+\.\d+\.\d+)\"", CI.read_text(encoding="utf-8"))
    )
    assert len(pinned) == 1
    assert f'"uv=={pinned.pop()}"' in DOCKERFILE.read_text(encoding="utf-8")


def test_the_image_runs_as_an_unprivileged_user_to_the_end() -> None:
    lines = _lines()
    users = [line for line in lines if line.startswith("USER ")]
    assert users and users[-1] == "USER lucille"
    run = next(line for line in lines if line.startswith("RUN useradd"))
    assert "--uid 10001" in run
    # The entrypoint is the last thing set, after the user.
    assert lines.index(users[-1]) < next(
        index for index, line in enumerate(lines) if line.startswith("ENTRYPOINT")
    )


def test_the_marker_is_what_hosted_py_reads_and_only_root_can_write_it() -> None:
    text = "\n".join(_lines())
    folder = os.path.dirname(hosted.MARKER)
    assert f"mkdir -p {folder}" in text
    assert f"> {hosted.MARKER}" in text
    assert f"printf '{hosted.MARKER_LINE.decode()}\\n' > {hosted.MARKER}" in text
    assert f"chown root:root {folder} {hosted.MARKER}" in text
    assert f"chmod 0755 {folder}" in text and f"chmod 0644 {hosted.MARKER}" in text
    # Made before the image drops to the host's user, never after, and never under the user's home.
    marker_at = text.index(f"> {hosted.MARKER}")
    assert marker_at < text.index("USER lucille")
    assert not hosted.MARKER.startswith("/home/")


def test_nothing_secret_is_named_or_copied_in() -> None:
    lines = _lines()
    for line in lines:
        if line.startswith(("ENV ", "ARG ", "LABEL ")):
            assert not SECRET_NAME.search(line), line
        if line.startswith(("ADD ", "COPY ")):
            assert not SECRET.search(line.encode()), line
    copies = [line for line in lines if line.startswith("COPY ")]
    sources = {part for line in copies for part in line.split()[1:-1] if not part.startswith("--")}
    assert sources == {
        "pyproject.toml",
        "uv.lock",
        "README.md",
        "LICENSE",
        "src",
        "hosted/entrypoint.sh",
        "/opt/lucille-host",  # from the build stage, not from the context
    }
    assert not any(line.startswith("ADD ") for line in lines)
    assert not [line for line in lines if "ARG" in line.split()[:1] and SECRET_NAME.search(line)]


def test_the_entrypoint_enables_three_operations_and_one_folder_only() -> None:
    text = ENTRYPOINT.read_text(encoding="utf-8")
    assert "set -eu" in text
    assert re.findall(r"ops enable", text) == ["ops enable"]
    assert "for op in files.sha256 shell.run; do" in text
    assert re.findall(r"roots add (\S+)", text) == ["work"]
    assert text.rstrip().endswith('exec "$host" "$@"')
    assert not SECRET.search(text.encode())
    assert os.access(ENTRYPOINT, os.X_OK)


def test_the_entrypoint_pairs_before_the_policy_and_never_puts_the_code_in_an_argument() -> None:
    text = ENTRYPOINT.read_text(encoding="utf-8")
    assert text.index("unset LUCILLE_HOST_PAIR_CODE") < text.index("pair provisioned")
    # A new pair starts from the fresh policy, so enabling anything before it would be undone.
    assert text.index("pair provisioned") < text.index("ops enable")
    assert """printf '%s\\n' "$code" | "$host" pair provisioned""" in text
    assert text.count("$code") == 2


# --- the image, where Docker answers -------------------------------------------------------------


def _docker_answers() -> bool:
    if os.environ.get("LUCILLE_HOST_IMAGE_TEST") == "0" or shutil.which("docker") is None:
        return False
    try:
        done = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def _docker(*args: str, timeout: int = 900) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        ["docker", *args], capture_output=True, timeout=timeout, check=False, cwd=ROOT
    )


@pytest.fixture(scope="module")
def image() -> Iterator[str]:
    if not _docker_answers():
        pytest.skip("no Docker daemon answers (or LUCILLE_HOST_IMAGE_TEST=0)")
    # An image already built, tested as it is: what hosted-image.yml is about to publish.
    if ready := os.environ.get("LUCILLE_HOST_IMAGE"):
        yield ready
        return
    tag = f"lucille-host-hosted-test:{uuid.uuid4().hex[:12]}"
    # For a network that rewrites TLS (a build behind an inspecting proxy), a copy of the file that
    # trusts its certificate authority; the file itself is what ships.
    dockerfile = os.environ.get("LUCILLE_HOST_IMAGE_DOCKERFILE", "hosted/Dockerfile")
    built = _docker("build", "-f", dockerfile, "-t", tag, ".", timeout=1800)
    assert built.returncode == 0, built.stderr.decode(errors="replace")[-4000:]
    try:
        yield tag
    finally:
        _docker("rmi", "-f", tag)


def _run(tag: str, *args: str, user: str | None = None, entrypoint: str | None = None) -> str:
    command = ["run", "--rm"]
    if user is not None:
        command += ["--user", user]
    if entrypoint is not None:
        command += ["--entrypoint", entrypoint]
    done = _docker(*command, tag, *args, timeout=120)
    assert done.returncode == 0, (args, done.stderr.decode(errors="replace"))
    return done.stdout.decode()


def test_the_image_runs_the_host_as_an_unprivileged_user(image: str) -> None:
    assert _run(image, "id", "-u", entrypoint="/usr/bin/env").strip() == "10001"
    assert _run(image, "--version").split()[-1] == _run(image, "--version").split()[-1]
    assert _run(image, "--version").strip()


def test_the_marker_is_root_owned_and_the_user_cannot_change_it(image: str) -> None:
    stat = _run(
        image,
        "stat",
        "-c",
        "%u %g %a %F",
        hosted.MARKER,
        "/etc/lucille-host",
        entrypoint="/usr/bin/env",
    ).splitlines()
    assert stat == ["0 0 644 regular file", "0 0 755 directory"]
    content = _run(image, "cat", hosted.MARKER, entrypoint="/usr/bin/env")
    assert content.splitlines()[0].encode() == hosted.MARKER_LINE
    for attempt in (
        f"echo x >> {hosted.MARKER}",
        f"rm -f {hosted.MARKER}",
        "touch /etc/lucille-host/other",
        f"mv {hosted.MARKER} {hosted.MARKER}.old",
    ):
        done = _docker("run", "--rm", "--entrypoint", "/bin/sh", image, "-c", attempt, timeout=60)
        assert done.returncode != 0, attempt


def test_the_host_in_the_image_is_hosted_and_root_in_it_is_not(image: str) -> None:
    probe = "from lucille_host import hosted; print(hosted.is_hosted())"
    python = "/opt/lucille-host/bin/python"
    assert _run(image, "-c", probe, entrypoint=python).strip() == "True"
    # The host refuses uid 0, and so does the rule: root in the same image is not hosted.
    assert _run(image, "-c", probe, user="0", entrypoint=python).strip() == "False"


def test_the_policy_the_entrypoint_writes_is_three_operations_on_one_folder(image: str) -> None:
    listed = [json.loads(line) for line in _run(image, "--json", "ops", "list").splitlines()]
    states = {found["name"]: found["state"] for found in listed if found.get("type") == "op"}
    assert states["shell.run"] == "enabled" and states["files.sha256"] == "enabled"
    assert states["host.describe"] == "enabled"
    assert [name for name, state in states.items() if state == "enabled"] == [
        "host.describe",
        "files.sha256",
        "shell.run",
    ]
    roots = [json.loads(line) for line in _run(image, "--json", "roots", "list").splitlines()]
    assert [r["alias"] for r in roots if r.get("type") == "root"] == ["work"]


def test_the_entrypoint_gives_the_code_on_standard_input_and_stops_where_it_fails(
    image: str,
) -> None:
    """A code nothing can be made of: the container stops, serves nothing, and repeats no code."""
    code = "swbp1_" + "synthetic" * 4
    done = _docker("run", "--rm", "-e", f"LUCILLE_HOST_PAIR_CODE={code}", image, timeout=120)
    said = (done.stdout + done.stderr).decode(errors="replace")
    assert done.returncode != 0, said
    assert code not in said and "running:" not in said
    # Only `run` pairs: any other verb leaves the code alone.
    done = _docker(
        "run", "--rm", "-e", f"LUCILLE_HOST_PAIR_CODE={code}", image, "--version", timeout=120
    )
    assert done.returncode == 0, done.stderr.decode(errors="replace")


def _layers(tag: str) -> Iterator[tuple[str, bytes]]:
    saved = _docker("save", tag, timeout=600)
    assert saved.returncode == 0
    outer = tarfile.open(fileobj=io.BytesIO(saved.stdout))
    for member in outer.getmembers():
        if not member.isfile():
            continue
        data = outer.extractfile(member).read()  # type: ignore[union-attr]
        if member.name.endswith((".tar", "layer.tar")) or member.name.startswith("blobs/"):
            try:
                inner = tarfile.open(fileobj=io.BytesIO(data))
            except tarfile.TarError:
                continue
            for entry in inner.getmembers():
                if entry.isfile() and entry.size < 5_000_000:
                    yield entry.name, inner.extractfile(entry).read()  # type: ignore[union-attr]


# Layers hold the whole system; these are where a credential would be put by a careless build: the
# user's home and root's, scratch folders, the marker's folder and the host's own program folder.
WATCHED = ("home/", "root/", "tmp/", "var/tmp/", "etc/lucille-host/", "opt/lucille-host/bin/")


def test_no_credential_is_in_any_layer(image: str) -> None:
    config = json.loads(_docker("inspect", image).stdout)[0]
    env = config["Config"].get("Env") or []
    assert not [e for e in env if SECRET_NAME.search(e.split("=", 1)[0])], env
    assert sorted(e.split("=", 1)[0] for e in env) == sorted(["PATH", "DEBIAN_FRONTEND", "HOME"])
    history = _docker("history", "--no-trunc", "--format", "{{.CreatedBy}}", image).stdout
    assert not SECRET.search(history)
    seen = []
    for name, data in _layers(image):
        if name.startswith(WATCHED):
            seen.append(name)
            assert not SECRET.search(data), name
            assert not name.endswith((".pem", ".key", "id_rsa", "id_ed25519")), name
        # No pair, no policy, no state of the host made at build: the host's folders are not in
        # any layer.
        assert ".local/state/lucille-host" not in name, name
        assert ".config/lucille-host" not in name, name
        assert not name.startswith("home/lucille/.switchboard"), name
    assert seen  # the scan looked at something
    home = sorted(
        {n.split("/")[2] for n in seen if n.startswith("home/lucille/") and n.count("/") > 2}
    )
    assert set(home) <= {".bash_logout", ".bashrc", ".profile", "work"}, home
