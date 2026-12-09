"""Unit tests for ster.syntax_repair: the repairs ster is sure of, and reading what can be read of a broken file."""

from __future__ import annotations

import pytest

from ster import syntax_repair as sr
from ster.syntax_repair import SyntaxIssue
from tests.support.turtle_parse import parse_turtle

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

ISSUE_LINE = 7  # where the parser stops in the stray-prefix text below
SECOND_STATEMENT_LINE = 4
EXCERPT_ROWS = 4  # the line, its caret, and the two lines after it
BODY_WIDTH = 42  # the 40 characters of a window and the two marks that say it was cut

HEAD = "@prefix ex: <https://e.org/> .\n@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"


def _repaired(text: str, known: dict[str, str] | None = None) -> sr.Repaired:
    return sr.repair(text, parse_turtle, known)


# ── repairs ─────────────────────────────────────────────────────────────────


def test_a_stray_prefix_alone_on_a_line_is_deleted() -> None:
    text = HEAD + "ex:A a owl:Class .\n\nex:\n\nex:B a owl:Class .\n"

    done = _repaired(text)

    assert done.text == HEAD + "ex:A a owl:Class .\n\n\nex:B a owl:Class .\n"
    assert done.repairs == (sr.Repair("stray-name", "Delete the stray ex: on line 5", 5),)
    assert done.reads is True


def test_a_stray_iri_alone_on_a_line_is_deleted_too() -> None:
    text = HEAD + "ex:A a owl:Class .\n<https://e.org/x>\nex:B a owl:Class .\n"

    done = _repaired(text)

    assert done.text == HEAD + "ex:A a owl:Class .\nex:B a owl:Class .\n"
    assert [r.label for r in done.repairs] == ["Delete the stray <https://e.org/x> on line 4"]


def test_a_semicolon_where_a_statement_ends_becomes_a_full_stop() -> None:
    text = HEAD + "ex:A a owl:Class ;\nex:B a owl:Class .\n"

    done = _repaired(text)

    assert done.text == HEAD + "ex:A a owl:Class .\nex:B a owl:Class .\n"
    assert done.repairs == (
        sr.Repair("terminator", "Replace the ; at the end of line 3 with a .", 3),
    )


def test_a_full_stop_missing_before_the_next_statement_is_added() -> None:
    text = HEAD + 'ex:A a owl:Class ;\n    ex:p "x"\n\nex:B a owl:Class .\n'

    done = _repaired(text)

    assert done.text == HEAD + 'ex:A a owl:Class ;\n    ex:p "x" .\n\nex:B a owl:Class .\n'
    assert done.repairs == (sr.Repair("terminator", "Add the missing . at the end of line 4", 4),)


def test_a_slash_in_a_name_is_escaped() -> None:
    text = HEAD + "ex:A a owl:Class .\nex:a/b a owl:Class .\n"

    done = _repaired(text)

    assert done.text == HEAD + "ex:A a owl:Class .\nex:a\\/b a owl:Class .\n"
    assert done.repairs == (sr.Repair("escape", "Escape the / in ex:a/b", 4),)


def test_every_character_a_name_cannot_hold_is_escaped_one_after_the_other() -> None:
    done = _repaired(HEAD + "ex:A a ex:foo(1) .\n")

    assert done.text == HEAD + "ex:A a ex:foo\\(1\\) .\n"
    assert [r.kind for r in done.repairs] == ["escape", "escape"]
    assert done.reads is True


def test_a_prefix_that_is_not_declared_is_declared_after_the_other_declarations() -> None:
    text = HEAD + 'ex:A a owl:Class ; dc:title "x" .\n'

    done = _repaired(text)

    assert done.text == (
        HEAD
        + "@prefix dc: <http://purl.org/dc/elements/1.1/> .\n"
        + 'ex:A a owl:Class ; dc:title "x" .\n'
    )
    assert done.repairs == (sr.Repair("declare-prefix", "Declare the prefix dc:", 3),)


def test_what_the_project_says_a_prefix_stands_for_beats_the_vocabularies() -> None:
    text = HEAD + 'ex:A a owl:Class ; dc:title "x" .\n'

    done = _repaired(text, {"dc": "https://e.org/dc#"})

    assert "@prefix dc: <https://e.org/dc#> .\n" in done.text


def test_a_prefix_nobody_knows_is_not_declared() -> None:
    text = HEAD + 'ex:A a owl:Class ; zz:title "x" .\n'

    done = _repaired(text)

    assert done.text == text
    assert done.repairs == ()
    assert done.remaining is not None
    assert "zz:" in done.remaining.message


def test_a_prefix_is_declared_at_the_top_when_the_file_declares_none() -> None:
    text = 'ex:A ex:p "x" ; dc:title "y" .\n'

    done = _repaired("@prefix ex: <https://e.org/> .\n" + text.replace("ex:A", "ex:A"), None)

    assert done.text.splitlines()[1] == "@prefix dc: <http://purl.org/dc/elements/1.1/> ."


