from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from codex.infra.program import Command, ExternalProgram
from codex.infra.tools import ProjectProgram, ProjectRun, VirtualEnv

PRINT_ENVIRONMENT = """
import os
print(os.environ["VIRTUAL_ENV"])
print(os.environ["PATH"].split(os.pathsep)[0])
print("PYTHONHOME" in os.environ)
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "my project"
    path.mkdir()
    path.joinpath("pyproject.toml").touch()
    monkeypatch.chdir(path)
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)

    return path


@pytest.fixture
def venv(project: Path) -> VirtualEnv:
    return VirtualEnv(project / ".venv", project / ".venv" / "scripts")


def use(venv: VirtualEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(VirtualEnv, "current", lambda: venv)


def program(tmp_path: Path, project: Path | None = None) -> ProjectProgram:
    """Print 'direct' or 'poetry', depending on which command is started."""
    direct = tmp_path / "direct.py"
    direct.write_text("print('direct')")
    poetry = tmp_path / "poetry.py"
    poetry.write_text("print('poetry')")

    return ProjectProgram(
        name="tool",
        command=Command("python").append(poetry),
        tool=Command("python").append(direct),
        project=project,
    )


def test_tool_starts_directly_in_the_environment_of_the_project(
    tmp_path: Path,
    venv: VirtualEnv,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use(venv, monkeypatch)

    result = program(tmp_path).execute()

    assert result.stdout.strip() == "direct"


def test_tool_goes_through_poetry_in_any_other_environment(
    tmp_path: Path,
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ = project
    use(VirtualEnv(tmp_path / "global", tmp_path / "global"), monkeypatch)

    result = program(tmp_path).execute()

    assert result.stdout.strip() == "poetry"


def test_environment_is_used_by_its_project(project: Path, venv: VirtualEnv) -> None:
    assert venv.is_used_by(project)


def test_environment_is_used_when_it_is_the_active_one(
    project: Path,
    venv: VirtualEnv,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VIRTUAL_ENV", str(venv.path))

    assert venv.is_used_by(project)


def test_environment_is_not_used_when_another_one_is_active(
    tmp_path: Path,
    project: Path,
    venv: VirtualEnv,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VIRTUAL_ENV", str(tmp_path / "other"))

    assert not venv.is_used_by(project)


def test_environment_is_not_used_by_another_directory(
    project: Path,
    venv: VirtualEnv,
) -> None:
    subdirectory = project / "tests"
    subdirectory.mkdir()

    assert not venv.is_used_by(subdirectory)


def test_environment_is_not_used_without_a_project(
    project: Path,
    venv: VirtualEnv,
) -> None:
    project.joinpath("pyproject.toml").unlink()

    assert not venv.is_used_by(project)


def test_direct_tool_gets_the_variables_of_poetry_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PYTHONHOME", "elsewhere")
    script = tmp_path / "environment.py"
    script.write_text(PRINT_ENVIRONMENT)
    venv = VirtualEnv(tmp_path / ".venv", Path(sys.executable).parent)

    result = ExternalProgram(
        command=Command("python").append(script),
        environment=venv.variables(),
    ).execute()

    assert result.stdout.split("\n")[:3] == [
        str(venv.path),
        str(venv.scripts),
        "False",
    ]


def test_program_is_found_on_the_path_of_its_environment(tmp_path: Path) -> None:
    windows = os.name == "nt"
    tool = tmp_path / ("only-here.cmd" if windows else "only-here")
    tool.write_text("@echo ok" if windows else "#!/bin/sh\necho ok\n")
    tool.chmod(0o755)
    path = os.pathsep.join([str(tmp_path), os.environ["PATH"]])

    result = ExternalProgram(
        command=Command("only-here"),
        environment={**os.environ, "PATH": path},
    ).execute()

    assert result.stdout.strip() == "ok"


def test_missing_direct_tool_is_a_failed_step(
    venv: VirtualEnv,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use(venv, monkeypatch)
    run = ProjectRun().attach(
        ExternalProgram(name="tool", command=Command("no-such-tool-anywhere"))
    )

    exit_code = run.execute().exit()

    assert exit_code != 0


@pytest.mark.parametrize(
    ("environment_of", "expected"), [("target", "direct"), ("cwd", "uv")]
)
def test_uv_project_is_judged_by_the_target(
    tmp_path: Path,
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    environment_of: str,
    expected: str,
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    target.joinpath("pyproject.toml").touch()
    path = {"target": target, "cwd": project}[environment_of] / ".venv"
    use(VirtualEnv(path, path / "scripts"), monkeypatch)
    wrapped = program(tmp_path, project=target)
    (tmp_path / "poetry.py").write_text("print('uv')")

    result = wrapped.execute()

    assert result.stdout.strip() == expected
