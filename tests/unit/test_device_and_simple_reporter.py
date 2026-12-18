from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import typer

from codex.infra import typer as cli_package
from codex.infra.reporters import SimpleReporter
from codex.infra.typer.device import TyperDevice

if TYPE_CHECKING:
    import pytest


def test_should_choose_a_color_per_severity() -> None:
    _ = cli_package
    base = TyperDevice()

    assert base.color == typer.colors.RESET
    assert base.with_green().color == typer.colors.GREEN
    assert base.with_red().color == typer.colors.RED
    assert base.with_white().color == typer.colors.WHITE
    assert base.with_yellow().color == typer.colors.YELLOW


def test_should_print_messages(capsys: pytest.CaptureFixture[str]) -> None:
    device = TyperDevice()

    assert device.echo("hello") is device
    assert capsys.readouterr().out == "hello\n"


def test_should_print_indented_text_without_the_common_indent(
    capsys: pytest.CaptureFixture[str],
) -> None:
    TyperDevice().echo("    one\n      two")

    assert capsys.readouterr().out == "one\n  two\n"


def test_should_not_print_blank_messages(capsys: pytest.CaptureFixture[str]) -> None:
    TyperDevice().echo("   \n ")

    assert capsys.readouterr().out == ""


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


def test_should_only_print_plain_messages_in_the_simple_reporter() -> None:
    device = Lines()
    reporter = SimpleReporter(device)

    reporter.success_of("lint")
    reporter.failure_of("lint")
    reporter.skipped_of("lint")
    reporter.summary()
    reporter.out("version 1")
    reporter.error("oops")

    assert device.lines == ["version 1", "oops"]
