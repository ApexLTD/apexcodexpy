from pathlib import Path
from typing import Any

import pytest
import tomlkit

from codex.infra.pyproject import PyProjectFile, PyProjectToml, Tomler, deep_merge
from codex.infra.result import ProgramResult


def _items(value: object) -> list[object]:
    assert isinstance(value, list)

    return list(value)


def test_deep_merge_recurses_into_nested_mappings() -> None:
    merged = deep_merge({"a": {"b": "1"}}, {"a": {"c": "2"}})

    assert merged == {"a": {"b": "1", "c": "2"}}


def test_deep_merge_standards_override_scalars() -> None:
    assert deep_merge({"strict": True}, {"strict": False}) == {"strict": True}


def test_deep_merge_unions_and_sorts_lists() -> None:
    merged = deep_merge({"select": ["B", "A"]}, {"select": ["C", "A"]})

    assert _items(merged["select"]) == ["A", "B", "C"]


def test_deep_merge_adds_missing_list() -> None:
    assert _items(deep_merge({"select": ["A"]}, {})["select"]) == ["A"]


def test_deep_merge_none_erases_key() -> None:
    merged = deep_merge({"mccabe": None}, {"mccabe": {"x": "1"}, "keep": "1"})

    assert merged == {"keep": "1"}


def test_deep_merge_none_ignores_missing_key() -> None:
    assert deep_merge({"mccabe": None}, {"keep": "1"}) == {"keep": "1"}


def test_deep_merge_does_not_mutate_inputs() -> None:
    destination: dict[str, Any] = {"a": {"c": "2"}}

    deep_merge({"a": {"b": "1"}}, destination)

    assert destination == {"a": {"c": "2"}}


def test_deep_merge_rejects_type_mismatch() -> None:
    with pytest.raises(AssertionError):
        deep_merge({"a": ["x"]}, {"a": "text"})


def test_tomler_merge_keeps_comments_in_untouched_tables() -> None:
    document = tomlkit.parse('[project]\nname = "x"  # inline\n# own line\n')

    merged = Tomler(document).update_with({"tool": {"mypy": {"strict": True}}})

    assert "# inline" in merged.dumps()
    assert "# own line" in merged.dumps()


@pytest.mark.xfail(
    reason="deep_merge copies merged tables into plain dicts, dropping their comments",
    strict=True,
)
def test_tomler_merge_keeps_comments_in_merged_tables() -> None:
    document = tomlkit.parse("[tool.mypy]\n# keep me\nstrict = false\n")

    merged = Tomler(document).update_with({"tool": {"mypy": {"strict": True}}})

    assert "# keep me" in merged.dumps()


def test_tomler_hash_changes_with_content() -> None:
    assert Tomler({"a": "1"}).hashed() != Tomler({"a": "2"}).hashed()


def test_file_detects_outdated_and_syncs(tmp_path: Path) -> None:
    path = tmp_path / "pyproject.toml"
    path.write_text("[tool.mypy]\nstrict = false\n", encoding="utf-8")
    file = PyProjectFile(path, standards={"tool": {"mypy": {"strict": True}}})

    assert file.is_outdated()

    file.sync()

    assert not PyProjectFile(path, standards=file.standards).is_outdated()
    assert "strict = true" in path.read_text(encoding="utf-8")


def test_sync_reports_missing_file(tmp_path: Path) -> None:
    result = PyProjectToml().sync(tmp_path).execute()

    assert not result
    exit_code = result.exit()

    assert exit_code == 1


def test_sync_is_idempotent(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[project]\nname = 'x'\n", encoding="utf-8"
    )

    first = PyProjectToml().sync(tmp_path).execute()
    second = PyProjectToml().sync(tmp_path).execute()

    exit_code = first.exit()

    assert exit_code == 0
    assert isinstance(second, ProgramResult)
    assert second.stdout == "Already up to date.\n"


def test_standards_include_expected_tools() -> None:
    tools = PyProjectToml().standards["tool"]

    assert isinstance(tools, dict)
    assert set(tools) == {
        "mypy",
        "ruff",
        "coverage",
        "deptry",
    }
