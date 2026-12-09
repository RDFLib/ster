"""The edges of the edited-Turtle checks that the scenarios leave: positions, surface forms, short names."""

from __future__ import annotations

import pytest
from rdflib.plugins.parsers.notation3 import BadSyntax

from ster.source_edit import (
    Diagnostic,
    _diagnostic,
    _short,
    _surface_forms,
    count_changes,
    foreign_diagnostics,
    foreign_subjects,
    parse_turtle,
)

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

PREFIX = "@prefix ex: <https://example.org/gear#> .\n"
WHEEL = "https://example.org/gear#Wheel"
_URN = "urn:a"
_URN_STATEMENT = "<urn:a> <urn:p> 1 ."


def test_an_empty_text_parses_to_an_empty_graph() -> None:
    parsed = parse_turtle("")

    assert parsed.ok and len(parsed.graph) == 0 and parsed.diagnostics == ()  # type: ignore[arg-type]


def test_a_diagnostic_never_points_past_the_last_line() -> None:
    parsed = parse_turtle(PREFIX + "ex:a ex:b")

    (diagnostic,) = parsed.diagnostics
    assert 1 <= diagnostic.line <= len(PREFIX.splitlines()) + 1
    assert isinstance(diagnostic, Diagnostic) and diagnostic.column == 1


def test_the_message_of_a_diagnostic_is_the_parsers_reason() -> None:
    parsed = parse_turtle("ex:a ex:b ex:c .")

    (diagnostic,) = parsed.diagnostics
    assert "not bound" in diagnostic.message


def test_counts_are_added_then_removed_and_zero_for_the_same_graph() -> None:
    before = parse_turtle(PREFIX + 'ex:Wheel ex:p "1", "2" .').graph
    after = parse_turtle(PREFIX + 'ex:Wheel ex:p "2", "3", "4" .').graph

    assert count_changes(before, after) == (2, 1)  # type: ignore[arg-type]
    assert count_changes(before, before) == (0, 0)  # type: ignore[arg-type]


def test_only_other_iri_subjects_are_foreign_and_blank_nodes_are_not() -> None:
    text = PREFIX + 'ex:Wheel ex:part [ ex:name "rim" ] .\nex:Axle ex:q "y" .\nex:Bolt ex:q "z" .'
    graph = parse_turtle(text).graph

    assert foreign_subjects(graph, WHEEL) == [  # type: ignore[arg-type]
        "https://example.org/gear#Axle",
        "https://example.org/gear#Bolt",
    ]


def test_a_foreign_subject_is_found_on_its_line_whichever_way_it_is_written() -> None:
    text = PREFIX + "ex:Wheel ex:p 1 .\n<https://example.org/gear#Axle> ex:q 2 .\nex:Bolt ex:q 3 ."
    graph = parse_turtle(text).graph

    lines = {d.line: d.message for d in foreign_diagnostics(graph, WHEEL, text)}  # type: ignore[arg-type]

    assert set(lines) == {3, 4}
    assert "Axle" in lines[3] and "Bolt" in lines[4]
    assert all(m.startswith("This pane edits Wheel only;") for m in lines.values())


def test_a_foreign_subject_that_cannot_be_placed_is_flagged_on_the_first_line() -> None:
    text = (
        PREFIX + "ex:Wheel ex:p 1 ;\n    ex:q 2 .\n  ex:Axle ex:r 3 ."
    )  # indented: not at a line start
    graph = parse_turtle(text).graph

    (diagnostic,) = foreign_diagnostics(graph, WHEEL, text)  # type: ignore[arg-type]

    assert diagnostic.line == 1


def test_a_subject_without_a_namespace_is_named_by_its_whole_iri() -> None:
    text = _URN_STATEMENT
    graph = parse_turtle(text).graph

    (diagnostic,) = foreign_diagnostics(graph, WHEEL, text)  # type: ignore[arg-type]

    assert _URN in diagnostic.message


def test_a_statement_never_closed_is_reported_on_the_last_line() -> None:
    parsed = parse_turtle(PREFIX + "ex:a ex:b")

    assert parsed.diagnostics == (
        Diagnostic(2, 1, "the text ends before the statement is finished"),
    )


# ── the parts that parsing real errors does not reach ────────────────────────────────────────────────


class _Error(BadSyntax):
    """A parse error saying exactly what a test needs it to say."""

    def __init__(self, said: str, why: str) -> None:
        super().__init__("", 0, "", 0, why)
        self._said = said

    def __str__(self) -> str:
        return self._said


@pytest.mark.parametrize(
    ("said", "text", "line"),
    [
        ("at line 3 of <>", "a\nb\nc\nd", 3),  # as the parser said it
        ("at line 0 of <>", "a\nb", 1),  # never before the first line
        ("at line 99 of <>", "a\nb\nc", 3),  # never past the last
        ("at line 4 of <>", "", 1),  # an empty text has one line
        ("something else", "a\nb", 1),  # no line given: the first
    ],
)
def test_a_diagnostic_line_is_the_parsers_clamped_to_the_text(
    said: str, text: str, line: int
) -> None:
    assert _diagnostic(_Error(said, "boom"), text).line == line


def test_a_diagnostic_says_why_and_has_a_column() -> None:
    assert _diagnostic(_Error("at line 1", "unexpected `;`"), "a") == Diagnostic(
        1, 1, "unexpected `;`"
    )


def test_a_diagnostic_without_a_reason_still_says_something() -> None:
    assert _diagnostic(_Error("at line 1", ""), "a").message == "syntax error"


@pytest.mark.parametrize(
    ("iri", "short"),
    [
        (WHEEL, "Wheel"),
        ("https://example.org/parts/Bolt", "Bolt"),
        ("https://example.org/a#b/c", "c"),  # the # first, then the last /
        (
            "https://example.org/dir/",
            "https://example.org/dir/",
        ),  # nothing after the last /: the whole IRI
        (_URN, _URN),
    ],
)
def test_an_iri_is_shortened_to_its_last_part(iri: str, short: str) -> None:
    assert _short(iri) == short


def test_a_subject_can_be_written_as_an_iri_or_as_a_name_in_a_bound_prefix() -> None:
    graph = parse_turtle(PREFIX + "ex:a ex:b 1 .").graph

    assert _surface_forms(graph, "https://example.org/gear#Axle") == (  # type: ignore[arg-type]
        "<https://example.org/gear#Axle>",
        "ex:Axle",
    )


def test_a_subject_in_an_unbound_namespace_is_written_only_as_an_iri() -> None:
    graph = parse_turtle(PREFIX + "ex:a ex:b 1 .").graph

    assert _surface_forms(graph, "https://other.org/x#Axle") == ("<https://other.org/x#Axle>",)  # type: ignore[arg-type]
