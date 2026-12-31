from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from codex.infra.program import (
    BoundedProgram,
    ExternalProgram,
    MultiProgram,
    SequentialProgram,
)
from codex.infra.result import ProgramResult
from codex.infra.service import CiCodex, Codex, CodexTools, Git
from codex.infra.tools import Poetry, ProjectRun, Uv

if TYPE_CHECKING:
    from pathlib import Path


def commands(program: object) -> list[str]:
    """Flatten an executable tree into the command lines it would run."""
    if isinstance(program, ExternalProgram):
        return [str(program.command)]
    if isinstance(program, MultiProgram | SequentialProgram):
        return [c for sub in program.sub_programs for c in commands(sub)]
    if isinstance(program, BoundedProgram):
        return [
            *commands(program.before),
            *commands(program.action),
            *commands(program.after),
        ]
    if isinstance(program, ProjectRun):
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


def test_build_lowercases_the_tag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[str] = []

    def record(self: ExternalProgram) -> ProgramResult:
        ran.append(str(self.command))

        return ProgramResult(name=self.name)

    monkeypatch.setattr(ExternalProgram, "execute", record)
    monkeypatch.setattr(Git, "revision", lambda *_, **__: "abc1234")

    CodexTools(tmp_path).build("My-App:Latest").execute()

    build = next(c for c in ran if c.startswith("docker build"))
    assert "my-app:latest" in build
    assert "RELEASE=abc1234" in build


