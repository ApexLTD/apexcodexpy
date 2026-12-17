from pathlib import Path

from codex.infra.program import Command


def test_iterates_name_then_arguments() -> None:
    command = Command("poetry run").append("ruff check")

    assert list(command) == ["poetry", "run", "ruff", "check"]


def test_str_joins_everything() -> None:
    assert str(Command("git status").flag(short=True)) == "git status --short"


def test_append_ignores_none() -> None:
    command = Command("tool")

    command.append(None)

    assert list(command) == ["tool"]


def test_append_keeps_quoted_text_whole() -> None:
    command = Command("tool").append("'two words'")

    assert list(command) == ["tool", "'two words'"]


def test_append_stringifies_other_values() -> None:
    command = Command("tool").append(Path("some") / "dir").append(5)

    assert list(command) == ["tool", str(Path("some") / "dir"), "5"]


def test_with_a_adds_named_argument_and_dashifies() -> None:
    command = Command("tool").with_a(table_format="long")

    assert list(command) == ["tool", "--table-format=long"]


def test_with_a_is_skipped_when_disabled() -> None:
    assert list(Command("tool").with_a(when=False, name="value")) == ["tool"]


def test_and_a_chains_arguments() -> None:
    command = Command("tool").with_a(one=1).and_a(two=2)

    assert list(command) == ["tool", "--one=1", "--two=2"]


def test_flag_true_false_and_none() -> None:
    command = Command("tool").flag(verbose=True, color=False, ignored=None)

    assert list(command) == ["tool", "--verbose", "--no-color"]


def test_flag_dashifies_names() -> None:
    assert list(Command("tool").flag(unsafe_fixes=True)) == ["tool", "--unsafe-fixes"]


def test_extend_appends_each_argument() -> None:
    assert list(Command("tool").extend(["a", "b c"])) == ["tool", "a", "b", "c"]
