from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from ruamel.yaml import YAML

ACTION = Path(__file__).parents[2] / "setup" / "action.yml"

# Resolved explicitly: a bare `bash` on Windows can be the WSL launcher, which
# drops the environment.
BASH = shutil.which("bash") or "bash"

POETRY_LOCK = """
[[package]]
name = "apexcodexpy"
version = "0.1.0"
"""

UV_LOCK = """
version = 1

[[package]]
name = "apexcodexpy"
version = "0.2.0"
source = { registry = "https://pypi.org/simple" }
"""

OWN_UV_LOCK = """
version = 1

[[package]]
name = "apexcodexpy"
version = "0.0.0"
source = { editable = "." }
"""


def _installs(tmp_path: Path, files: dict[str, str], codex: str = "") -> list[str]:
    """Run the install script of the action; return the pip arguments it used."""
    action = YAML(typ="safe").load(ACTION.read_text(encoding="utf-8"))
    script = next(
        step["run"]
        for step in action["runs"]["steps"]
        if step["name"] == "Install Codex"
    )
    python = Path(sys.executable).as_posix()
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in {
        "pip": 'echo "$*" >> pip.log',
        "python": f'exec "{python}" "$@"',
    }.items():
        stubs.joinpath(name).write_text(f"#!/bin/sh\n{body}\n", newline="\n")
        stubs.joinpath(name).chmod(0o755)
    for name, content in files.items():
        tmp_path.joinpath(name).write_text(content, encoding="utf-8")

    subprocess.run(
        [BASH, "-eo", "pipefail", "-c", script],
        cwd=tmp_path,
        env={
            **os.environ,
            "PATH": os.pathsep.join([str(stubs), os.environ["PATH"]]),
            "CODEX_VERSION": codex,
        },
        check=True,
    )

    return tmp_path.joinpath("pip.log").read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        ({}, ["install apexcodexpy"]),
        ({"poetry.lock": POETRY_LOCK}, ["install apexcodexpy==0.1.0"]),
        (
            {"uv.lock": UV_LOCK},
            ["install uv==0.14.0", "install apexcodexpy==0.2.0"],
        ),
        (
            {"uv.lock": UV_LOCK, "poetry.lock": POETRY_LOCK},
            ["install uv==0.14.0", "install apexcodexpy==0.2.0"],
        ),
        # The project itself is not a version to install, and uv.lock still wins.
        (
            {"uv.lock": OWN_UV_LOCK, "poetry.lock": POETRY_LOCK},
            ["install uv==0.14.0", "install apexcodexpy"],
        ),
        (
            {"uv.lock": "version = 1\npackage = []\n"},
            ["install uv==0.14.0", "install apexcodexpy"],
        ),
    ],
)
def test_action_installs_the_locked_codex(
    tmp_path: Path, files: dict[str, str], expected: list[str]
) -> None:
    assert _installs(tmp_path, files) == expected


def test_codex_input_wins_over_the_locks(tmp_path: Path) -> None:
    files = {"uv.lock": UV_LOCK, "poetry.lock": POETRY_LOCK}

    assert _installs(tmp_path, files, codex="9.9.9") == [
        "install uv==0.14.0",
        "install apexcodexpy==9.9.9",
    ]