def test_building_the_program_does_not_run_anything(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text("[project]\nname = 'x'\n", encoding="utf-8")

    def fail(*_: object, **__: object) -> str:
        message = "must not run while building the program"
        raise AssertionError(message)

    monkeypatch.setattr(Git, "revision", fail)

    CodexTools(tmp_path).build("app:1")
    CodexTools(tmp_path).fix()

    assert pyproject.read_text(encoding="utf-8") == "[project]\nname = 'x'\n"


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

    run = commands(SequentialProgram().attach(tools.install()).attach(tools.lint()))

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


def test_sync_adds_package_workflow_to_a_library(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")

    exit_code = Codex.target(tmp_path).sync(force=False).exit()

    assert exit_code == 0
    assert (tmp_path / ".github" / "workflows" / "package.yml").exists()
    assert not (tmp_path / ".github" / "workflows" / "build_code.yml").exists()


def test_sync_skips_package_workflow_for_a_service(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")

    Codex.target(tmp_path).sync(force=False).exit()

    assert not (tmp_path / ".github" / "workflows" / "package.yml").exists()


def test_sync_skips_package_workflow_without_pyproject(tmp_path: Path) -> None:
    Codex.target(tmp_path).sync(force=False).exit()

    assert not (tmp_path / ".github" / "workflows" / "package.yml").exists()


def test_sync_writes_the_pyproject_standards(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text("[project]\nname = 'x'\n", encoding="utf-8")

    exit_code = Codex.target(tmp_path).sync(force=False).exit()

    assert exit_code == 0
    assert "strict = true" in pyproject.read_text(encoding="utf-8")


@pytest.mark.parametrize("force", [False, True])
def test_second_sync_leaves_pyproject_unchanged(tmp_path: Path, *, force: bool) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text("[project]\nname = 'x'\n", encoding="utf-8")
    Codex.target(tmp_path).sync(force=False).exit()
    first = pyproject.read_bytes()
    assert b"strict = true" in first

    exit_code = Codex.target(tmp_path).sync(force=force).exit()

    assert exit_code == 0
    assert pyproject.read_bytes() == first


def test_sync_without_pyproject_does_not_create_one(tmp_path: Path) -> None:
    exit_code = Codex.target(tmp_path).sync(force=False).exit()

    assert exit_code == 0
    assert not (tmp_path / "pyproject.toml").exists()


@pytest.mark.parametrize(
    "content",
    [
        b"[tool\n",
        b"[tool.codex]\nsmoke = true\nsmoke = true\n",
        b'[tool.ruff.lint]\nselect = "E"\n',
        b'[project]\nname = "\xff"\n',
    ],
)
def test_sync_reports_a_pyproject_it_cannot_merge(
    tmp_path: Path, content: bytes
) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_bytes(content)

    exit_code = Codex.target(tmp_path).sync(force=False).exit()

    assert exit_code == 1
    assert pyproject.read_bytes() == content
    assert (tmp_path / ".github" / "dependabot.yml").exists()


def test_sync_accepts_a_pyproject_with_a_byte_order_mark(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_bytes(b'\xef\xbb\xbf[project]\nname = "x"\n')

    exit_code = Codex.target(tmp_path).sync(force=False).exit()

    assert exit_code == 0
    assert "strict = true" in pyproject.read_text(encoding="utf-8")


def test_dependent_steps_stop_on_failure_and_independent_ones_do_not(
    tmp_path: Path,
) -> None:
    tools = CodexTools(tmp_path)

    assert isinstance(tools.install(), SequentialProgram)
    assert isinstance(
        tools.push(
            tag="a",
            registry="r",
            organization="o",
            token="t",
            actor="me",
        ),
        SequentialProgram,
    )
    assert isinstance(tools.lint().program, MultiProgram)  # type: ignore[attr-defined]
    assert isinstance(tools.sync(force=False), MultiProgram)


def test_unit_tests_run_only_the_unit_suite_of_another_target(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path).unit())

    assert f"pytest {tmp_path / 'tests' / 'unit'} " in run[0]


def test_unit_tests_of_the_current_directory_use_the_project_testpaths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    local = commands(CodexTools(tmp_path).unit())
    ci = commands(CodexTools(tmp_path).unit(in_ci=True))

    assert local[0] == "poetry run pytest --cov --last-failed"
    assert ci[0] == "poetry run pytest"


def test_integration_tests_run_only_the_integration_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    expected = str(tmp_path / "tests" / "integration")
    elsewhere = commands(CodexTools(tmp_path).integration())
    monkeypatch.chdir(tmp_path)
    here = commands(CodexTools(tmp_path).integration())

    assert expected in elsewhere[-1]
    assert expected in here[-1]


def test_ai_lint_uses_compact_output(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path, ai=True).lint())

    assert run == [
        f"poetry run poetry check --project={tmp_path} --strict --no-ansi",
        f"poetry run ruff format {tmp_path} --check --quiet --output-format=concise",
        f"poetry run deptry {tmp_path} --no-ansi",
        f"poetry run ruff check {tmp_path} --output-format=concise",
        f"poetry run mypy {tmp_path} --no-pretty --no-error-summary",
    ]


def test_ai_unit_tests_are_compact_without_coverage(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path, ai=True).unit())[0]

    assert "-q --tb=short --no-header --disable-warnings" in run
    assert "--cov" not in run
    assert "--last-failed" not in run


def test_ai_integration_and_behaviour_are_compact(tmp_path: Path) -> None:
    tools = CodexTools(tmp_path, ai=True)

    integration = commands(tools.integration())
    behaviour = commands(tools.behaviour())[0]

    assert "-q --tb=short --no-header --disable-warnings" in integration[-1]
    assert "--format=progress" in behaviour
    assert "--no-summary" in behaviour
    assert "--no-color" in behaviour


def test_without_ai_the_command_lines_are_unchanged(tmp_path: Path) -> None:
    run = " ".join(commands(CodexTools(tmp_path).lint()))

    assert "--output-format" not in run
    assert "--no-ansi" not in run


def test_ai_combines_with_ci_and_keeps_the_install_step(tmp_path: Path) -> None:
    facade = Codex.target(tmp_path).ai(on=True).ci(on=True)

    assert isinstance(facade, CiCodex)
    assert facade.tools.ai


def test_ai_dependency_commands_disable_ansi(tmp_path: Path) -> None:
    tools = CodexTools(tmp_path, ai=True)

    assert commands(tools.lock()) == ["poetry lock --no-ansi"]
    assert commands(tools.update()) == ["poetry update --no-ansi"]
    assert commands(tools.install())[-1] == "poetry install --no-ansi"


def test_ai_fix_uses_concise_ruff_output(tmp_path: Path) -> None:
    run = commands(CodexTools(tmp_path, ai=True).fix())

    assert any(
        "ruff check" in line and "--output-format=concise" in line for line in run
    )


def test_ai_build_uses_plain_docker_progress_and_quiet_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[str] = []

    def record(self: ExternalProgram) -> ProgramResult:
        ran.append(str(self.command))

        return ProgramResult(name=self.name)

    monkeypatch.setattr(ExternalProgram, "execute", record)
    monkeypatch.setattr(Git, "revision", lambda *_, **__: "abc1234")

    CodexTools(tmp_path, ai=True).build("App:1").execute()

    export = next(c for c in ran if c.startswith("poetry export"))
    build = next(c for c in ran if c.startswith("docker build"))
    assert "--no-ansi" in export
    assert "--progress=plain" in build


def test_without_ai_dependency_and_build_commands_are_unchanged(tmp_path: Path) -> None:
    tools = CodexTools(tmp_path)
    run = [
        *commands(tools.lock()),
        *commands(tools.update()),
        *commands(tools.build("a")),
    ]

    assert not any("--no-ansi" in line or "--progress" in line for line in run)


@pytest.fixture
def uv_project(tmp_path: Path) -> Path:
    path = tmp_path / "uv"
    path.mkdir()
    path.joinpath("uv.lock").touch()

    return path


@pytest.mark.parametrize("locks", [["uv.lock"], ["uv.lock", "poetry.lock"]])
def test_project_with_a_uv_lock_is_linted_with_uv(
    tmp_path: Path, locks: list[str]
) -> None:
    for lock in locks:
        tmp_path.joinpath(lock).touch()
    on = f"--project {tmp_path}"
    run = f"uv run --no-sync {on}"

    assert commands(CodexTools(tmp_path).lint()) == [
        f"uv sync {on} --check --frozen",
        f"uv lock {on} --check",
        f"{run} ruff format {tmp_path} --check",
        f"{run} deptry {tmp_path}",
        f"{run} ruff check {tmp_path}",
        f"{run} mypy {tmp_path}",
    ]


@pytest.mark.parametrize("locks", [[], ["poetry.lock"]])
def test_project_without_a_uv_lock_stays_on_poetry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, locks: list[str]
) -> None:
    # The target decides, not the current directory.
    tmp_path.joinpath("uv.lock").touch()
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "other"
    target.mkdir()
    for lock in locks:
        target.joinpath(lock).touch()
    tools = CodexTools(target)

    lines = [
        line
        for program in (
            tools.install(),
            tools.lock(),
            tools.update(),
            tools.lint(),
            tools.fix(),
            tools.unit(),
            tools.behaviour(),
            tools.integration(),
        )
        for line in commands(program)
    ]

    assert not any(line.startswith("uv ") for line in lines)
    assert "poetry install" in lines
    assert f"poetry run poetry check --project={target} --strict" in lines


def test_uv_fixes_and_tests_without_updating_the_environment(
    uv_project: Path,
) -> None:
    tools = CodexTools(uv_project)
    run = f"uv run --no-sync --project {uv_project} "
    check = f"uv sync --project {uv_project} --check --frozen"

    fix = commands(tools.fix())
    unit = commands(tools.unit())
    behaviour = commands(tools.behaviour())
    integration = commands(tools.integration())

    assert len(fix) == 3
    assert all(line.startswith(run) for line in fix)
    assert unit[0] == check
    assert unit[1].startswith(f"{run}pytest ")
    assert behaviour[0] == check
    assert behaviour[1].startswith(f"{run}behave ")
    assert integration[1] == check
    assert integration[2].startswith(f"{run}pytest ")


def test_uv_installs_locks_and_updates_the_target(uv_project: Path) -> None:
    tools = CodexTools(uv_project)
    on = f"--project {uv_project}"

    assert commands(tools.install()) == [f"uv sync {on} --locked"]
    assert commands(tools.lock()) == [f"uv lock {on}"]
    assert commands(tools.update()) == [f"uv lock {on} --upgrade", f"uv sync {on}"]


def test_uv_exports_the_locked_runtime_requirements(uv_project: Path) -> None:
    export = commands(CodexTools(uv_project).integration())[0]

    assert export == (
        f"uv export --project {uv_project} --locked --no-dev --no-emit-project "
        f"--no-hashes --no-annotate --no-header -o {uv_project / 'requirements.txt'}"
    )


def test_uv_keeps_a_folder_with_spaces_as_one_argument(tmp_path: Path) -> None:
    target = tmp_path / "my project"

    command = list(Uv(on=target).export().before.sub_programs[0].command)  # type: ignore[attr-defined]

    assert str(target) in command
    assert str(target / "requirements.txt") in command


def test_ai_uv_commands_disable_color(uv_project: Path) -> None:
    tools = CodexTools(uv_project, ai=True)

    lines = [
        *commands(tools.install()),
        *commands(tools.lock()),
        *commands(tools.update()),
        *commands(tools.lint())[:2],
        commands(tools.integration())[0],
    ]

    assert all(line.endswith(" --color=never") for line in lines)
    assert "--color" not in " ".join(commands(CodexTools(uv_project).lint()))


def record(monkeypatch: pytest.MonkeyPatch, *, failing: str = "") -> list[str]:
    ran: list[str] = []

    def execute(self: ExternalProgram) -> ProgramResult:
        ran.append(str(self.command))
        result = ProgramResult(name=self.name)

        return result.fail() if failing and failing in ran[-1] else result

    monkeypatch.setattr(ExternalProgram, "execute", execute)

    return ran


@pytest.mark.parametrize(
    ("command", "tools_run"),
    [("lint", 5), ("unit", 1), ("behaviour", 1), ("integration", 2)],
)
def test_outdated_environment_runs_every_tool_and_ends_red(
    uv_project: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    tools_run: int,
) -> None:
    ran = record(monkeypatch, failing="--check --frozen")

    exit_code = getattr(Codex.target(uv_project), command)().exit()

    assert exit_code != 0
    assert len([line for line in ran if "--check --frozen" not in line]) == tools_run


@pytest.mark.parametrize("command", ["lint", "unit", "behaviour", "integration"])
def test_ci_run_of_a_uv_project_installs_first(
    uv_project: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    ran = record(monkeypatch)

    exit_code = getattr(Codex.target(uv_project).ci(on=True), command)().exit()

    assert exit_code == 0
    assert ran[0] == f"uv sync --project {uv_project} --locked"


@pytest.mark.parametrize("failing", ["", "uv export"])
def test_uv_build_exports_then_runs_docker(
    uv_project: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    ran = record(monkeypatch, failing=failing)
    monkeypatch.setattr(Git, "revision", lambda *_, **__: "abc1234")

    exit_code = Codex.target(uv_project).build("app:1").exit()

    expected = [f"uv export --project {uv_project}"]
    if not failing:
        expected.append("docker build")
    assert (exit_code == 0) is not bool(failing)
    assert len(ran) == len(expected)
    assert all(map(str.startswith, ran, expected))


@pytest.mark.parametrize("failing", ["uv export", "pytest", "docker build"])
def test_uv_requirements_are_removed_also_after_a_failure(
    uv_project: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    requirements = uv_project / "requirements.txt"
    requirements.write_text("x", encoding="utf-8")
    record(monkeypatch, failing=failing)
    monkeypatch.setattr(Git, "revision", lambda *_, **__: "abc1234")
    tools = CodexTools(uv_project)
    program = tools.build("app:1") if failing == "docker build" else tools.integration()

    exit_code = program.execute().exit()

    assert exit_code != 0
    assert not requirements.exists()
