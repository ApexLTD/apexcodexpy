import shutil
import subprocess
from codecs import BOM_UTF8
from pathlib import Path

import pytest

from codex.infra.git_attributes import GitAttributesRule
from codex.infra.service import Codex

RULE = b"* text=auto eol=lf"


def sync(folder: Path, *, force: bool = False) -> str:
    result = GitAttributesRule().sync(folder, force=force).execute()

    return str(getattr(result, "stdout", ""))


def put(folder: Path, content: bytes) -> None:
    (folder / ".gitattributes").write_bytes(content)


def content_of(folder: Path) -> bytes:
    return (folder / ".gitattributes").read_bytes()


def test_should_create_the_file_with_the_rule_when_missing(tmp_path: Path) -> None:
    sync(tmp_path)

    assert content_of(tmp_path) == RULE + b"\n"


@pytest.mark.parametrize("force", [False, True])
def test_should_change_nothing_on_a_second_run(tmp_path: Path, *, force: bool) -> None:
    sync(tmp_path)

    message = sync(tmp_path, force=force)

    assert message == "Already up to date.\n"
    assert content_of(tmp_path) == RULE + b"\n"


@pytest.mark.parametrize(
    "content",
    [
        b"*.png binary\n  * text=auto eol=lf \t\n",
        b"*.png binary\r\n* text=auto eol=lf\r\n",
        BOM_UTF8 + RULE + b"\n",
    ],
)
def test_should_leave_a_file_that_has_the_rule(tmp_path: Path, content: bytes) -> None:
    put(tmp_path, content)

    message = sync(tmp_path)

    assert message == "Already up to date.\n"
    assert content_of(tmp_path) == content


def test_should_insert_the_rule_first_and_keep_the_other_lines(tmp_path: Path) -> None:
    before = b"# Mine\n*.png binary\n\n*.bat  text eol=crlf  "
    put(tmp_path, before)

    sync(tmp_path)

    assert content_of(tmp_path) == RULE + b"\n" + before


def test_should_not_count_a_comment_as_the_rule(tmp_path: Path) -> None:
    before = b"# * text=auto eol=lf\n"
    put(tmp_path, before)

    sync(tmp_path)

    assert content_of(tmp_path) == RULE + b"\n" + before


def test_should_keep_a_crlf_file_crlf(tmp_path: Path) -> None:
    before = b"*.png binary\r\n*.pdf binary\r\n"
    put(tmp_path, before)

    sync(tmp_path)

    assert content_of(tmp_path) == RULE + b"\r\n" + before


def test_should_keep_a_byte_order_mark_at_the_start(tmp_path: Path) -> None:
    put(tmp_path, BOM_UTF8 + b"*.png binary\n")

    sync(tmp_path)

    assert content_of(tmp_path) == BOM_UTF8 + RULE + b"\n*.png binary\n"


def test_building_the_program_does_not_write_anything(tmp_path: Path) -> None:
    GitAttributesRule().sync(tmp_path)

    assert not (tmp_path / ".gitattributes").exists()


@pytest.mark.parametrize("marker", ["pyproject.toml", "Dockerfile"])
def test_codex_sync_adds_the_rule_to_every_kind_of_project(
    tmp_path: Path, marker: str
) -> None:
    (tmp_path / marker).write_text("", encoding="utf-8")

    exit_code = Codex.target(tmp_path).sync(force=False).exit()

    assert exit_code == 0
    assert content_of(tmp_path) == RULE + b"\n"


def test_git_still_applies_a_more_specific_rule_after_ours(tmp_path: Path) -> None:
    git = shutil.which("git")
    assert git is not None
    put(tmp_path, b"*.bat text eol=crlf\n")
    sync(tmp_path)
    subprocess.run([git, "init", "--quiet"], cwd=tmp_path, check=True)

    checked = subprocess.run(
        [git, "check-attr", "eol", "--", "run.bat", "main.py"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    assert checked.stdout.splitlines() == ["run.bat: eol: crlf", "main.py: eol: lf"]
