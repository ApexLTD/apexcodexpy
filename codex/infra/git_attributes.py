from __future__ import annotations

from codecs import BOM_UTF8
from dataclasses import dataclass
from pathlib import Path

from codex.infra.program import Executable, LazyExecutable
from codex.infra.result import ProgramResult


@dataclass(frozen=True)
class GitAttributesRule:
    """Makes sure a project's `.gitattributes` checks text files out with LF.

    In `.gitattributes` a later match wins, so the rule goes in as the first
    line: everything the project says about particular files still applies. All
    other bytes are left alone.
    """

    name: str = "GitAttributes"
    path: Path = Path(".gitattributes")
    rule: str = "* text=auto eol=lf"

    def sync(self, target: Path, *, force: bool = False) -> Executable:
        del force  # there is nothing to regenerate: the rule is there or not

        def _() -> ProgramResult:
            path = target / self.path
            result = ProgramResult(name=self.name)
            rule = self.rule.encode("utf-8")

            if not path.exists():
                path.write_bytes(rule + b"\n")

                return result.success(message=f"Created {path.name}.\n")

            raw = path.read_bytes()
            bom = BOM_UTF8 if raw.startswith(BOM_UTF8) else b""
            body = raw.removeprefix(bom)

            if any(line.strip() == rule for line in body.split(b"\n")):
                return result.no_changes()

            newline = b"\r\n" if b"\r\n" in body else b"\n"
            path.write_bytes(bom + rule + newline + body)

            return result.success(message="Line-ending rule added.\n")

        return LazyExecutable(_, name=self.name)
