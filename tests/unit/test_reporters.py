from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from typer.main import get_command

from codex.infra import typer as cli_package
from codex.infra.program import MultiProgram, SequentialProgram
from codex.infra.reporters import AiReporter, DefaultReporter, reporter_for
from codex.infra.result import ComboResult, ProgramResult

if TYPE_CHECKING:
    from codex.infra.result import TaskResult


@dataclass
class Lines:
    lines: list[str] = field(default_factory=list)

    def with_green(self) -> Lines:
        return self

    def with_red(self) -> Lines:
        return self

    def with_white(self) -> Lines:
        return self

    def with_yellow(self) -> Lines:
        return self

    def echo(self, message: str) -> Lines:
        self.lines.append(message)

        return self


@dataclass
class Fake:
    name: str
    code: int = 0
    stdout: str = ""
    stderr: str = ""

    def execute(self) -> TaskResult:
        return ProgramResult(
            name=self.name,
            exit_code=self.code,
            stdout=self.stdout,
            stderr=self.stderr,
        )

    def skip(self) -> TaskResult:
        return ProgramResult(name=self.name).skip()


def ai_lines(result: TaskResult, root: Path | None = None) -> list[str]:
    device = Lines()
    result.report(AiReporter(device=device, root=root or Path.cwd()))

    return device.lines


def test_all_passing_steps_give_plain_lines_and_no_detail() -> None:
    result = MultiProgram().attach(Fake("A", stdout="noisy")).attach(Fake("B"))

    lines = ai_lines(result.execute())

    assert lines == ["PASS A", "PASS B", "RESULT: PASS"]


def test_detail_is_printed_for_failed_steps_only() -> None:
    result = (
        MultiProgram()
        .attach(Fake("A", stdout="fine"))
        .attach(Fake("B", code=1, stdout="bad\n", stderr="worse\n"))
        .attach(Fake("C", stdout="fine too"))
    )

    lines = ai_lines(result.execute())

    assert lines == [
        "PASS A",
        "FAIL B",
        "bad",
        "worse",
        "PASS C",
        "RESULT: FAIL (1 failed, 0 skipped)",
    ]


def test_skipped_steps_are_named_counted_and_silent() -> None:
    result = SequentialProgram().attach(Fake("A", code=1)).attach(Fake("B"))

    lines = ai_lines(result.execute())

    assert lines == [
        "FAIL A",
        "SKIP B",
        "RESULT: FAIL (1 failed, 1 skipped)",
    ]


def test_nested_groups_print_a_single_result_line() -> None:
    inner = SequentialProgram().attach(Fake("A", code=1)).attach(Fake("B"))
    outer = MultiProgram().attach(inner).attach(Fake("C"))

    lines = ai_lines(outer.execute())

    assert [line for line in lines if line.startswith("RESULT")] == [
        "RESULT: FAIL (1 failed, 1 skipped)"
    ]
    assert lines[-1].startswith("RESULT")


def test_skipping_a_whole_program_reports_only_skips() -> None:
    lines = ai_lines(MultiProgram().attach(Fake("A")).skip())

    assert lines == ["SKIP A", "RESULT: PASS"]


def test_paths_under_the_working_directory_are_relative(tmp_path: Path) -> None:
    message = f"{tmp_path}{'/' if '/' in str(tmp_path) else chr(92)}pkg.py:1: bad"
    result = Fake("A", code=1, stdout=message).execute()

    lines = ai_lines(result, root=tmp_path)

    assert lines[1] == "pkg.py:1: bad"


def test_ai_reporter_does_not_change_the_exit_code() -> None:
    result = ComboResult([Fake("A").execute(), Fake("B", code=3).execute()])

    ai_lines(result)
    exit_code = result.exit()

    assert exit_code == 3


def test_reporter_choice() -> None:
    assert isinstance(reporter_for(ai=True), AiReporter)
    assert isinstance(reporter_for(ai=False), DefaultReporter)
    assert not isinstance(reporter_for(ai=True, silent=True), AiReporter)


def test_lint_and_tests_expose_the_ai_flag_with_its_env_var() -> None:
    commands = {
        "lint": get_command(cli_package.root_cli).commands,  # type: ignore[attr-defined]
        "unit": get_command(cli_package.testing_cli).commands,  # type: ignore[attr-defined]
    }
    options = [
        commands["lint"]["lint"],
        commands["unit"]["unit"],
        commands["unit"]["integration"],
        commands["unit"]["behaviour"],
    ]

    for command in options:
        ai = next(param for param in command.params if param.name == "ai")

        assert ai.opts == ["--ai"]
        assert ai.envvar == "CODEX_AI"


def test_every_tool_running_command_exposes_the_ai_flag() -> None:
    root = get_command(cli_package.root_cli).commands  # type: ignore[attr-defined]
    names = ["sync", "install", "lock", "update", "build", "push", "fix"]

    for name in names:
        ai = next(param for param in root[name].params if param.name == "ai")

        assert ai.opts == ["--ai"]
        assert ai.envvar == "CODEX_AI"
