from __future__ import annotations

from dataclasses import dataclass, replace
from time import time
from typing import TYPE_CHECKING

from codex.infra.claude_md import ClaudeMdBlock
from codex.infra.git_attributes import GitAttributesRule
from codex.infra.program import (
    Command,
    Executable,
    ExternalProgram,
    LazyExecutable,
    MultiProgram,
    SequentialProgram,
)
from codex.infra.pyproject import PyProjectToml
from codex.infra.result import ProgramResult, TaskResult
from codex.infra.smoke import SmokeTest
from codex.infra.tools import (
    Deptry,
    MyPy,
    Pip,
    Poetry,
    PoetryRun,
    PyprojectFmt,
    Pytest,
    Ruff,
    Version,
)
from codex.infra.workflows import (
    BuildCodeWorkflow,
    CheckCodeWorkflow,
    DependabotWorkflow,
    PackageWorkflow,
)

if TYPE_CHECKING:
    from pathlib import Path


_COMPACT_PYTEST = "-q --tb=short --no-header --disable-warnings"


@dataclass(frozen=True)
class Codex:
    tools: CodexTools

    @classmethod
    def target(cls, target: Path) -> Codex:
        return cls(CodexTools(target))

    def ai(self, *, on: bool) -> Codex:
        return replace(self, tools=replace(self.tools, ai=on))

    def ci(self, *, on: bool) -> Codex | CiCodex:
        if on:
            return CiCodex(tools=self.tools)

        return self

    @staticmethod
    def version() -> TaskResult:
        return ProgramResult(name="version").success(message=str(Version()))

    def sync(self, *, force: bool) -> TaskResult:
        return self.tools.sync(force=force).execute()

    def lock(self) -> TaskResult:
        return self.tools.lock().execute()

    def update(self) -> TaskResult:
        return self.tools.update().execute()

    def install(self) -> TaskResult:
        return self.tools.install().execute()

    def lint(self) -> TaskResult:
        return self.tools.lint().execute()

    def fix(self, *, unsafe: bool = False) -> TaskResult:
        return self.tools.fix(unsafe=unsafe).execute()

    def unit(self) -> TaskResult:
        return self.tools.unit().execute()

    def integration(self) -> TaskResult:
        return self.tools.integration().execute()

    def behaviour(self) -> TaskResult:
        return self.tools.behaviour().execute()

    def build(self, tag: str) -> TaskResult:
        return self.tools.build(tag).execute()

    def smoke(self, tag: str) -> TaskResult:
        return self.tools.smoke(tag).execute()

    def push(
        self,
        tag: str,
        registry: str,
        organization: str,
        token: str,
        actor: str,
    ) -> TaskResult:
        return self.tools.push(
            tag=tag,
            registry=registry,
            organization=organization,
            token=token,
            actor=actor,
        ).execute()


@dataclass(frozen=True)
class CiCodex:
    tools: CodexTools

    def lint(self) -> TaskResult:
        return (
            SequentialProgram()
            .attach(self.tools.install())
            .attach(self.tools.lint())
            .execute()
        )

    def unit(self) -> TaskResult:
        return (
            SequentialProgram()
            .attach(self.tools.install())
            .attach(self.tools.unit(in_ci=True))
            .execute()
        )

    def integration(self) -> TaskResult:
        return (
            SequentialProgram()
            .attach(self.tools.install())
            .attach(self.tools.integration())
            .execute()
        )

    def behaviour(self) -> TaskResult:
        return (
            SequentialProgram()
            .attach(self.tools.install())
            .attach(self.tools.behaviour(in_ci=True))
            .execute()
        )


