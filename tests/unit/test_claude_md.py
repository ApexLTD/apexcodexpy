import re
from pathlib import Path

import pytest

from codex.infra.claude_md import ClaudeMdBlock, shipped_block
from codex.infra.service import Codex

BLOCK = (
    "<!-- apex-standards:start (managed by codex sync, do not edit) -->\n"
    "## Shared rules\n"
    "- one\n"
    "<!-- apex-standards:end -->\n"
)
NEWER = BLOCK.replace("- one", "- two")


def sync(folder: Path, *, block: str = BLOCK, force: bool = False) -> int:
    result = ClaudeMdBlock(block=block).sync(folder, force=force).execute()

    return result.exit()


def put(folder: Path, text: str) -> None:
    (folder / "CLAUDE.md").write_bytes(text.encode("utf-8"))


def text_of(folder: Path) -> str:
    return (folder / "CLAUDE.md").read_bytes().decode("utf-8")


def test_should_create_claude_md_with_the_block_when_missing(tmp_path: Path) -> None:
    exit_code = sync(tmp_path)

    assert exit_code == 0
    assert text_of(tmp_path) == f"# CLAUDE.md\n\n{BLOCK}"


def test_should_append_the_block_when_there_are_no_markers(tmp_path: Path) -> None:
    put(tmp_path, "# Mine\n\nHello.\n")

    exit_code = sync(tmp_path)

    assert exit_code == 0
    assert text_of(tmp_path) == f"# Mine\n\nHello.\n\n{BLOCK}"


def test_should_fill_an_empty_file(tmp_path: Path) -> None:
    put(tmp_path, "")

    sync(tmp_path)

    assert text_of(tmp_path) == BLOCK


def test_should_replace_only_the_managed_text(tmp_path: Path) -> None:
    before = f"# Mine\n\n{BLOCK}\n## After\nKeep me.\n"
    put(tmp_path, before)

    exit_code = sync(tmp_path, block=NEWER)

    assert exit_code == 0
    assert text_of(tmp_path) == before.replace("- one", "- two")


def test_should_restore_a_hand_edited_block(tmp_path: Path) -> None:
    edited = BLOCK.replace("- one", "- edited by hand")
    put(tmp_path, f"# Mine\n\n{edited}")

    sync(tmp_path)

    assert text_of(tmp_path) == f"# Mine\n\n{BLOCK}"


def test_should_not_change_an_up_to_date_file(tmp_path: Path) -> None:
    sync(tmp_path)
    before = (tmp_path / "CLAUDE.md").stat().st_mtime_ns

    result = ClaudeMdBlock(block=BLOCK).sync(tmp_path).execute()

    assert result.exit() == 0
    assert getattr(result, "stdout", "") == "Already up to date.\n"
    assert (tmp_path / "CLAUDE.md").stat().st_mtime_ns == before


def test_should_be_idempotent_after_an_append(tmp_path: Path) -> None:
    put(tmp_path, "# Mine\n")
    sync(tmp_path)
    first = text_of(tmp_path)

    sync(tmp_path)

    assert text_of(tmp_path) == first


def test_force_rewrites_an_up_to_date_file(tmp_path: Path) -> None:
    sync(tmp_path)

    forced = ClaudeMdBlock(block=BLOCK).sync(tmp_path, force=True).execute()

    assert getattr(forced, "stdout", "") == "Shared block updated.\n"


def test_should_keep_crlf_line_endings(tmp_path: Path) -> None:
    (tmp_path / "CLAUDE.md").write_bytes(b"# Mine\r\n\r\nHello.\r\n")

    sync(tmp_path)
    sync(tmp_path, block=NEWER)

    raw = (tmp_path / "CLAUDE.md").read_bytes()
    assert b"\r\n" in raw
    assert b"\n" not in raw.replace(b"\r\n", b"")
    assert b"- two" in raw


@pytest.mark.parametrize(
    "broken",
    [
        "<!-- apex-standards:start (x) -->\ntext\n",
        "text\n<!-- apex-standards:end -->\n",
        f"{BLOCK}\n{BLOCK}",
        "<!-- apex-standards:end -->\n<!-- apex-standards:start (x) -->\n",
    ],
)
def test_should_fail_without_writing_when_markers_are_malformed(
    tmp_path: Path, broken: str
) -> None:
    put(tmp_path, broken)

    exit_code = sync(tmp_path)

    assert exit_code == 1
    assert text_of(tmp_path) == broken


def test_should_not_append_a_second_copy_when_only_the_markers_were_removed(
    tmp_path: Path,
) -> None:
    stripped = "# Mine\n\n## Shared rules\n- one\n"
    put(tmp_path, stripped)

    exit_code = sync(tmp_path)

    assert exit_code == 1
    assert text_of(tmp_path) == stripped


def test_should_append_when_the_heading_only_appears_inside_a_line(
    tmp_path: Path,
) -> None:
    put(tmp_path, "# Mine\n\nSee the Shared rules section elsewhere.\n")

    exit_code = sync(tmp_path)

    assert exit_code == 0
    assert BLOCK in text_of(tmp_path)


def test_building_the_program_does_not_write_anything(tmp_path: Path) -> None:
    ClaudeMdBlock(block=BLOCK).sync(tmp_path)

    assert not (tmp_path / "CLAUDE.md").exists()


def test_codex_sync_maintains_the_block_next_to_the_workflows(tmp_path: Path) -> None:
    exit_code = Codex.target(tmp_path).sync(force=False).exit()

    assert exit_code == 0
    assert (tmp_path / ".github" / "dependabot.yml").exists()
    assert text_of(tmp_path) == f"# CLAUDE.md\n\n{shipped_block()}"


def test_the_documented_block_is_the_shipped_block() -> None:
    doc = Path(__file__).parents[2] / "docs" / "standards" / "CLAUDE-BLOCK.md"
    documented = re.search(
        r"```markdown\n(.*?)\n```", doc.read_text(encoding="utf-8"), re.DOTALL
    )

    assert documented is not None
    assert f"{documented.group(1)}\n" == shipped_block()


@pytest.mark.parametrize(
    "pattern",
    [
        r"\b\d{1,3}(\.\d{1,3}){3}\b",
        r"https?://",
        r"[\w.+-]+@[\w-]+\.[\w.]+",
        r"[A-Za-z]:\\",
        r"/Users/",
    ],
)
def test_the_shipped_block_is_free_of_environment_specifics(pattern: str) -> None:
    assert re.search(pattern, shipped_block()) is None


def test_the_shipped_block_is_wrapped_in_exactly_one_marker_pair() -> None:
    block = shipped_block()

    assert block.startswith("<!-- apex-standards:start")
    assert block.endswith("<!-- apex-standards:end -->\n")
    assert block.count("apex-standards:start") == 1
    assert block.count("apex-standards:end") == 1
