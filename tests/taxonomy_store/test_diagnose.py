"""Which files of a project do not read, and what is sure to repair them; and writing a repair beside a backup."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.store import _diagnose
from tests.support.broken_turtle import GOOD, PREFIXES, STRAY
from tests.support.turtle_parse import parse_turtle

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests


def _write(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return path


def test_a_project_whose_files_all_read_has_no_diagnosis(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "other.ttl", GOOD)

    assert _diagnose.diagnose(main, [other]) == []


def test_every_file_at_fault_is_diagnosed_the_editable_one_first(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY)
    other = _write(tmp_path, "other.ttl", STRAY)

    found = _diagnose.diagnose(main, [other])

    assert [(d.path, d.editable) for d in found] == [(main, True), (other, False)]
    assert all((d.issue.line, d.issue.column) == (8, 6) for d in found)
    assert all(d.original == STRAY for d in found)


def test_the_editable_file_is_given_the_repairs_that_are_sure(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY)

    (found,) = _diagnose.diagnose(main)

    assert [r.label for r in found.repaired.repairs] == ["Delete the stray ex: on line 6"]
    assert parse_turtle(found.repaired.text) is None
    assert found.original == STRAY  # the diagnosis changes nothing


def test_a_file_ster_only_reads_is_never_given_a_repair(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "other.ttl", STRAY)

    (found,) = _diagnose.diagnose(main, [other])

    assert found.editable is False
    assert found.repaired.repairs == ()
    assert found.repaired.text == STRAY
    assert found.repaired.reads is False


def test_a_prefix_is_declared_as_another_file_of_the_project_declares_it(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", PREFIXES + 'ex:A a owl:Class ; dc:title "x" .\n')
    other = _write(tmp_path, "other.ttl", "@prefix dc: <https://e.org/dc#> .\n" + GOOD)

    (found,) = _diagnose.diagnose(main, [other])

    assert "@prefix dc: <https://e.org/dc#> ." in found.repaired.text


def test_a_file_that_is_not_turtle_is_diagnosed_at_its_first_line_with_no_repair(
    tmp_path: Path,
) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)
    other = _write(tmp_path, "data.jsonld", '{"@id": ')

    (found,) = _diagnose.diagnose(main, [other])

    assert (found.path, found.issue.line, found.issue.column) == (other, 1, 1)
    assert found.issue.message != ""
    assert found.repaired.repairs == ()


def test_a_file_that_is_not_there_is_not_a_syntax_error(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", GOOD)

    assert _diagnose.diagnose(main, [tmp_path / "nowhere.ttl"]) == []


# ── writing a repair ────────────────────────────────────────────────────────


def test_a_repair_is_written_beside_a_backup_of_the_file_as_it_was(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY)

    backup = _diagnose.write_repaired(main, GOOD)

    assert backup == tmp_path / "main.ttl.bak"
    assert backup.read_text(encoding="utf-8") == STRAY
    assert main.read_text(encoding="utf-8") == GOOD


def test_a_backup_that_exists_is_never_overwritten(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY)
    _diagnose.write_repaired(main, GOOD + "# first\n")

    second = _diagnose.write_repaired(main, GOOD + "# second\n")
    third = _diagnose.write_repaired(main, GOOD + "# third\n")

    assert (tmp_path / "main.ttl.bak").read_text(encoding="utf-8") == STRAY  # the oldest stays
    assert second.name == "main.ttl.bak2"
    assert second.read_text(encoding="utf-8") == GOOD + "# first\n"
    assert third.name == "main.ttl.bak3"


def test_no_temp_file_is_left_beside_the_repaired_file(tmp_path: Path) -> None:
    main = _write(tmp_path, "main.ttl", STRAY)

    _diagnose.write_repaired(main, GOOD)

    assert sorted(p.name for p in tmp_path.iterdir()) == ["main.ttl", "main.ttl.bak"]
