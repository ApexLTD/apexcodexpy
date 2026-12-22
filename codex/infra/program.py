from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Protocol

from codex.infra.result import ComboResult, ProgramResult, TaskResult

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator, Mapping, MutableSequence


@dataclass(frozen=True)
class ExternalProgram:
    command: Command

    name: str = "unknown"

    environment: Mapping[str, str] | None = None

    def skip(self) -> ProgramResult:
        return ProgramResult(name=self.name.capitalize()).skip()

    def execute(self) -> ProgramResult:
        result = ProgramResult(name=self.name.capitalize())

        try:
            completed = subprocess.run(
                self._arguments(),
                env=self.environment,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                check=False,
            )
        except OSError as error:  # e.g. the tool is not installed
            return result.fail(message=f"Could not run '{self.command}': {error}\n")

        return replace(result.parse(completed))

    def _arguments(self) -> list[str]:
        name, *arguments = self.command

        if self.environment is None:
            return [name, *arguments]

        # Windows looks programs up on the PATH of this process, not of the new one.
        found = shutil.which(name, path=self.environment.get("PATH"))

        return [found or name, *arguments]


@dataclass(frozen=True)
class Command:
    name: str

    _arguments: list[str] = field(init=False, default_factory=list)

    def with_a(self, *, when: bool = True, **kwargs: Any) -> Command:
        return self.and_a(**kwargs, when=when)

    def and_a(self, *, when: bool = True, **kwargs: Any) -> Command:
        if not when:
            return self

        assert len(kwargs) == 1, "with_a/and_a supports one argument at a time."

        name, value = kwargs.popitem()

        return self.append(f"--{self.dashify(name)}={value}")

    def flag(self, **kwargs: bool | None) -> Command:
        for name, value in kwargs.items():
            flag = self.dashify(name)

            if value is not None:
                self.append(f"--{flag}" if value else f"--no-{flag}")

        return self

    def dashify(self, name: str) -> str:
        return name.replace("_", "-")

    def extend(self, arguments: Iterable[Any]) -> Command:
        for argument in arguments:
            self.append(argument)

        return self

    def append(self, argument: Any) -> Command:
        match argument:
            case None:
                pass
            case str(text) if not text.startswith("'"):
                self._arguments.extend(argument.split())
            case _:
                self._arguments.append(str(argument))

        return self

    def __str__(self) -> str:
        return " ".join(self)

    def __iter__(self) -> Iterator[str]:
        yield from self.name.split()
        yield from self._arguments


class Executable(Protocol):
    def execute(self) -> TaskResult:
        pass

    def skip(self) -> TaskResult:
        """Report what would have run, without running it."""


@dataclass(frozen=True)
class LazyExecutable:
    inner: Callable[[], TaskResult]

    name: str = "unknown"

    def skip(self) -> TaskResult:
        return ProgramResult(name=self.name).skip()

    def execute(self) -> TaskResult:
        return self.inner()


@dataclass(frozen=True)
class MultiProgram:
    """Runs every sub-program, whatever happens to the others."""

    sub_programs: MutableSequence[Executable] = field(default_factory=list)

    def attach(self, program: Executable, *, when: bool = True) -> MultiProgram:
        if when:
            self.sub_programs.append(program)

        return self

    def skip(self) -> TaskResult:
        return ComboResult([program.skip() for program in self.sub_programs])

    def execute(self) -> TaskResult:
        return ComboResult([program.execute() for program in self.sub_programs])


@dataclass(frozen=True)
class SequentialProgram:
    """
    Runs sub-programs in order and stops at the first failure.

    Use it when a step only makes sense if the previous ones succeeded. The
    sub-programs after the failure are reported as skipped.
    """

    sub_programs: MutableSequence[Executable] = field(default_factory=list)

    def attach(self, program: Executable, *, when: bool = True) -> SequentialProgram:
        if when:
            self.sub_programs.append(program)

        return self

    def skip(self) -> TaskResult:
        return ComboResult([program.skip() for program in self.sub_programs])

    def execute(self) -> TaskResult:
        results: list[TaskResult] = []
        failed = False

        for program in self.sub_programs:
            if failed:
                results.append(program.skip())
                continue

            results.append(program.execute())
            failed = results[-1].exit() != 0

        return ComboResult(results)


@dataclass(frozen=True)
class BoundedProgram:
    """
    Setup steps, an action and a teardown.

    Setup stops at its first failure and, in that case, the action is skipped.
    The teardown always runs, like a ``finally`` block, also when a step raises.
    """

    before: SequentialProgram = field(init=False, default_factory=SequentialProgram)
    action: MultiProgram = field(init=False, default_factory=MultiProgram)
    after: MultiProgram = field(init=False, default_factory=MultiProgram)

    def setup(self, program: Executable) -> BoundedProgram:
        self.before.attach(program)

        return self

    def teardown(self, program: Executable) -> BoundedProgram:
        self.after.attach(program)

        return self

    def attach(self, program: Executable) -> BoundedProgram:
        self.action.attach(program)

        return self

    def skip(self) -> TaskResult:
        return ComboResult([self.before.skip(), self.action.skip(), self.after.skip()])

    def execute(self) -> TaskResult:
        try:
            prepared = self.before.execute()
            ready = prepared.exit() == 0
            acted = self.action.execute() if ready else self.action.skip()
        finally:
            cleaned = self.after.execute()

        return ComboResult([prepared, acted, cleaned])
