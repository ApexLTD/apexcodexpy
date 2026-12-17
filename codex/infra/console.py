from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable


def make_output_resilient(streams: Iterable[Any] | None = None) -> None:
    """
    Make writing to the standard streams safe for any text.

    Reports use symbols such as the check mark and external tools may print
    arbitrary Unicode. Redirected streams on Windows default to a legacy code
    page (for example cp1252) that cannot encode them, which crashes the CLI
    with a UnicodeEncodeError. Streams that are not UTF-8 are switched to UTF-8,
    replacing whatever still cannot be encoded.
    """
    for stream in streams or (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")

        if reconfigure is not None and encoding != "utf8":
            reconfigure(encoding="utf-8", errors="replace")
