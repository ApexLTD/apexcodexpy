from __future__ import annotations

import tomllib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path


class SettingError(ValueError):
    pass


@dataclass(frozen=True)
class ProjectSettings:
    """The `[tool.codex]` table of a project's `pyproject.toml`."""

    target: Path

    @property
    def smoke(self) -> bool:
        """Whether the build workflow checks that the image starts."""
        return self._switch("smoke", default=True)

    def _switch(self, name: str, *, default: bool) -> bool:
        value = self._table().get(name, default)

        if not isinstance(value, bool):
            raise SettingError(
                f"pyproject.toml: tool.codex.{name} must be true or false, "
                f"not {value!r}"
            )

        return value

    def _table(self) -> dict[str, Any]:
        path = self.target / "pyproject.toml"

        if not path.exists():
            return {}

        try:
            document = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        except tomllib.TOMLDecodeError as error:
            raise SettingError(f"pyproject.toml is not valid TOML: {error}") from error

        tool = document.get("tool", {})
        table = tool.get("codex", {}) if isinstance(tool, dict) else tool

        if not isinstance(table, dict):
            raise SettingError("pyproject.toml: tool.codex must be a table")

        return table
