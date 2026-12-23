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


def test_tomler_merge_keeps_comments_in_merged_tables() -> None:
    document = tomlkit.parse("[tool.mypy]\n# keep me\nstrict = false\n")

    merged = Tomler(document).update_with({"tool": {"mypy": {"strict": True}}})

    assert "# keep me" in merged.dumps()


def test_merge_keeps_every_kind_of_comment() -> None:
    document = tomlkit.parse(
        "# top\n"
        "[tool.ruff]\n"
        "# own line\n"
        "line-length = 100  # inline\n"
        "[tool.ruff.lint]\n"
        'select = ["E", "Z"]  # array\n'
    )
    standards: dict[str, Any] = {
        "tool": {"ruff": {"lint": {"select": ["A"]}}, "mypy": {"strict": True}}
    }

    merged = Tomler(document).update_with(standards).dumps()

    for comment in ("# top", "# own line", "# inline", "# array"):
        assert comment in merged


def test_merge_result_is_stable_when_applied_twice() -> None:
    standards = PyProjectToml().standards
    once = Tomler(tomlkit.parse("[project]\nname = 'x'\n")).update_with(standards)

    twice = Tomler(tomlkit.parse(once.dumps())).update_with(standards)

    assert twice.dumps() == once.dumps()


def test_merge_keeps_comments_in_complete_lists() -> None:
    ignore = (
        "ignore = [\n"
        "    # own line\n"
        '    "TRY003",  # TODO remove: 3 findings\n'
        '    "E501",\n'
        '    "PLR2004"  # last\n'
        "    # trailing\n"
        "]  # after\n"
    )
    document = tomlkit.parse(f"[tool.ruff.lint]\n{ignore}")
    standards = PyProjectToml().standards

    once = Tomler(document).update_with(standards).dumps()
    twice = Tomler(tomlkit.parse(once)).update_with(standards).dumps()

    assert ignore in once
    assert twice == once


def test_merge_handles_out_of_order_tables_with_deletions() -> None:
    text = (
        "[tool.ruff.lint.mccabe]\n"
        "max-complexity = 5\n"
        "[tool.ruff.lint]\n"
        'select = ["E"]  # keep\n'
    )

    merged = Tomler(tomlkit.parse(text)).update_with(PyProjectToml().standards)

    data = tomlkit.parse(merged.dumps())
    lint = data["tool"]["ruff"]["lint"]
    assert "mccabe" not in lint
    assert "E" in lint["select"]
    assert "# keep" in merged.dumps()


def test_merge_keeps_dotted_keys_valid() -> None:
    text = "[tool]\nruff.line-length = 90\n"

    merged = Tomler(tomlkit.parse(text)).update_with(PyProjectToml().standards)

    data = tomlkit.parse(merged.dumps()).unwrap()
    assert data["tool"]["ruff"]["line-length"] == 90
    assert "A" in data["tool"]["ruff"]["lint"]["select"]
    assert "ruff" not in data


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
