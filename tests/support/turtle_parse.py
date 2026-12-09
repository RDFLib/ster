"""The Rust parser as a ``parse`` function for ster.syntax_repair: None when a text reads, else its first issue."""

from __future__ import annotations

import io

import pyoxigraph

from ster.syntax_repair import SyntaxIssue


def parse_turtle(text: str) -> SyntaxIssue | None:
    try:
        for _quad in pyoxigraph.parse(
            io.BytesIO(text.encode("utf-8")), format=pyoxigraph.RdfFormat.TURTLE, lenient=True
        ):
            pass
    except SyntaxError as exc:
        return SyntaxIssue(exc.lineno or 1, exc.offset or 1, str(exc.msg), exc.end_offset)
    return None