def test_a_literal_that_is_never_closed_is_not_repaired() -> None:
    text = HEAD + 'ex:A ex:p "abc .\nex:B a owl:Class .\n'

    done = _repaired(text)

    assert done.text == text
    assert done.repairs == ()
    assert done.reads is False


def test_a_text_that_reads_is_left_as_it_is() -> None:
    text = HEAD + "ex:A a owl:Class .\n"

    done = _repaired(text)

    assert done == sr.Repaired(text, (), None)
    assert done.reads is True


def test_two_mistakes_in_a_file_are_repaired_in_order() -> None:
    text = HEAD + "ex:A a owl:Class .\nex:\nex:B a owl:Class .\nex:\nex:C a owl:Class .\n"

    done = _repaired(text)

    assert done.text == HEAD + "ex:A a owl:Class .\nex:B a owl:Class .\nex:C a owl:Class .\n"
    assert [r.label for r in done.repairs] == [
        "Delete the stray ex: on line 4",
        "Delete the stray ex: on line 5",
    ]


def test_a_repair_that_moves_nothing_is_not_made() -> None:
    text = HEAD + "ex:A a owl:Class .\n\nex:\n\nex:B a owl:Class .\n"
    stuck = SyntaxIssue(5, 6, "Parser error: a is not a valid RDF object")

    done = sr.repair(text, lambda _t: stuck)

    assert done == sr.Repaired(text, (), stuck)


def test_a_repair_that_gets_the_parser_further_on_is_made_though_the_text_still_does_not_read() -> (
    None
):
    text = HEAD + "ex:A a owl:Class .\nex:\nex:B a owl:Class .\n"
    answers = iter([SyntaxIssue(5, 6, "x is not a valid RDF object"), SyntaxIssue(40, 1, "later")])

    done = sr.repair(text, lambda _t: next(answers))

    assert done.text == HEAD + "ex:A a owl:Class .\nex:B a owl:Class .\n"
    assert done.remaining == SyntaxIssue(40, 1, "later")
    assert done.reads is False


# ── reading what can be read ────────────────────────────────────────────────


def test_a_broken_statement_is_blanked_where_it_stands_and_the_rest_is_kept() -> None:
    text = HEAD + "ex:A a owl:Class .\n\nex:\n\nex:B a owl:Class .\nex:C a owl:Class .\n"

    kept = sr.skip_broken(text, parse_turtle)

    assert kept.complete is True
    assert kept.text.count("\n") == text.count("\n")  # every line is where it was
    assert "ex:B" not in kept.text
    assert "ex:C a owl:Class ." in kept.text
    assert parse_turtle(kept.text) is None
    (skip,) = kept.skips
    assert (skip.first_line, skip.last_line) == (5, 7)
    assert skip.issue.line == ISSUE_LINE


def test_a_statement_with_no_full_stop_takes_the_next_one_with_it() -> None:
    text = HEAD + 'ex:A ex:p "x"\nex:B a owl:Class .\nex:C a owl:Class .\n'

    kept = sr.skip_broken(text, parse_turtle)

    assert kept.complete is True
    assert "ex:A" not in kept.text
    assert "ex:B" not in kept.text
    assert "ex:C a owl:Class ." in kept.text
    assert [(s.first_line, s.last_line) for s in kept.skips] == [(3, 4)]


def test_a_literal_never_closed_is_skipped_with_the_statement_after_it() -> None:
    text = HEAD + 'ex:A ex:p "abc .\nex:B a owl:Class .\nex:C a owl:Class .\n'

    kept = sr.skip_broken(text, parse_turtle)

    assert kept.complete is True
    assert parse_turtle(kept.text) is None
    assert "ex:C a owl:Class ." in kept.text


def test_two_broken_statements_are_both_listed_in_the_order_of_the_file() -> None:
    text = (
        HEAD
        + "ex:A a owl:Class .\nex:\nex:B a owl:Class .\nex:\nex:C a owl:Class .\nex:D a owl:Class .\n"
    )

    kept = sr.skip_broken(text, parse_turtle)

    assert [(s.first_line, s.last_line) for s in kept.skips] == [(4, 5), (6, 7)]
    assert "ex:D a owl:Class ." in kept.text


def test_a_text_that_reads_has_nothing_skipped() -> None:
    text = HEAD + "ex:A a owl:Class .\n"

    assert sr.skip_broken(text, parse_turtle) == sr.Skipped(text, (), True)


def test_with_no_full_stop_after_the_error_everything_from_its_line_is_left_out() -> None:
    text = HEAD + 'ex:A a owl:Class .\nex:B a owl:Class ;\n    ex:p "x"\n'

    kept = sr.skip_broken(text, parse_turtle)

    assert kept.complete is False
    assert kept.text.count("\n") == text.count("\n")
    assert "ex:A a owl:Class ." in kept.text
    assert "ex:B" not in kept.text
    assert len(kept.skips) == 1
    assert kept.skips[0].first_line == SECOND_STATEMENT_LINE


