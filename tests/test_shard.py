"""``--shard K/N`` (tests/_shard.py): the parts CI runs the suite in on the bundled runtime."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests._shard import in_shard, parse_shard

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_parse_shard() -> None:
    assert parse_shard("1/1") == (1, 1)
    assert parse_shard("2/3") == (2, 3)
    assert parse_shard("12/40") == (12, 40)
    for spec in ("0/3", "4/3", "3", "1/0", "a/b", "1/3/5", " 1/3", "01/3", "-1/3", ""):
        with pytest.raises(ValueError, match="--shard"):
            parse_shard(spec)


@pytest.mark.parametrize("count", [1, 2, 3, 4, 7])
def test_the_parts_are_the_whole_list_each_item_once_in_order(count: int) -> None:
    items = [f"tests/test_{place // 5}.py::test_{place}" for place in range(23)]
    parts = [in_shard(items, index, count) for index in range(1, count + 1)]
    for keep, drop in parts:
        assert sorted(keep + drop) == sorted(items)
        assert keep == [item for item in items if item in keep]
        assert drop == [item for item in items if item not in keep]
    kept = [item for keep, _ in parts for item in keep]
    assert sorted(kept) == sorted(items) and len(kept) == len(set(kept))
    # Every Nth item, from the Kth: each part holds within one item of 1/N of the list.
    assert [keep for keep, _ in parts] == [items[index::count] for index in range(count)]


def _collected(*extra: str) -> list[str]:
    """The test ids pytest collects from three of the suite's files, with ``extra`` options."""
    files = ["tests/test_release.py", "tests/test_macos_build.py", "tests/spec/test_schemas.py"]
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"]
        + [*extra, *files],
        cwd=REPO_ROOT,
        env={key: value for key, value in os.environ.items() if not key.startswith("PYTEST_")},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    return [line for line in done.stdout.splitlines() if "::" in line]


def test_pytest_collects_the_whole_suite_across_the_parts_through_the_conftest() -> None:
    whole = _collected()
    assert len(whole) > 100
    parts = [_collected("--shard", f"{index}/3") for index in (1, 2, 3)]
    assert parts == [whole[index::3] for index in range(3)]
    # Each part spreads over every file, so a slow file is not all in one part.
    files = {test.split("::")[0] for test in whole}
    for part in parts:
        assert {test.split("::")[0] for test in part} == files


def test_pytest_refuses_a_part_that_is_not_there() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"]
        + ["--shard", "4/3", "tests/test_release.py"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == pytest.ExitCode.USAGE_ERROR
    assert "there is no part 4 of 3" in done.stderr
