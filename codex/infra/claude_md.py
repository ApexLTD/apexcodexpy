from __future__ import annotations

import re
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import TYPE_CHECKING

from codex.infra.program import Executable, LazyExecutable
from codex.infra.result import ProgramResult

if TYPE_CHECKING:
    from re import Match

_START = re.compile(r"^<!-- apex-standards:start\b.*-->[ \t]*$", re.MULTILINE)
_END = re.compile(r"^<!-- apex-standards:end -->[ \t]*$", re.MULTILINE)


def shipped_block() -> str:
    """The shared block that ships with codex, markers included."""
    return (
        files("codex.infra")
        .joinpath("standards", "claude_block.md")
        .read_text(encoding="utf-8")
    )


class MalformedMarkersError(ValueError):
    pass


@dataclass(frozen=True)
class ClaudeMdBlock:
    """Keeps the shared standards block in a project's `CLAUDE.md` current.

    Only the text between the markers is managed. A missing file is created and a
    file without markers gets the block appended; everything outside the markers
    is left alone, and so is the file's line-ending style. If the markers were
    removed but the block's heading is still there, it refuses to append a second
    copy.
    """

    name: str = "ClaudeMd"
    path: Path = Path("CLAUDE.md")
    block: str = field(default_factory=shipped_block)

    def sync(self, target: Path, *, force: bool = False) -> Executable:
        def _() -> ProgramResult:
            path = target / self.path
            result = ProgramResult(name=self.name)

            if not path.exists():
                self._write(path, f"# CLAUDE.md\n\n{self.block}", newline="\n")

                return result.success(message="Created CLAUDE.md.\n")

            raw = path.read_bytes().decode("utf-8")
            newline = "\r\n" if "\r\n" in raw else "\n"
            current = raw.replace("\r\n", "\n")

            try:
                latest = self._merged(current)
            except MalformedMarkersError as error:
                return result.fail(message=f"{path.name}: {error}\n")

            if latest == current and not force:
                return result.no_changes()

            self._write(path, latest, newline=newline)

            return result.success(message="Shared block updated.\n")

        return LazyExecutable(_, name=self.name)

    def _merged(self, text: str) -> str:
        managed = self.block.rstrip("\n")
        starts = list(_START.finditer(text))
        ends = list(_END.finditer(text))

        if not starts and not ends:
            if self._has_unmarked_copy(text):
                raise MalformedMarkersError(
                    f"found the block heading {self._heading!r} but no markers; "
                    "restore the markers or delete the stray lines, "
                    "nothing was changed"
                )

            body = text.rstrip("\n")

            return f"{body}\n\n{managed}\n" if body else f"{managed}\n"

        start, end = self._span(starts, ends)

        return f"{text[: start.start()]}{managed}{text[end.end() :]}"

    @property
    def _heading(self) -> str:
        return next(
            (line for line in self.block.splitlines() if line.startswith("## ")),
            "",
        )

    def _has_unmarked_copy(self, text: str) -> bool:
        return bool(self._heading) and self._heading in text.splitlines()

    @staticmethod
    def _span(
        starts: list[Match[str]], ends: list[Match[str]]
    ) -> tuple[Match[str], Match[str]]:
        if len(starts) != 1 or len(ends) != 1:
            raise MalformedMarkersError(
                "expected exactly one apex-standards start and one end marker, "
                f"found {len(starts)} and {len(ends)}; nothing was changed"
            )

        if starts[0].start() > ends[0].start():
            raise MalformedMarkersError(
                "the apex-standards end marker comes before the start marker; "
                "nothing was changed"
            )

        return starts[0], ends[0]

    @staticmethod
    def _write(path: Path, text: str, *, newline: str) -> None:
        path.write_bytes(text.replace("\n", newline).encode("utf-8"))
