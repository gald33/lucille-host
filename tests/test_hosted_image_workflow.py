"""hosted-image.yml: from main only, tested before it is published, and published by a job that
runs nothing of this repository's. The publishing step itself is run here against a fake docker.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = yaml.safe_load(
    (ROOT / ".github" / "workflows" / "hosted-image.yml").read_text(encoding="utf-8")
)
ON: dict[str, Any] = WORKFLOW[True]  # YAML reads a bare ``on`` as true
BUILD, PUBLISH = WORKFLOW["jobs"]["build"], WORKFLOW["jobs"]["publish"]


def _runs(job: dict[str, Any]) -> list[str]:
    return [step["run"] for step in job["steps"] if "run" in step]


def test_it_runs_from_main_only() -> None:
    assert set(ON) == {"push", "workflow_dispatch"}
    assert ON["push"]["branches"] == ["main"]
    # A manual run can name any branch.
    assert BUILD["if"] == "github.ref == 'refs/heads/main'"
    assert PUBLISH["needs"] == "build" and "if" not in PUBLISH


def test_everything_the_image_is_made_of_starts_a_run() -> None:
    copied: set[str] = set()
    for line in (ROOT / "hosted" / "Dockerfile").read_text(encoding="utf-8").splitlines():
        words = line.split()
        if words[:1] == ["COPY"] and not words[1].startswith("--from"):
            copied.update(words[1:-1])
    paths = {p.removesuffix("/**") for p in ON["push"]["paths"]}
    # The readme and the licence change nothing that runs.
    assert {c.split("/")[0] for c in copied} - {"README.md", "LICENSE"} <= paths


def test_only_the_job_that_runs_no_repository_code_can_publish() -> None:
    assert WORKFLOW["permissions"] == {}
    assert BUILD["permissions"] == {"contents": "read"}
    assert PUBLISH["permissions"] == {"packages": "write"}
    assert not any("checkout" in step.get("uses", "") for step in PUBLISH["steps"])
    assert "secrets." not in str(WORKFLOW)


def test_the_image_that_was_tested_is_the_one_saved() -> None:
    runs = _runs(BUILD)
    built, tested, saved = (
        next(i for i, run in enumerate(runs) if text in run)
        for text in ("docker build", "tests/test_hosted_image.py", "docker save")
    )
    assert built < tested < saved
    test_step = next(s for s in BUILD["steps"] if "test_hosted_image.py" in s.get("run", ""))
    assert test_step["env"] == {"LUCILLE_HOST_IMAGE": "lucille-host-hosted:built"}
    assert "docker save lucille-host-hosted:built" in runs[saved]


def test_no_value_from_github_is_pasted_into_a_shell() -> None:
    assert not [run for job in (BUILD, PUBLISH) for run in _runs(job) if "${{" in run]


def _sh(script: str, tmp_path: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """``script`` as GitHub runs it: ``shell: bash`` is ``bash --noprofile --norc -eo pipefail``,
    and a step with no shell named is ``bash -e``, which loses the status of a pipe's first part."""
    named = WORKFLOW.get("defaults", {}).get("run", {}).get("shell") == "bash"
    flags = ["--noprofile", "--norc", "-eo", "pipefail"] if named else ["-e"]
    return subprocess.run(
        ["bash", *flags, "-c", script],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", **env},
    )


def _tool(tmp_path: Path, name: str, body: str) -> None:
    (tmp_path / "bin").mkdir(exist_ok=True)
    tool = tmp_path / "bin" / name
    tool.write_text(f"#!/bin/bash\n{body}\n", encoding="utf-8")
    tool.chmod(0o755)


def test_no_step_picks_its_own_shell() -> None:
    assert WORKFLOW["defaults"] == {"run": {"shell": "bash"}}
    for job in (BUILD, PUBLISH):
        assert "defaults" not in job
        assert not [step for step in job["steps"] if "shell" in step]


@pytest.mark.parametrize(
    ("says", "code", "passes"),
    [
        ("13 passed", 0, True),
        ("1 failed, 12 passed", 1, False),
        ("SKIPPED [1] docker did not answer", 0, False),
    ],
)
def test_only_a_clean_pass_of_the_image_tests_goes_on(
    tmp_path: Path, says: str, code: int, passes: bool
) -> None:
    step = next(run for run in _runs(BUILD) if "tests/test_hosted_image.py" in run)
    _tool(tmp_path, "uv", f"echo '{says}'; exit {code}")
    done = _sh(step, tmp_path, {})
    assert says in done.stdout
    assert (done.returncode == 0) is passes


def test_a_save_that_fails_stops_the_run(tmp_path: Path) -> None:
    step = next(run for run in _runs(BUILD) if "docker save" in run)
    _tool(tmp_path, "docker", "echo part of an image; exit 1")
    assert _sh(step, tmp_path, {}).returncode != 0


def _publish(tmp_path: Path, digests: str) -> subprocess.CompletedProcess[str]:
    _tool(
        tmp_path,
        "docker",
        'echo "$*" >> "$LOG"\n'
        'if [ "$1" = login ]; then cat >> "$LOG.stdin"; fi\n'
        f"if [ \"$1\" = image ]; then printf '%b' '{digests}'; fi",
    )
    env = {
        "LOG": str(tmp_path / "log"),
        "REGISTRY": "ghcr.io",
        "OWNER": "Some-Owner",
        "ACTOR": "somebody",
        "GH_TOKEN": "synthetic-token",
        "GITHUB_SHA": "c" * 40,
        "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
    }
    return _sh(_runs(PUBLISH)[-1], tmp_path, env)


def test_it_pushes_the_commits_tag_and_says_the_digest(tmp_path: Path) -> None:
    name = "ghcr.io/some-owner/lucille-host-hosted"
    done = _publish(tmp_path, f"elsewhere@sha256:{'b' * 64}\\n{name}@sha256:{'a' * 64}\\n")
    assert done.returncode == 0, done.stderr
    log = (tmp_path / "log").read_text(encoding="utf-8")
    assert f"push {name}:{'c' * 40}\n" in log
    assert not re.search(r"push \S+:latest", log)
    # The token goes on standard input, never on a command line.
    assert "synthetic-token" not in log + done.stdout + done.stderr
    assert (tmp_path / "log.stdin").read_text(encoding="utf-8") == "synthetic-token"
    summary = (tmp_path / "summary").read_text(encoding="utf-8")
    assert f"{name}@sha256:{'a' * 64}" in summary and "elsewhere" not in summary


def test_a_push_without_a_digest_fails(tmp_path: Path) -> None:
    assert _publish(tmp_path, "").returncode != 0
