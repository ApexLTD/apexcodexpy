import io

import pytest

from codex.infra.console import make_output_resilient


def _legacy_stream() -> tuple[io.BytesIO, io.TextIOWrapper]:
    raw = io.BytesIO()

    return raw, io.TextIOWrapper(raw, encoding="cp1252", write_through=True)


def test_legacy_code_page_cannot_encode_report_symbols() -> None:
    _, stream = _legacy_stream()

    with pytest.raises(UnicodeEncodeError):
        stream.write("✅ Ruff passed!")


def test_legacy_stream_is_switched_to_utf8() -> None:
    raw, stream = _legacy_stream()

    make_output_resilient([stream])
    stream.write("✅ Ruff passed!")

    assert raw.getvalue() == "✅ Ruff passed!".encode()


def test_utf8_stream_is_left_alone() -> None:
    stream = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")

    make_output_resilient([stream])

    assert stream.encoding == "utf-8"


def test_streams_without_reconfigure_are_ignored() -> None:
    make_output_resilient([io.StringIO()])
