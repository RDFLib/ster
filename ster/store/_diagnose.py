"""Finding out which files of a project cannot be read, why, and what ster is sure how to repair; and writing a repair.

The reading is :mod:`ster.syntax_repair`'s, given the Rust parser as its ``parse``; this module reads the files and
knows which one is editable. It changes nothing on disk until :func:`write_repaired` is called with a text the
person has seen as a diff.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from .. import syntax_repair
from ..core.ports import FileDiagnosis
from ._format import _detect_format
from ._graph_io import turtle_issue
from ._load_save import _commit


def diagnose(path: Path, context: list[Path] | None = None) -> list[FileDiagnosis]:
    """Every file of the project that does not read, the editable one first, with the repairs that are sure.

    Only the editable file gets repairs: ster never writes a file it only reads. A file that is not Turtle has no
    repair and is not cut by statements, so it is reported at its first line with what the parser said.
    """
    files = [(Path(path), True), *((Path(other), False) for other in context or ())]
    texts = {file: _text(file) for file, _editable in files}
    known: dict[str, str] = {}
    for text in texts.values():
        known.update(syntax_repair.declared_prefixes(text or ""))
    return [
        found
        for file, editable in files
        if (text := texts[file]) is not None and (found := _diagnosis(file, editable, text, known))
    ]


def _text(file: Path) -> str | None:
    try:
        return file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None  # a file that is not there is not a syntax error: the load says so


def _diagnosis(
    file: Path, editable: bool, text: str, known: dict[str, str]
) -> FileDiagnosis | None:
    try:
        turtle = _detect_format(file) == "turtle"
    except ValueError:
        turtle = False
    if not turtle:
        return _other_format(file, editable, text)
    issue = turtle_issue(text)
    if issue is None:
        return None
    repaired = (
        syntax_repair.repair(text, turtle_issue, known)
        if editable
        else syntax_repair.Repaired(text, (), issue)
    )
    return FileDiagnosis(file, editable, issue, text, repaired)


def _other_format(file: Path, editable: bool, text: str) -> FileDiagnosis | None:
    """A file in another format: only the parser that reads it can say whether it does, and where it stops."""
    from ._graph_io import _parse_graph  # noqa: PLC0415

    try:
        _parse_graph(file)
    except Exception as exc:  # noqa: BLE001  # whatever the parser raised is the file's reason
        issue = syntax_repair.SyntaxIssue(1, 1, getattr(exc, "reason", str(exc)))
        return FileDiagnosis(file, editable, issue, text, syntax_repair.Repaired(text, (), issue))
    return None


def write_repaired(path: Path, text: str) -> Path:
    """Keep *path* as it is beside it as a backup, write *text* in its place, and return the backup's path.

    A backup that already exists is never overwritten: the first free ``.bak``, ``.bak2``, ``.bak3``… is used,
    so the file as it was before the first repair stays.
    """
    backup = _free_backup(path)
    shutil.copy2(path, backup)
    _commit([(path, text)])
    return backup


def _free_backup(path: Path) -> Path:
    candidate = path.with_name(path.name + ".bak")
    number = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.name}.bak{number}")
        number += 1
    return candidate
