from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.scalarstring import FoldedScalarString, LiteralScalarString

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping
    from pathlib import Path


@dataclass(frozen=True, kw_only=True)
class Yamler:
    value: CommentedMap

    def as_mapping(self) -> CommentedMap:
        return self.value

    @classmethod
    def read(cls, path: Path) -> Yamler:
        loaded = YAML(typ="safe").load(path) if path.exists() else None

        return cls(value=loaded or CommentedMap())

    @classmethod
    def parse(cls, data: Mapping[str, Any]) -> Yamler:
        return cls(value=CommentedMap(data))

    @staticmethod
    def folded(*args: str, lines: Iterable[str] | None = None) -> FoldedScalarString:
        clean_lines = [line.strip() for line in [*args, *(lines or ())]]
        folding_positions = []

        accumulator = 0
        for i, line in enumerate(clean_lines[:-1]):
            accumulator += len(line)
            folding_positions.append(accumulator + i)

        scalar = FoldedScalarString(" ".join(clean_lines))
        scalar.fold_pos = folding_positions

        return scalar  # type: ignore[no-any-return]

    @staticmethod
    def literal(*lines: str) -> LiteralScalarString:
        return LiteralScalarString("\n".join(lines) + "\n")  # type: ignore[no-any-return]

    def anchor(self, name: str) -> Yamler:
        self.value.yaml_set_anchor(name, always_dump=True)

        return self

    def comment(self, *messages: str) -> Yamler:
        self.value.yaml_set_start_comment("\n".join(messages))

        return self

    def dump_to(self, path: Path) -> None:
        serializer = YAML()
        serializer.indent(mapping=2, sequence=4, offset=2)
        serializer.width = 1000

        with path.open("w", newline="\n") as stream:
            serializer.dump(self.value, stream)
