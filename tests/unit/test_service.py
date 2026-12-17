from __future__ import annotations

from typing import TYPE_CHECKING

from codex.infra.program import (
    BoundedProgram,
    ExternalProgram,
    MultiProgram,
)
from codex.infra.service import CiCodex, Codex, CodexTools
from codex.infra.tools import Poetry, PoetryRun

if TYPE_CHECKING:
    from pathlib import Path


def commands(program: object) -> list[str]:
    """Flatten an executable tree into the command lines it would run."""
    if isinstance(program, ExternalProgram):
        return [str(program.command)]
    if isinstance(program, MultiProgram):
        return [c for sub in program.sub_programs for c in commands(sub)]
    if isinstance(program, BoundedProgram):
        return [
            *commands(program.before),
            *commands(program.action),
            *commands(program.after),
        ]
    if isinstance(program, PoetryRun):
        return commands(program.program)

    return []


def test_lint_runs_every_checker_through_poetry(tmp_path: Path) -> None:
    assert commands(CodexTools(tmp_path).lint()) == [
        f"poetry run poetry check --project={tmp_path} --strict",
        f"poetry run ruff format {tmp_path} --check",
        f"poetry run deptry {tmp_path}",
        f"poetry run ruff check {tmp_path}",
        f"poetry run mypy {tmp_path}",
    ]


def test_fix_formats_then_fixes(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path).fix(unsafe=True))

    assert run[0].startswith("poetry run pyproject-fmt")
    assert run[1] == f"poetry run ruff format {tmp_path}"
    assert run[2] == f"poetry run ruff check {tmp_path} --fix --unsafe-fixes"


def test_fix_is_safe_by_default(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path).fix())

    assert run[-1] == f"poetry run ruff check {tmp_path} --fix --no-unsafe-fixes"


def test_unit_tests_use_coverage_locally_but_not_in_ci(tmp_path: Path) -> None:
    local = commands(CodexTools(tmp_path).unit())[0]
    ci = commands(CodexTools(tmp_path).unit(in_ci=True))[0]

    assert "--cov" in local
    assert "--last-failed" in local
    assert "--cov" not in ci
    assert "--last-failed" not in ci


def test_behaviour_output_depends_on_ci(tmp_path: Path) -> None:
    local = commands(CodexTools(tmp_path).behaviour())[0]
    ci = commands(CodexTools(tmp_path).behaviour(in_ci=True))[0]

    assert "--format=pretty" in local
    assert "--summary" in local
    assert "--format=progress" in ci
    assert "--no-summary" in ci


def test_integration_exports_requirements_then_cleans_up(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path).integration())

    assert "poetry export" in run[1]
    assert "pytest" in run[2]


def test_requirements_cleanup_is_portable(tmp_path: Path) -> None:
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("x", encoding="utf-8")

    cleanup = Poetry().export(tmp_path).after.execute()

    exit_code = cleanup.exit()

    assert exit_code == 0
    assert not requirements.exists()


def test_requirements_cleanup_tolerates_missing_file(tmp_path: Path) -> None:
    exit_code = Poetry().export(tmp_path).after.execute().exit()

    assert exit_code == 0


def test_install_upgrades_tooling_then_installs_dependencies(tmp_path: Path) -> None:
    assert commands(CodexTools(tmp_path).install()) == [
        "python -m pip install --upgrade pip poetry",
        "poetry install",
    ]


def test_build_lowercases_the_tag(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path).build("My-App:Latest"))

    build = next(c for c in run if c.startswith("docker build"))

    assert "my-app:latest" in build


def test_push_tags_logs_in_and_pushes(tmp_path: Path) -> None:
    run = commands(
        CodexTools(tmp_path).push(
            tag="App:1",
            registry="ghcr.io",
            organization="Org",
            token="secret",
            actor="me",
        )
    )

    assert run[0] == "docker tag app:1 ghcr.io/org/app:1"
    assert run[1] == "docker login ghcr.io --username me --password secret"
    assert run[2] == "docker push ghcr.io/org/app:1"


def test_ci_lint_installs_before_linting(tmp_path: Path) -> None:
    tools = CodexTools(tmp_path)

    run = commands(MultiProgram().attach(tools.install()).attach(tools.lint()))

    assert run[0].startswith("python -m pip install")
    assert run[1] == "poetry install"
    assert "ruff check" in run[-2]


def test_ci_switch_selects_the_ci_variant(tmp_path: Path) -> None:
    codex = Codex.target(tmp_path)

    assert isinstance(codex.ci(on=True), CiCodex)
    assert codex.ci(on=False) is codex


def test_sync_skips_build_workflow_without_dockerfile(tmp_path: Path) -> None:
    result = Codex.target(tmp_path).sync(force=False)

    exit_code = result.exit()

    assert exit_code == 0
    assert (tmp_path / ".github" / "dependabot.yml").exists()
    assert not (tmp_path / ".github" / "workflows" / "build_code.yml").exists()