def test_a_file_with_more_broken_statements_than_the_limit_gives_up_and_says_so() -> None:
    text = HEAD + "ex:\nex:B a owl:Class .\n" * (sr.MAX_STEPS + 10)

    kept = sr.skip_broken(text, parse_turtle)

    assert kept.complete is False
    assert len(kept.skips) == sr.MAX_STEPS + 1  # the limit's worth, and the rest cut off in one
    assert parse_turtle(kept.text) is None
    assert kept.skips[-1].last_line == text.count("\n") + 1


@pytest.mark.parametrize(
    "text",
    [
        HEAD + 'ex:A ex:p "not a statement end. Really" .\nex:B a owl:Class .\n',
        HEAD + "ex:A ex:p <https://e.org/a.b> .\nex:B a owl:Class .\n",
        HEAD + 'ex:A ex:p """a.\n\nb.""" .\nex:B a owl:Class .\n',
        HEAD + "ex:A ex:p 2.5 .\nex:B a owl:Class .\n",
        HEAD + "# a comment. with a stop.\nex:A a owl:Class .\nex:B a owl:Class .\n",
    ],
    ids=["string", "iri", "long-string", "decimal", "comment"],
)
def test_a_full_stop_inside_a_string_an_iri_a_number_or_a_comment_ends_no_statement(
    text: str,
) -> None:
    broken = text + "ex:\nex:C a owl:Class .\nex:D a owl:Class .\n"

    kept = sr.skip_broken(broken, parse_turtle)

    assert kept.complete is True
    assert "ex:B" in kept.text or "ex:A" in kept.text
    assert "ex:D a owl:Class ." in kept.text
    assert parse_turtle(kept.text) is None


# ── showing the change, and the prefixes a project declares ─────────────────


def test_the_change_is_shown_as_a_unified_diff() -> None:
    before = "a\nb\nc\nd\n"
    after = "a\nc\nd\n"

    assert (
        sr.diff(before, after, "x.ttl") == "--- x.ttl\n+++ x.ttl\n@@ -1,4 +1,3 @@\n a\n-b\n c\n d\n"
    )


def test_nothing_changed_is_an_empty_diff() -> None:
    assert sr.diff("a\n", "a\n", "x.ttl") == ""


def test_the_prefixes_a_text_declares_are_read_by_name() -> None:
    text = (
        "@prefix ex: <https://e.org/> .\n@PREFIX dc:   <https://e.org/dc#> .\n@prefix : <https://e.org/d/> .\n"
        "# @prefix no: <https://e.org/no> .\n"
    )

    assert sr.declared_prefixes(text) == {
        "ex": "https://e.org/",
        "dc": "https://e.org/dc#",
        "": "https://e.org/d/",
    }


# ── the lines around an error ───────────────────────────────────────────────

LINES = "\n".join(f"line {n}" for n in range(1, 13))


def test_the_lines_around_an_error_are_numbered_with_the_line_marked_and_a_caret() -> None:
    assert sr.excerpt(LINES, 6, 3) == (
        "  4 | line 4\n  5 | line 5\n> 6 | line 6\n    |   ^\n  7 | line 7\n  8 | line 8"
    )


def test_the_numbers_are_aligned_when_they_have_more_digits() -> None:
    shown = sr.excerpt(LINES, 10, 1).splitlines()

    assert shown[0] == "   8 | line 8"
    assert shown[2] == "> 10 | line 10"
    assert shown[3] == "     | ^"
    assert shown[-1] == "  12 | line 12"


def test_the_excerpt_stops_at_the_first_and_the_last_line() -> None:
    assert sr.excerpt("a\nb\nc", 1, 1).splitlines()[0] == "> 1 | a"
    assert sr.excerpt("a\nb\nc", 3, 1).splitlines()[-1] == "    | ^"
    assert len(sr.excerpt("a\nb\nc", 1, 1).splitlines()) == EXCERPT_ROWS


def test_a_very_long_line_is_shown_around_the_column_with_the_cut_ends_marked() -> None:
    row = "".join(chr(97 + i % 26) for i in range(300))

    shown = sr.excerpt(row, 1, 150, width=40).splitlines()

    assert shown[0].startswith("> 1 | …") and shown[0].endswith("…")
    body = shown[0].removeprefix("> 1 | ")
    assert len(body) == BODY_WIDTH
    assert (
        body[shown[1].index("^") - len("  1 | ") - 0] == row[149]
    )  # the caret is under the column


def test_a_line_that_is_short_enough_is_shown_whole_and_the_caret_is_under_the_column() -> None:
    shown = sr.excerpt("ex:a a ex:b .", 1, 6).splitlines()

    assert shown == ["> 1 | ex:a a ex:b .", "    |      ^"]
