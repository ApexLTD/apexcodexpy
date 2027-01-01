from __future__ import annotations

import os
import sys
import sysconfig
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from typing import TYPE_CHECKING

from codex.infra.program import (
    BoundedProgram,
    Command,
    ExternalProgram,
    LazyExecutable,
    MultiProgram,
)
from codex.infra.result import ProgramResult

if TYPE_CHECKING:
    from codex.infra.result import TaskResult


@dataclass(frozen=True, kw_only=True)
class Uv:
    """Commands of uv; each one names the project it is for."""

    on: Path

    ai: bool = False

    def install(self) -> Command:
        return self._plain(self._command("uv sync").flag(locked=True))

    def lock(self) -> Command:
        return self._plain(self._command("uv lock"))

    def upgrade(self) -> Command:
        return self._plain(self._command("uv lock").flag(upgrade=True))

    def sync(self) -> Command:
        return self._plain(self._command("uv sync"))

    def lint(self) -> Command:
        return self._plain(self._command("uv lock").flag(check=True))

    def check_environment(self) -> Command:
        """Fail when the environment differs from the lock; change nothing."""
        return self._plain(self._command("uv sync").flag(check=True, frozen=True))

    def run(self, program: Command) -> Command:
        return self._command("uv run", "--no-sync").extend(program)

    def export(self) -> BoundedProgram:
        requirements = self.on / "requirements.txt"
        command = (
            self._command("uv export")
            .flag(locked=True, no_dev=True, no_emit_project=True)
            .flag(no_hashes=True, no_annotate=True, no_header=True)
            .append("-o")
            .append(requirements)
        )

        return (
            BoundedProgram()
            .setup(ExternalProgram(name="export", command=self._plain(command)))
            .teardown(LazyExecutable(lambda: _remove(requirements, "teardown")))
        )

    def _command(self, name: str, *options: str) -> Command:
        # Appended as a Path, so that a folder with spaces stays one argument.
        return Command(name).extend(options).append("--project").append(self.on)

    def _plain(self, command: Command) -> Command:
        return command.append("--color=never" if self.ai else None)


def _remove(path: Path, name: str) -> ProgramResult:
    path.unlink(missing_ok=True)

    return ProgramResult(name=name)


@dataclass(frozen=True)
class VirtualEnv:
    path: Path
    scripts: Path

    @classmethod
    def current(cls) -> VirtualEnv:
        """Describe the environment this process runs in."""
        return cls(Path(sys.prefix), Path(sysconfig.get_path("scripts")))

    def is_used_by(self, project: Path) -> bool:
        """Tell whether `uv run` in the project would pick this environment."""
        activated = os.environ.get("VIRTUAL_ENV")

        return (
            project.joinpath("pyproject.toml").exists()
            and self._is(project / ".venv")
            and (not activated or self._is(Path(activated)))
        )

    def _is(self, other: Path) -> bool:
        return self.path.resolve() == other.resolve()

    def variables(self) -> dict[str, str]:
        """Return the variables `uv run` would start a program with."""
        inherited = {k: v for k, v in os.environ.items() if k != "PYTHONHOME"}
        path = os.pathsep.join(filter(None, [str(self.scripts), inherited.get("PATH")]))

        return {**inherited, "VIRTUAL_ENV": str(self.path), "PATH": path}


@dataclass(frozen=True)
class ProjectProgram(ExternalProgram):
    """
    Runs a tool in the environment of a project.

    Starting uv takes longer than some tools, so it is left out when
    this process already runs in that environment.
    """

    tool: Command = field(kw_only=True)

    project: Path = field(kw_only=True)

    def execute(self) -> ProgramResult:
        venv = VirtualEnv.current()

        if not venv.is_used_by(self.project):
            return super().execute()

        return ExternalProgram(
            name=self.name,
            command=self.tool,
            environment=venv.variables(),
        ).execute()


@dataclass(frozen=True)
class ProjectRun:
    """Runs tools through uv."""

    uv: Uv

    program: MultiProgram = field(init=False, default_factory=MultiProgram)

    def attach(self, program: ExternalProgram) -> ProjectRun:
        self.program.attach(
            ProjectProgram(
                name=program.name,
                command=self.uv.run(program.command),
                tool=program.command,
                project=self.uv.on,
            )
        )

        return self

    def skip(self) -> TaskResult:
        return self.program.skip()

    def execute(self) -> TaskResult:
        return self.program.execute()


@dataclass(frozen=True, kw_only=True)
class Ruff:
    on: Path

    def lint(self) -> Command:
        return Command("ruff check").append(self.on)

    def format(self) -> Command:
        return Command("ruff format").append(self.on)


@dataclass(frozen=True, kw_only=True)
class PyprojectFmt:
    on: Path

    def format(self) -> Command:
        return (
            Command("pyproject-fmt")
            .append(self.on / "pyproject.toml")
            .with_a(indent=4)
            .and_a(table_format="long")
            .and_a(collapse_tables="project.authors")
            .and_a(sub_table_spacing=r'"\n"')
            .flag(generate_python_version_classifiers=False)
        )


@dataclass(frozen=True, kw_only=True)
class Deptry:
    on: Path

    def lint(self) -> Command:
        return Command("deptry").append(self.on)


@dataclass(frozen=True, kw_only=True)
class MyPy:
    on: Path

    def check(self) -> Command:
        return Command("mypy").append(self.on)


@dataclass(frozen=True)
class Pytest:
    target: Path | None = None

    @classmethod
    def on(cls, target: Path) -> Pytest:
        return cls(target) if target.resolve() != Path.cwd() else cls()

    @classmethod
    def unit(cls, target: Path) -> Pytest:
        """Only tests/unit; in the current directory the project's testpaths apply."""
        return (
            cls() if target.resolve() == Path.cwd() else cls(target / "tests" / "unit")
        )

    @classmethod
    def integration(cls, target: Path) -> Pytest:
        """Always tests/integration, even when it is the current directory."""
        return cls(target / "tests" / "integration")

    def run(self) -> Command:
        return Command("pytest").append(self.target)


@dataclass(frozen=True)
class Version:
    @staticmethod
    def of_python() -> float | int:
        return float(f"{sys.version_info.major}.{sys.version_info.minor}")

    @staticmethod
    def of(package: str) -> str | None:
        try:
            return metadata.version(package)
        except metadata.PackageNotFoundError:
            return None

    def is_installed(self, package: str) -> bool:
        return self.of(package) is not None

    def __str__(self) -> str:
        return self.of("apexcodexpy") or "unknown"
