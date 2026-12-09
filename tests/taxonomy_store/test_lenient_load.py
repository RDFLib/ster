"""Opening a project whose files do not all read: what is left out, what is listed, and what cannot be saved."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster import store
from ster.exceptions import FileParseError, UnreadStatementsError
from ster.model import LoadProblem
from ster.store._graph_io import skipping_broken_statements
from ster.store._load_save import _native_or_named
from tests.support.broken_turtle import GOOD, KEPT, STRAY

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

EX = "https://example.org/"
CUT_AT_LINE = 5
SKIPPED = 2
WHAT_READS = 4  # B's class and label, then the kept class and its label


def _write(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_context_file_is_read_without_its_broken_statement_and_the_statement_is_listed(
    tmp_path: Path,
) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "other.ttl", STRAY + KEPT)

    taxonomy = store.load(main, context=[other], skip_broken=True)

    assert EX + "Kept" in taxonomy.owl_classes
    assert EX + "B" in taxonomy.owl_classes  # the statement before the broken one is kept
    assert EX + "C" not in taxonomy.owl_classes  # the one the stray prefix swallowed is not
    assert taxonomy.load_problems == [
        LoadProblem(
            other,
            6,
            8,
            6,
            "Parser error at line 8 column 6: a is not a valid RDF object",
        )
    ]


def test_the_editable_file_is_read_without_its_broken_statement_too(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY + KEPT)

    taxonomy = store.load(main, skip_broken=True)

    assert EX + "Kept" in taxonomy.owl_classes
    assert [(p.path, p.first_line, p.last_line) for p in taxonomy.load_problems] == [(main, 6, 8)]


def test_without_the_option_a_file_that_does_not_read_still_raises(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "other.ttl", STRAY)

    with pytest.raises(FileParseError) as raised:
        store.load(main, context=[other])

    assert raised.value.path == other


def test_a_project_that_reads_has_nothing_listed(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)

    assert store.load(main, skip_broken=True).load_problems == []


def test_with_no_full_stop_after_the_error_the_rest_of_the_file_is_left_out_and_says_so(
    tmp_path: Path,
) -> None:
    text = GOOD + 'ex:B a owl:Class ;\n    rdfs:label "B"@en\n'
    main = _write(tmp_path, "main.ttl", text)

    taxonomy = store.load(main, skip_broken=True)

    (problem,) = taxonomy.load_problems
    assert problem.to_end is True
    assert problem.first_line == CUT_AT_LINE
    assert EX + "A" in taxonomy.owl_classes


def test_a_file_that_is_not_turtle_is_left_out_whole_and_listed(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "data.jsonld", '{"@id": ')

    taxonomy = store.load(main, context=[other], skip_broken=True)

    (problem,) = taxonomy.load_problems
    assert (problem.path, problem.whole_file, problem.first_line) == (other, True, 1)
    assert EX + "A" in taxonomy.owl_classes


def test_a_lenient_load_is_not_kept_for_the_next_one(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY)
    store.load(main, skip_broken=True)

    with pytest.raises(FileParseError):  # a cached copy would have hidden it
        store.load(main)


def test_a_file_read_without_some_of_its_statements_cannot_be_saved(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY + KEPT)
    taxonomy = store.load(main, skip_broken=True)

    with pytest.raises(UnreadStatementsError) as raised:
        store.save(taxonomy, main)

    assert (raised.value.path, raised.value.count) == (main, 1)
    assert "saving would delete them" in str(raised.value)
    assert main.read_text(encoding="utf-8") == STRAY + KEPT  # nothing was written


def test_the_count_in_the_refusal_is_plural_when_there_are_several(tmp_path: Path) -> None:
    text = GOOD + "ex:\nex:B a owl:Class .\nex:\nex:C a owl:Class .\nex:D a owl:Class .\n"
    main = _write(tmp_path, "main.ttl", text)
    taxonomy = store.load(main, skip_broken=True)

    with pytest.raises(UnreadStatementsError) as raised:
        store.save(taxonomy, main)

    assert raised.value.count == SKIPPED
    assert "2 statements" in str(raised.value)


def test_a_file_ster_only_reads_does_not_stop_the_editable_one_from_being_saved(
    tmp_path: Path,
) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "other.ttl", STRAY)
    taxonomy = store.load(main, context=[other], skip_broken=True)

    store.save(taxonomy, main)  # must not raise

    assert other.read_text(encoding="utf-8") == STRAY  # the file ster only reads was not touched


def test_an_unlocked_file_read_without_some_of_its_statements_cannot_be_saved_either(
    tmp_path: Path,
) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "other.ttl", STRAY)
    taxonomy = store.load(main, context=[other], unlock=[other], skip_broken=True)

    with pytest.raises(UnreadStatementsError):
        store.save(taxonomy, main)


def test_the_statements_that_read_are_gathered_when_a_turtle_file_is_cut(tmp_path: Path) -> None:
    path = _write(tmp_path, "other.ttl", STRAY + KEPT)
    triples: list = ["left by the failed attempt"]

    with skipping_broken_statements() as problems:
        read = _native_or_named("turtle", path, triples)

    assert read is not None
    assert "left by the failed attempt" not in triples
    assert len(triples) == WHAT_READS
    assert len(problems) == 1


def test_a_file_that_is_not_turtle_is_not_cut_by_statements(tmp_path: Path) -> None:
    path = _write(tmp_path, "broken.nt", "<https://example.org/a> <https://example.org/p>\n")

    with skipping_broken_statements() as problems:
        read = _native_or_named("nt", path, [])

    assert read is None
    assert problems == []  # the caller lists the whole file, once, when the other reader fails too
