from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from codex.infra.typer.device import TyperDevice

if TYPE_CHECKING:
    from codex.infra.result import Reporter


@dataclass(frozen=True)
class SimpleReporter:
    device: _Device = field(default_factory=TyperDevice)

    def success_of(self, name: str) -> None:
        pass

    def failure_of(self, name: str) -> None:
        pass

    def skipped_of(self, name: str) -> None:
        pass

    def out(self, message: str) -> None:
        self.device.echo(message)

    def error(self, message: str) -> None:
        self.device.echo(message)

    def summary(self) -> None:
        pass


@dataclass
class _Tally:
    failed: int = 0
    skipped: int = 0
    detailing: bool = False


@dataclass(frozen=True)
class AiReporter:
    """
    Plain, compact output for non-human callers (``--ai``).

    One ``PASS``/``FAIL``/``SKIP`` line per step, the output of failed steps
    only, and a single ``RESULT`` line at the end.
    """

    device: _Device = field(default_factory=TyperDevice)
    root: Path = field(default_factory=Path.cwd)
    _tally: _Tally = field(init=False, default_factory=_Tally)

    def success_of(self, name: str) -> None:
        self._tally.detailing = False
        self.device.echo(f"PASS {name}")

    def failure_of(self, name: str) -> None:
        self._tally.failed += 1
        self._tally.detailing = True
        self.device.echo(f"FAIL {name}")

    def skipped_of(self, name: str) -> None:
        self._tally.skipped += 1
        self._tally.detailing = False
        self.device.echo(f"SKIP {name}")

    def out(self, message: str) -> None:
        self._detail(message)

    def error(self, message: str) -> None:
        self._detail(message)

    def summary(self) -> None:
        failed, skipped = self._tally.failed, self._tally.skipped

        if failed:
            self.device.echo(f"RESULT: FAIL ({failed} failed, {skipped} skipped)")
        else:
            self.device.echo("RESULT: PASS")

    def _detail(self, message: str) -> None:
        text = self._relative(message).strip("\r\n")

        if self._tally.detailing and text.strip():
            self.device.echo(text)

    def _relative(self, message: str) -> str:
        prefix = f"{self.root}{os.sep}"

        return message.replace(prefix, "").replace(prefix.replace("\\", "/"), "")


def reporter_for(*, ai: bool, silent: bool = False) -> Reporter:
    """Pick the reporter; ``--silent`` wins over ``--ai``."""
    if ai and not silent:
        return AiReporter()

    return DefaultReporter().silenced(when=silent)


@dataclass(frozen=True)
class DefaultReporter:
    device: _Device = field(default_factory=TyperDevice)

    def silenced(self, *, when: bool) -> Reporter:
        if when:
            return DefaultReporter(SilentDevice())

        return self

    def success_of(self, name: str) -> None:
        self.device.with_green().echo(f"✅ {name} passed!")

    def failure_of(self, name: str) -> None:
        self.device.with_red().echo(f"❌ {name} failed!")

    def skipped_of(self, name: str) -> None:
        self.device.with_yellow().echo(f"⏭️ {name} skipped (an earlier step failed).")

    def out(self, message: str) -> None:
        self.device.with_white().echo(message)

    def error(self, message: str) -> None:
        self.device.with_yellow().echo(message)

    def summary(self) -> None:
        pass


class _Device(Protocol):
    def with_green(self) -> _Device:
        pass

    def with_red(self) -> _Device:
        pass

    def with_white(self) -> _Device:
        pass

    def with_yellow(self) -> _Device:
        pass

    def echo(self, message: str) -> _Device:
        pass


class SilentDevice:  # pragma: no cover
    def with_green(self) -> _Device:
        return self

    def with_red(self) -> _Device:
        return self

    def with_white(self) -> _Device:
        return self

    def with_yellow(self) -> _Device:
        return self

    def echo(self, message: str) -> _Device:
        _ = message

        return self
