"""The rows the window of syntax problems shows, and why an edit is refused when statements were left out."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import syntax_repair as sr
from ster.core.ports import FileDiagnosis
from ster.model import LoadProblem, Taxonomy
from ster.tui.app import OntologyApp
from ster.tui.app._constants import _READ_ONLY_MESSAGE
from ster.tui.app._syntax_problems import row_of, rows_of
from ster.tui.syntax_problems_modal import LIST, LOAD, SyntaxProblemsModal

from .test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

TEXT = "a\nb\nc\nd\ne\n"
TWO_REPAIRS = 2
ISSUE = sr.SyntaxIssue(3, 2, "Parser error at line 3 column 2: bad")
MAIN = Path("/p/main.ttl")
OTHER = Path("/p/other.ttl")


def _diagnosis(path: Path, editable: bool, repaired: sr.Repaired | None = None) -> FileDiagnosis:
    return FileDiagnosis(path, editable, ISSUE, TEXT, repaired or sr.Repaired(TEXT, (), ISSUE))


def test_a_row_names_the_file_the_place_the_words_and_the_lines_around() -> None:
    row = row_of(_diagnosis(MAIN, True))

    assert (
        row.path,
        row.editable,
        row.place.first_line,
        row.place.last_line,
        row.place.column,
    ) == (
        MAIN,
        True,
        3,
        3,
        2,
    )
    assert row.message == ISSUE.message
    assert row.excerpt == sr.excerpt(TEXT, 3, 2)
    assert row.repairs == ()
    assert row.note == ""


def test_a_row_lists_the_repairs_and_says_where_the_file_still_stops_after_them() -> None:
    repaired = sr.Repaired(
        TEXT,
        (sr.Repair("stray-name", "Delete the stray ex: on line 2", 2),),
        sr.SyntaxIssue(9, 1, "next problem"),
    )

    row = row_of(_diagnosis(MAIN, True, repaired))

    assert row.repairs == ("Delete the stray ex: on line 2",)
    assert row.note == "After these repairs the file still stops at line 9, column 1: next problem"


def test_a_row_has_no_note_when_the_repairs_make_the_file_read() -> None:
    repaired = sr.Repaired(TEXT, (sr.Repair("escape", "Escape the /", 2),), None)

    assert row_of(_diagnosis(MAIN, True, repaired)).note == ""


def test_what_was_left_out_gets_one_row_each_with_the_repairs_on_the_first_row_of_its_file() -> (
    None
):
    repaired = sr.Repaired(
        TEXT, (sr.Repair("stray-name", "Delete the stray ex: on line 2", 2),), None
    )
    problems = [
        LoadProblem(MAIN, 2, 3, 2, "first"),
        LoadProblem(MAIN, 5, 5, 1, "second", to_end=True),
        LoadProblem(OTHER, 1, 4, 1, "whole", whole_file=True),
    ]

    rows = rows_of(problems, [_diagnosis(MAIN, True, repaired), _diagnosis(OTHER, False)])

    assert [(r.path.name, r.place.first_line, r.place.last_line, r.editable) for r in rows] == [
        ("main.ttl", 2, 3, True),
        ("main.ttl", 5, 5, True),
        ("other.ttl", 1, 4, False),
    ]
    assert [r.repairs for r in rows] == [("Delete the stray ex: on line 2",), (), ()]
    assert rows[0].note == ""
    assert (
        rows[1].note
        == "No full stop follows it, so everything from here to the end of the file is left out."
    )
    assert (
        rows[2].note
        == "The whole file is left out: its format cannot be read statement by statement."
    )
    assert rows[0].excerpt == sr.excerpt(TEXT, 2, 2)


def test_a_statement_whose_file_reads_now_has_a_row_with_no_excerpt() -> None:
    rows = rows_of([LoadProblem(MAIN, 2, 3, 2, "first")], [])

    assert (rows[0].excerpt, rows[0].editable, rows[0].repairs) == ("", False, ())


@pytest.mark.parametrize(
    ("mode", "word"), [(LOAD, "cannot open this project"), (LIST, "left out so that the rest")]
)
def test_the_window_says_why_it_is_there(mode: str, word: str) -> None:
    rows = [row_of(_diagnosis(MAIN, True))]

    assert word in SyntaxProblemsModal(rows, [], mode)._intro()


def test_the_window_counts_the_repairs_of_the_editable_files_only() -> None:
    repaired = sr.Repaired(TEXT, (sr.Repair("a", "x", 1), sr.Repair("b", "y", 2)), None)
    rows = [
        row_of(_diagnosis(MAIN, True, repaired)),
        row_of(_diagnosis(OTHER, False, repaired)),  # a file ster only reads: never counted
    ]

    assert SyntaxProblemsModal(rows, []).repair_count == TWO_REPAIRS


# ── why an edit is refused ──────────────────────────────────────────────────


def _app_with(problems: list[LoadProblem]) -> OntologyApp:
    app = OntologyApp(None, source="demo.ttl", path=DEMO)
    app.tax = Taxonomy(load_problems=problems)
    return app


def test_an_edit_is_refused_with_the_reason_when_statements_of_the_file_were_left_out() -> None:
    app = _app_with([LoadProblem(DEMO, 2, 3, 1, "x"), LoadProblem(DEMO, 7, 7, 1, "y")])

    assert app._read_only_message() == (
        f"Read-only: 2 statement(s) of {DEMO.name} could not be read, and saving would delete them. "
        "Fix the file first (press !)."
    )


def test_the_usual_reason_stays_when_only_a_file_ster_reads_had_statements_left_out() -> None:
    app = _app_with([LoadProblem(Path("/elsewhere/other.ttl"), 2, 3, 1, "x")])

    assert app._read_only_message() == _READ_ONLY_MESSAGE


def test_the_usual_reason_stays_when_nothing_was_left_out() -> None:
    assert _app_with([])._read_only_message() == _READ_ONLY_MESSAGE
