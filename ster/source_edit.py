"""Checking Turtle an entity's pane was edited into: does it parse, is it the same, is it about this entity.

The source pane shows an entity's own statements as Turtle, one block per file. To edit one, the text is
checked here before anything touches the model: a syntax error says which line, a block that no longer says
anything different is recognised, and a statement about some other entity is refused (it belongs in that
entity's own pane, and a block is meant to replace *this* entity's statements, nothing else).

Blank nodes are compared up to renaming, so an edit that only re-lays-out ``[ ... ]`` changes nothing.

About formatting: only the *statements* are kept. Comments, ordering and spacing in the edited text are not
written anywhere, because ster saves a file by serialising its graph, as it does after every other edit. A
text-preserving writer is a separate piece of work; until then a file is reformatted on its first save.

Pure functions over rdflib graphs: no widget, no file, no model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import rdflib
from rdflib.compare import graph_diff, isomorphic, to_isomorphic
from rdflib.plugins.parsers.notation3 import BadSyntax

_AT_LINE = re.compile(r"at line (\d+)")
_COLUMN_FALLBACK = 1
_LAST_PART = re.compile(r"[^#/]*$")


@dataclass(frozen=True)
class Diagnostic:
    """A problem in the text: where (1-based) and what."""

    line: int
    column: int
    message: str


@dataclass(frozen=True)
class Parsed:
    """The result of reading Turtle: its graph, or why there is none."""

    graph: rdflib.Graph | None
    diagnostics: tuple[Diagnostic, ...] = ()

    @property
    def ok(self) -> bool:
        return self.graph is not None


def parse_turtle(text: str) -> Parsed:
    """Read *text* as Turtle; a syntax error comes back as a diagnostic with its line, not as an exception."""
    graph = rdflib.Graph()
    try:
        graph.parse(data=text, format="turtle")
    except BadSyntax as error:
        return Parsed(None, (_diagnostic(error, text),))
    except (
        IndexError,
        ValueError,
    ):  # the parser runs off the end of a statement that was never closed
        return Parsed(None, (_unfinished(text),))
    return Parsed(graph)


def _unfinished(text: str) -> Diagnostic:
    """The text ends in the middle of a statement: the problem is at its last line."""
    return Diagnostic(
        text.count("\n") + 1, _COLUMN_FALLBACK, "the text ends before the statement is finished"
    )


def _diagnostic(error: BadSyntax, text: str) -> Diagnostic:
    """Where a parse error is and what it says, in a form to show beside the line."""
    found = _AT_LINE.search(str(error))
    line = int(found.group(1)) if found else 1
    line = min(max(line, 1), max(text.count("\n") + 1, 1))
    why = str(getattr(error, "_why", "") or "syntax error")
    return Diagnostic(line, _COLUMN_FALLBACK, why)


def same_statements(before: rdflib.Graph, after: rdflib.Graph) -> bool:
    """Whether two graphs say the same thing, blank nodes compared up to renaming."""
    return isomorphic(before, after)


def count_changes(before: rdflib.Graph, after: rdflib.Graph) -> tuple[int, int]:
    """``(added, removed)``: the statements *after* has that *before* lacks, and the other way round."""
    _both, removed, added = graph_diff(to_isomorphic(before), to_isomorphic(after))
    return len(added), len(removed)


def foreign_subjects(graph: rdflib.Graph, entity: str) -> list[str]:
    """The subjects in *graph* other than *entity* (blank nodes are parts of statements, not subjects)."""
    others = {s for s in graph.subjects() if isinstance(s, rdflib.URIRef) and str(s) != entity}
    return sorted(str(s) for s in others)


def foreign_diagnostics(graph: rdflib.Graph, entity: str, text: str) -> tuple[Diagnostic, ...]:
    """One diagnostic per other subject, on the line where it first appears in *text*."""
    lines = text.split("\n")
    found = []
    for subject in foreign_subjects(graph, entity):
        forms = _surface_forms(graph, subject)
        line = next(
            (i + 1 for i, row in enumerate(lines) if _starts_with_any(row, forms)),
            1,
        )
        found.append(
            Diagnostic(
                line,
                _COLUMN_FALLBACK,
                f"This pane edits {_short(entity)} only; the statement about {_short(subject)} belongs in its own pane.",
            )
        )
    return tuple(found)


def _surface_forms(graph: rdflib.Graph, iri: str) -> tuple[str, ...]:
    """The ways *iri* can be written at the start of a statement: ``<iri>`` and ``prefix:local``."""
    forms = [f"<{iri}>"]
    try:
        prefix, _namespace, local = (
            graph.namespace_manager.compute_qname(  # pragma: no mutate  # None and False both mean "do not invent a prefix"
                iri, generate=False
            )
        )
        forms.append(f"{prefix}:{local}")
    except (KeyError, ValueError):
        pass
    return tuple(forms)


def _starts_with_any(row: str, forms: tuple[str, ...]) -> bool:
    """A statement starts a line with its subject, with nothing before it."""
    return any(row.startswith(form) for form in forms)


def _short(iri: str) -> str:
    """What follows the last ``#`` or ``/``; the whole IRI when nothing does."""
    return _LAST_PART.search(iri).group() or iri  # type: ignore[union-attr]  # it matches anything, even nothing
