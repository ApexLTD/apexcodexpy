from __future__ import annotations

import copy
import hashlib
from contextlib import suppress
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING, Any

import tomlkit
from tomlkit.exceptions import TOMLKitError

from codex.infra.program import LazyExecutable
from codex.infra.result import ProgramResult

if TYPE_CHECKING:
    from collections.abc import Callable

    from codex.infra.program import Executable

_TomlLeaf = str | bool | None
_TomlMapping = dict[str, dict[str, Any] | list[_TomlLeaf] | _TomlLeaf]


@dataclass(frozen=True)
class PyProjectToml:
    name: str = "PyProject"
    path: Path = Path("pyproject.toml")

    def sync(self, target: Path) -> Executable:
        def _() -> ProgramResult:
            pyproject = PyProjectFile(target / self.path, standards=self.standards)

            if not pyproject.exists():
                return ProgramResult(name=self.name).fail(
                    message=f"{self.name} not found."
                )

            try:
                if not pyproject.is_outdated():
                    return ProgramResult(name=self.name).no_changes()

                pyproject.sync()
            except (TOMLKitError, ValueError, TypeError, AssertionError) as error:
                return ProgramResult(name=self.name).fail(
                    message=f"{self.path}: cannot apply the standards: {error}\n"
                )

            return ProgramResult(name=self.name).workflow_success()

        return LazyExecutable(_, name=self.name)

    @property
    def standards(self) -> _TomlMapping:
        return {
            "tool": {
                "mypy": self._mypy,
                "ruff": self._ruff,
                "coverage": self._coveragepy,
                "deptry": self._deptry,
            }
        }

    @property
    def _mypy(self) -> _TomlMapping:
        return {
            "strict": True,
            # A missing module is an error; an installed package without types is not.
            "ignore_missing_imports": None,
            "disable_error_code": ["import-untyped"],
            "show_error_codes": True,
            "pretty": True,
        }

    @property
    def _ruff(self) -> _TomlMapping:
        return {
            "extend-exclude": ["migrations"],
            "lint": {
                "mccabe": None,
                "select": [
                    "A",
                    "ARG",
                    "B",
                    "C4",
                    "DTZ",
                    "E",
                    "F",
                    "FBT",
                    "FLY",
                    "FURB",
                    "I",
                    "LOG",
                    "N",
                    "PERF",
                    "PGH",
                    "PIE",
                    "PL",
                    "PT",
                    "PTH",
                    "PYI",
                    "RET",
                    "RSE",
                    "RUF",
                    "SIM",
                    "SLF",
                    "T20",
                    "TCH",
                    "TRY",
                    "UP",
                    "W",
                ],
                "ignore": [
                    "PLR2004",
                    "TRY003",
                ],
            },
        }

    @property
    def _coveragepy(self) -> _TomlMapping:
        return {
            "run": {
                "branch": True,
            },
            "report": {
                "exclude_also": [
                    r"@(abc\.)?abstractmethod",
                    r"class .*\bProtocol\)",
                    r"if TYPE_CHECKING:",
                ],
                "skip_empty": True,
                "skip_covered": True,
                "show_missing": True,
                "sort": "Cover",
            },
        }

    @property
    def _deptry(self) -> _TomlMapping:
        return {"extend_exclude": ["migrations"]}


@dataclass(frozen=True)
class PyProjectFile:
    path: Path

    standards: _TomlMapping = field(default_factory=dict)

    @cached_property
    def current(self) -> Tomler:
        return Tomler.read(self.path)

    @cached_property
    def latest(self) -> Tomler:
        return self.current.update_with(self.standards)

    def exists(self) -> bool:
        return self.path.exists()

    def is_outdated(self) -> bool:
        return self.current != self.latest

    def sync(self) -> None:
        self.path.write_text(self.latest.dumps(), encoding="utf-8", newline="\n")


@dataclass(frozen=True)
class Tomler:
    document: _TomlMapping

    @classmethod
    def read(cls, path: Path) -> Tomler:
        return cls(tomlkit.parse(path.read_text(encoding="utf-8-sig")))

    def dumps(self) -> str:
        return tomlkit.dumps(self.document)

    def update_with(self, source: _TomlMapping) -> Tomler:
        return Tomler(deep_merge(source, self.document))

    def hashed(self) -> str:
        return hashlib.sha256(self.dumps().encode()).hexdigest()


def deep_merge(source: _TomlMapping, destination: _TomlMapping) -> _TomlMapping:
    """
    Recursively merges two mappings, taking the source and merging it into
    the destination. Performs a deep merge such that nested dictionaries or
    arrays are combined intelligently.

    The merge is first applied in place on a deep copy of `destination`, so
    that tomlkit containers keep their trivia (comments, blank lines) wherever
    the standards do not replace a value. tomlkit can mis-serialize some
    layouts when edited in place (for example dotted keys), so the result is
    only returned when it holds exactly the data of the plain merge; otherwise
    the plain merge is returned, which is always correct but drops comments
    inside the tables it merges.

    :param source: The source mapping to merge into the destination.
    :param destination: The destination mapping the data from `source` is
        merged into. It is never modified.
    :return: A new mapping that represents the merged result of `source`
        and `destination`.
    """
    plain = _merge_plain(source, destination)

    try:
        preserved = copy.deepcopy(destination)
        _merge_into(source, lambda: preserved)

        if _data_of(preserved) == _data_of(plain):
            return preserved
    except (IndexError, KeyError, TypeError, ValueError, AttributeError):
        pass  # tomlkit could not edit this layout in place.

    return plain


def _data_of(mapping: _TomlMapping) -> Any:
    return tomlkit.parse(tomlkit.dumps(mapping)).unwrap()


def _merge_into(source: _TomlMapping, resolve: Callable[[], Any]) -> None:
    # tomlkit proxies for out-of-order tables go stale once a key is deleted,
    # so the target is looked up again from its parent for every key.
    for key, updates in source.items():
        target = resolve()

        match updates:
            case dict():  # Merge recursively
                if key not in target:
                    target[key] = {}

                assert isinstance(target[key], dict), f"Expected dict: {key}"

                _merge_into(updates, lambda target=target, key=key: target[key])  # type: ignore[misc]
            case list():  # Combine as TOML array
                as_is = target.get(key, [])
                assert isinstance(as_is, list), f"Expected list, got {as_is}"

                target[key] = _combined(updates, as_is)
            case None:  # Erase key
                with suppress(KeyError):
                    del target[key]
            case _:
                target[key] = updates


def _combined(updates: list[_TomlLeaf], as_is: list[_TomlLeaf]) -> Any:
    if set(updates) <= set(as_is):
        return as_is  # Nothing to add: keep the order and the comments.

    combo = tomlkit.array()
    combo.extend(copy.deepcopy(sorted(set(updates + as_is))))
    combo.multiline(multiline=True)

    return combo


def _merge_plain(source: _TomlMapping, destination: _TomlMapping) -> _TomlMapping:
    result = {**destination}

    for key, updates in source.items():
        match updates:
            case dict():  # Merge recursively
                as_id = result.get(key, {})
                assert isinstance(as_id, dict), f"Expected dict, got {as_id}"

                result[key] = _merge_plain(updates, as_id)
            case list():  # Combine as TOML array
                as_is = result.get(key, [])
                assert isinstance(as_is, list), f"Expected list, got {as_is}"

                result[key] = _combined(updates, as_is)
            case None:  # Erase key
                with suppress(KeyError):
                    del result[key]
            case _:
                result[key] = updates

    return result
