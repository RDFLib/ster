"""A file that cannot be read says which file it is and where, in the parser's own words.

Regression: ster said "Unable to load corpus.ttl" when the broken file was another one read with it, and the
text it showed came from rdflib: a byte-string excerpt, the caret shifted by every accented character before it.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from ster import store
from ster.exceptions import FileParseError
from tests.support.broken_turtle import GOOD, STRAY

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def _write(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_context_file_that_cannot_be_read_is_named_and_not_the_file_opened(
    tmp_path: Path,
) -> None:
    main = _write(tmp_path, "corpus.ttl", GOOD)
    broken = _write(tmp_path, "comparison.ttl", STRAY)

    with pytest.raises(FileParseError) as raised:
        store.load(main, context=[broken])

    assert raised.value.path == broken


def test_the_file_opened_is_named_when_it_is_the_broken_one(tmp_path: Path) -> None:
    broken = _write(tmp_path, "comparison.ttl", STRAY)

    with pytest.raises(FileParseError) as raised:
        store.load(broken)

    assert raised.value.path == broken


@pytest.mark.parametrize("which", ["main", "context"])
def test_the_reason_gives_the_line_and_column_of_the_parser(tmp_path: Path, which: str) -> None:
    good = _write(tmp_path, "good.ttl", GOOD)
    broken = _write(tmp_path, "comparison.ttl", STRAY)
    args = (broken, []) if which == "main" else (good, [broken])

    with pytest.raises(FileParseError) as raised:
        store.load(args[0], context=args[1])

    # `ex:C a …` is on line 8: the accented characters before it do not move it.
    assert raised.value.reason.startswith("Parser error at line 8 column ")
    assert "a is not a valid RDF object" in raised.value.reason


@pytest.mark.parametrize("which", ["main", "context"])
def test_the_line_is_given_once_not_repeated_in_brackets(tmp_path: Path, which: str) -> None:
    good = _write(tmp_path, "good.ttl", GOOD)
    broken = _write(tmp_path, "comparison.ttl", STRAY)
    args = (broken, []) if which == "main" else (good, [broken])

    with pytest.raises(FileParseError) as raised:
        store.load(args[0], context=args[1])

    assert raised.value.reason == "Parser error at line 8 column 6: a is not a valid RDF object"


def test_an_error_is_copied_with_its_file_and_reason() -> None:
    again = copy.copy(FileParseError(Path("/p/x.ttl"), "bad at line 2"))

    assert (again.path, again.reason, str(again)) == (
        Path("/p/x.ttl"),
        "bad at line 2",
        "x.ttl: bad at line 2",
    )


def test_the_reason_is_not_a_byte_string_excerpt(tmp_path: Path) -> None:
    good = _write(tmp_path, "good.ttl", GOOD)
    broken = _write(tmp_path, "comparison.ttl", STRAY)

    with pytest.raises(FileParseError) as raised:
        store.load(good, context=[broken])

    assert "b'" not in raised.value.reason
    assert "<>" not in raised.value.reason
    assert "\\xc3" not in raised.value.reason


def test_the_message_starts_with_the_file_name(tmp_path: Path) -> None:
    broken = _write(tmp_path, "comparison.ttl", STRAY)

    with pytest.raises(FileParseError) as raised:
        store.load(broken)

    assert str(raised.value) == f"comparison.ttl: {raised.value.reason}"


def test_a_format_the_rust_parser_does_not_read_still_gets_a_reason(tmp_path: Path) -> None:
    good = _write(tmp_path, "good.ttl", GOOD)
    broken = _write(tmp_path, "data.jsonld", '{"@id": ')

    with pytest.raises(FileParseError) as raised:
        store.load(good, context=[broken])

    assert raised.value.path == broken
    assert raised.value.reason.strip() != ""


def test_a_file_that_is_missing_is_not_called_a_syntax_error(tmp_path: Path) -> None:
    good = _write(tmp_path, "good.ttl", GOOD)

    with pytest.raises(OSError):  # noqa: PT011  # FileNotFoundError, whichever the platform raises
        store.load(good, context=[tmp_path / "nowhere.ttl"])
