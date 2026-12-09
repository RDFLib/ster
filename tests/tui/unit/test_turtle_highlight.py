"""What the Turtle highlighter marks, by column, for each kind of token."""

from __future__ import annotations

import pytest

from ster.tui.turtle_highlight import spans

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

_DELIM, _KEYWORD, _STRING, _TYPE = "punctuation.delimiter", "keyword", "string", "type"


def _named(line: str) -> list[tuple[str, str]]:
    """(text, highlight) for every token of *line*."""
    return [(line[s:e], name) for s, e, name in spans(line)]


def test_a_statement_is_marked_token_by_token() -> None:
    assert _named('ex:Wheel a owl:Class ; rdfs:label "Wheel"@en .') == [
        ("ex:Wheel", _TYPE),
        ("a", _KEYWORD),
        ("owl:Class", _TYPE),
        (";", _DELIM),
        ("rdfs:label", _TYPE),
        ('"Wheel"', _STRING),
        ("@en", "constant"),
        (".", _DELIM),
    ]


@pytest.mark.parametrize("directive", ["@prefix", "@base", "PREFIX", "prefix", "BASE"])
def test_directives_are_keywords(directive: str) -> None:
    marks = _named(f"{directive} ex: <https://e.org/> .")

    assert marks[0] == (directive, _KEYWORD)
    assert ("<https://e.org/>", "link.uri") in marks


def test_a_comment_runs_to_the_end_of_the_line_and_hides_what_is_inside_it() -> None:
    assert _named('ex:a ex:b "x" . # a "quoted" <thing>') == [
        ("ex:a", _TYPE),
        ("ex:b", _TYPE),
        ('"x"', _STRING),
        (".", _DELIM),
        ('# a "quoted" <thing>', "comment"),
    ]


@pytest.mark.parametrize("literal", ['"a \\" b"', "'single'", '"""three"""', "'''three'''"])
def test_every_way_of_quoting_a_string_is_one_string(literal: str) -> None:
    assert _named(f"ex:a ex:b {literal} .")[2] == (literal, _STRING)


def test_numbers_booleans_datatypes_and_blank_nodes() -> None:
    assert _named('ex:a ex:b -1.5e3, true, "1"^^xsd:integer, _:b1 .') == [
        ("ex:a", _TYPE),
        ("ex:b", _TYPE),
        ("-1.5e3", "number"),
        (",", _DELIM),
        ("true", _KEYWORD),
        (",", _DELIM),
        ('"1"', _STRING),
        ("^^", "operator"),
        ("xsd:integer", _TYPE),
        (",", _DELIM),
        ("_:b1", "variable.builtin"),
        (".", _DELIM),
    ]


def test_brackets_and_collections_are_punctuation() -> None:
    brackets = [t for t, n in _named("ex:a ex:b [ ex:c (1 2) ] .") if n == "punctuation.bracket"]

    assert brackets == ["[", "(", ")", "]"]


def test_a_word_that_is_not_a_keyword_is_left_unmarked() -> None:
    assert _named("hello") == []


def test_a_line_with_nothing_to_mark_has_no_spans() -> None:
    assert spans("   ") == []
