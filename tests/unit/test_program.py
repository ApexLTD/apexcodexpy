from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pytest

from codex.infra.program import (
    BoundedProgram,
    Command,
    ExternalProgram,
    MultiProgram,
    SequentialProgram,
)
from codex.infra.result import ComboResult, ProgramResult

if TYPE_CHECKING:
    from codex.infra.result import TaskResult


@dataclass
class Fake:
    name: str
    code: int = 0
    log: list[str] = field(default_factory=list)

    def execute(self) -> TaskResult:
        self.log.append(self.name)

        return ProgramResult(name=self.name, exit_code=self.code)

    def skip(self) -> TaskResult:
        return ProgramResult(name=self.name).skip()


class Recorder:
    def __init__(self) -> None:
        self.events: list[str] = []
        self.summaries = 0

    def success_of(self, name: str) -> None:
        self.events.append(f"ok:{name}")

    def failure_of(self, name: str) -> None:
        self.events.append(f"fail:{name}")

    def skipped_of(self, name: str) -> None:
        self.events.append(f"skip:{name}")

    def out(self, message: str) -> None:
        _ = message

    def error(self, message: str) -> None:
        _ = message

    def summary(self) -> None:
        self.summaries += 1


def report(result: TaskResult) -> list[str]:
    recorder = Recorder()
    result.report(recorder)

    return recorder.events


def test_multi_program_runs_everything_after_a_failure() -> None:
    log: list[str] = []
    program = MultiProgram().attach(Fake("a", 1, log)).attach(Fake("b", 0, log))

    result = program.execute()

    assert log == ["a", "b"]
    assert report(result) == ["fail:a", "ok:b"]
    exit_code = result.exit()

    assert exit_code == 1


def test_sequential_program_stops_at_the_first_failure() -> None:
    log: list[str] = []
    program = (
        SequentialProgram()
        .attach(Fake("a", 0, log))
        .attach(Fake("b", 2, log))
        .attach(Fake("c", 0, log))
        .attach(Fake("d", 0, log))
    )

    result = program.execute()

    assert log == ["a", "b"]
    assert report(result) == ["ok:a", "fail:b", "skip:c", "skip:d"]
    exit_code = result.exit()

    assert exit_code == 2


def test_sequential_program_runs_everything_when_all_succeed() -> None:
    log: list[str] = []
    program = SequentialProgram().attach(Fake("a", 0, log)).attach(Fake("b", 0, log))

    result = program.execute()

    assert log == ["a", "b"]
    exit_code = result.exit()

    assert exit_code == 0


def test_sequential_program_skips_nested_groups_by_name() -> None:
    log: list[str] = []
    nested = MultiProgram().attach(Fake("x", 0, log)).attach(Fake("y", 0, log))
    program = SequentialProgram().attach(Fake("a", 1, log)).attach(nested)

    result = program.execute()

    assert log == ["a"]
    assert report(result) == ["fail:a", "skip:x", "skip:y"]


def test_conditional_attach() -> None:
    log: list[str] = []
    program = SequentialProgram().attach(Fake("a", 0, log), when=False)

    program.execute()

    assert log == []


def test_failure_inside_a_nested_group_stops_the_sequence() -> None:
    log: list[str] = []
    nested = MultiProgram().attach(Fake("x", 1, log)).attach(Fake("y", 0, log))
    program = SequentialProgram().attach(nested).attach(Fake("z", 0, log))

    result = program.execute()

    assert log == ["x", "y"]
    assert report(result) == ["fail:x", "ok:y", "skip:z"]


def test_bounded_program_skips_action_when_setup_fails_but_tears_down() -> None:
    log: list[str] = []
    program = (
        BoundedProgram()
        .setup(Fake("install", 0, log))
        .setup(Fake("export", 1, log))
        .setup(Fake("never", 0, log))
        .attach(Fake("action", 0, log))
        .teardown(Fake("cleanup", 0, log))
    )

    result = program.execute()

    assert log == ["install", "export", "cleanup"]
    assert report(result) == [
        "ok:install",
        "fail:export",
        "skip:never",
        "skip:action",
        "ok:cleanup",
    ]
    exit_code = result.exit()

    assert exit_code == 1


def test_bounded_program_tears_down_after_a_failing_action() -> None:
    log: list[str] = []
    program = (
        BoundedProgram()
        .setup(Fake("export", 0, log))
        .attach(Fake("action", 3, log))
        .teardown(Fake("cleanup", 0, log))
    )

    result = program.execute()

    assert log == ["export", "action", "cleanup"]
    exit_code = result.exit()

    assert exit_code == 3


def test_exit_code_is_the_first_failure_and_never_wraps_to_success() -> None:
    result = ComboResult(
        [
            ProgramResult(name="a", exit_code=128),
            ProgramResult(name="b", exit_code=128),
        ]
    )

    exit_code = result.exit()

    assert exit_code == 128


def test_exit_code_is_zero_when_everything_passed() -> None:
    result = ComboResult([ProgramResult(name="a"), ProgramResult(name="b")])

    exit_code = result.exit()

    assert exit_code == 0


def test_skipped_result_does_not_count_as_a_failure() -> None:
    skipped = ProgramResult(name="a").skip()

    exit_code = skipped.exit()

    assert exit_code == 0


def test_external_program_can_be_skipped_without_running() -> None:
    result = ExternalProgram(name="never-runs", command=None).skip()  # type: ignore[arg-type]

    assert result.skipped
    assert result.name == "Never-runs"


def test_missing_tool_is_a_failed_step_not_a_crash() -> None:
    result = ExternalProgram(
        name="ghost", command=Command("definitely-not-an-installed-tool --version")
    ).execute()

    assert result.exit_code == 1
    assert "definitely-not-an-installed-tool" in result.stderr


def test_missing_tool_stops_a_sequence() -> None:
    log: list[str] = []
    program = (
        SequentialProgram()
        .attach(ExternalProgram(name="ghost", command=Command("definitely-not-a-tool")))
        .attach(Fake("after", 0, log))
    )

    result = program.execute()

    assert log == []
    assert report(result) == ["fail:Ghost", "skip:after"]


def test_nested_groups_are_summarised_once() -> None:
    recorder = Recorder()
    nested = MultiProgram().attach(
        SequentialProgram().attach(Fake("a", code=1)).attach(Fake("b"))
    )

    nested.execute().report(recorder)

    assert recorder.summaries == 1


class Raising(Fake):
    def execute(self) -> TaskResult:
        raise RuntimeError(self.name)


def test_bounded_program_tears_down_when_the_action_raises() -> None:
    log: list[str] = []
    program = (
        BoundedProgram().attach(Raising("action")).teardown(Fake("cleanup", 0, log))
    )

    with pytest.raises(RuntimeError, match="action"):
        program.execute()

    assert log == ["cleanup"]