@dataclass(frozen=True)
class CodexTools:
    target: Path

    ai: bool = False

    def sync(self, *, force: bool) -> Executable:
        return (
            MultiProgram()
            # First, so that the steps that read pyproject.toml see the final file.
            .attach(
                PyProjectToml().sync(self.target),
                when=self.target.joinpath("pyproject.toml").exists(),
            )
            .attach(DependabotWorkflow().sync(self.target, force=force))
            .attach(CheckCodeWorkflow().sync(self.target, force=force))
            .attach(ClaudeMdBlock().sync(self.target, force=force))
            .attach(GitAttributesRule().sync(self.target, force=force))
            .attach(
                BuildCodeWorkflow(disclaimer=False).sync(self.target, force=force),
                when=self.target.joinpath("Dockerfile").exists(),
            )
            .attach(
                PackageWorkflow().sync(self.target, force=force),
                when=self.is_library,
            )
        )

    @property
    def is_library(self) -> bool:
        return (
            self.target.joinpath("pyproject.toml").exists()
            and not self.target.joinpath("Dockerfile").exists()
        )

    def lock(self) -> Executable:
        return ExternalProgram(
            name="lock",
            command=Poetry().lock().append("--no-ansi" if self.ai else None),
        )

    def update(self) -> Executable:
        return ExternalProgram(
            name="update",
            command=Poetry().update().append("--no-ansi" if self.ai else None),
        )

    def install(self) -> Executable:
        return (
            SequentialProgram()
            .attach(
                ExternalProgram(
                    name="tools",
                    command=Pip().install("pip", "poetry"),
                )
            )
            .attach(
                ExternalProgram(
                    name="dependencies",
                    command=Poetry().install().append("--no-ansi" if self.ai else None),
                )
            )
        )

    def lint(self) -> Executable:
        return (
            PoetryRun()
            .attach(
                ExternalProgram(
                    name="poetry",
                    command=Poetry()
                    .lint(self.target)
                    .append("--no-ansi" if self.ai else None),
                )
            )
            .attach(
                ExternalProgram(
                    name="black",
                    command=(
                        Ruff(on=self.target)
                        .format()
                        .flag(check=True)
                        .append("--quiet --output-format=concise" if self.ai else None)
                    ),
                )
            )
            .attach(
                ExternalProgram(
                    name="dependencies",
                    command=(
                        Deptry(on=self.target)
                        .lint()
                        .append("--no-ansi" if self.ai else None)
                    ),
                )
            )
            .attach(
                ExternalProgram(
                    name="ruff",
                    command=(
                        Ruff(on=self.target)
                        .lint()
                        .append("--output-format=concise" if self.ai else None)
                    ),
                )
            )
            .attach(
                ExternalProgram(
                    name="mypy",
                    command=(
                        MyPy(on=self.target)
                        .check()
                        .append("--no-pretty --no-error-summary" if self.ai else None)
                    ),
                )
            )
        )

    def fix(self, *, unsafe: bool = False) -> Executable:
        return (
            MultiProgram()
            .attach(PyProjectToml().sync(self.target))
            .attach(
                PoetryRun()
                .attach(
                    ExternalProgram(
                        name="pyproject-fmt",
                        command=PyprojectFmt(on=self.target).format(),
                    )
                )
                .attach(
                    ExternalProgram(
                        name="black",
                        command=Ruff(on=self.target).format(),
                    )
                )
                .attach(
                    ExternalProgram(
                        name="ruff",
                        command=(
                            Ruff(on=self.target)
                            .lint()
                            .flag(fix=True)
                            .flag(unsafe_fixes=unsafe)
                            .append("--output-format=concise" if self.ai else None)
                        ),
                    ),
                )
            )
        )

    def unit(self, *, in_ci: bool = False) -> Executable:
        return PoetryRun().attach(
            ExternalProgram(
                name="test",
                command=(
                    Pytest.unit(self.target)
                    .run()
                    .append(_COMPACT_PYTEST if self.ai else None)
                    .flag(cov=not (in_ci or self.ai) or None)
                    .flag(last_failed=not (in_ci or self.ai) or None)
                    .with_a(
                        hypothesis_profile="ci" if in_ci else "dev",
                        when=Version().is_installed("hypothesis"),
                    )
                ),
            )
        )

    def behaviour(self, *, in_ci: bool = False) -> Executable:
        return PoetryRun().attach(
            ExternalProgram(
                name="behave",
                command=(
                    Command("behave")
                    .append(self.target / "tests" / "features")
                    .with_a(format="progress" if in_ci or self.ai else "pretty")
                    .flag(summary=not (in_ci or self.ai))
                    .append("--no-color" if self.ai else None)
                ),
            )
        )

    def integration(self) -> Executable:
        return (
            Poetry()
            .export(self.target, ai=self.ai)
            .attach(
                PoetryRun().attach(
                    ExternalProgram(
                        name="test",
                        command=(
                            Pytest.integration(self.target)
                            .run()
                            .append(_COMPACT_PYTEST if self.ai else None)
                        ),
                    )
                )
            )
        )

    def build(self, tag: str) -> Executable:
        return (
            Poetry()
            .export(self.target, ai=self.ai)
            .attach(
                LazyExecutable(
                    lambda: ExternalProgram(
                        name="build",
                        command=(
                            Command("docker build")
                            .flag(tag=True)
                            .append(tag.lower())
                            .append("--progress=plain" if self.ai else None)
                            .flag(build_arg=True)
                            .with_a(RELEASE=Git().revision() or str(int(time())))
                            .append(self.target)
                        ),
                    ).execute(),
                    name="build",
                )
            )
        )

    def smoke(self, tag: str) -> Executable:
        return SmokeTest(image=tag.lower(), target=self.target).program()

    def push(
        self,
        tag: str,
        registry: str,
        organization: str,
        token: str,
        actor: str,
    ) -> Executable:
        local_tag = tag.lower()
        remote_tag = f"{registry}/{organization.lower()}/{local_tag}"

        return (
            SequentialProgram()
            .attach(
                ExternalProgram(
                    name="tag",
                    command=Command("docker tag").append(local_tag).append(remote_tag),
                )
            )
            .attach(
                ExternalProgram(
                    name="login",
                    command=(
                        Command("docker login")
                        .append(registry)
                        .flag(username=True)
                        .append(actor)
                        .flag(password=True)
                        .append(token)
                    ),
                )
            )
            .attach(
                ExternalProgram(
                    name="push",
                    command=Command("docker push").append(remote_tag),
                )
            )
        )


@dataclass(frozen=True)
class Git:
    def revision(self, of: str = "HEAD", *, short: bool = True) -> str:
        return (
            ExternalProgram(Command("git rev-parse").flag(short=short).append(of))
            .execute()
            .stdout
        )

    def amend(self) -> TaskResult:
        return ExternalProgram(
            name="amend",
            command=Command("git commit")
            .flag(all=True)
            .flag(amend=True)
            .flag(edit=False),
        ).execute()
