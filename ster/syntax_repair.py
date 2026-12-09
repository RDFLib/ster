"""Repairing a Turtle file that cannot be read, and reading what can be read of it anyway.

Two things are done with the same two ingredients: the text of the file and a function that says whether a text
reads (``parse``: ``None`` when it does, otherwise the first :class:`SyntaxIssue`, with its line and column).

* :func:`repair` applies the small changes ster is sure of, one at a time, and keeps a change only when the text
  then reads or the parser gets further. Nothing is written here: the caller shows the result as a diff.
* :func:`skip_broken` blanks the statements that do not read, keeping every line where it was, so what is left
  can be loaded and the skipped statements listed.

The module reads no file and parses nothing (it takes the vocabularies' namespaces from rdflib, so no clear-text
URL is written here), so both are tested on plain text.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from rdflib.namespace import DC, DCAT, DCTERMS, FOAF, OWL, PROV, RDF, RDFS, SH, SKOS, XSD

MAX_STEPS = (
    50  # repairs, or statements skipped, in one file: more than that and the file is something else
)

# Prefixes a file may use without declaring them, as the vocabularies write them. A project's own files come first.
WELL_KNOWN_PREFIXES: Mapping[str, str] = {
    "rdf": str(RDF),
    "rdfs": str(RDFS),
    "owl": str(OWL),
    "xsd": str(XSD),
    "skos": str(SKOS),
    "dcterms": str(DCTERMS),
    "dc": str(DC),
    "foaf": str(FOAF),
    "prov": str(PROV),
    "sh": str(SH),
    "dcat": str(DCAT),
    "schema": "https://schema.org/",
}

_DECLARATION = re.compile(
    r"^\s*@prefix\s+([a-z][\w.-]*)?:\s*<([^>]*)>\s*\.", re.MULTILINE | re.IGNORECASE
)
_LONE_NAME = re.compile(
    r"^(?:[A-Za-z_][\w.-]*)?:[\w.-]*$|^<[^<>\s]*>$"
)  # a prefixed name or an IRI, nothing else
_NAMELIKE = re.compile(r"[\w:.-]")
_UNDECLARED = re.compile(r"The prefix (\S*?): has not been declared")
_ESCAPABLE = "/()'!$&*+=?#@~%"  # what a local name may hold only after a backslash


@dataclass(frozen=True)
class SyntaxIssue:
    """Where a text stops reading, and the parser's own words for it. Line and column count from 1."""

    line: int
    column: int
    message: str
    end_column: int | None = None


Parse = Callable[[str], SyntaxIssue | None]


@dataclass(frozen=True)
class Repair:
    """One change, in words: what it does and on which line it was found."""

    kind: str
    label: str
    line: int


@dataclass(frozen=True)
class Repaired:
    """The text after the repairs that were sure, which they were, and what still does not read."""

    text: str
    repairs: tuple[Repair, ...]
    remaining: SyntaxIssue | None

    @property
    def reads(self) -> bool:
        return self.remaining is None


@dataclass(frozen=True)
class Skip:
    """A statement left out so that the rest could be read: its lines, and what was wrong with it."""

    first_line: int
    last_line: int
    issue: SyntaxIssue


@dataclass(frozen=True)
class Skipped:
    """The text with the statements that do not read blanked, in place; ``complete`` is false when it gave up."""

    text: str
    skips: tuple[Skip, ...]
    complete: bool


# ── what the text is made of ────────────────────────────────────────────────


def _offset(text: str, line: int, column: int) -> int:
    """The index in *text* of *line* and *column* (both from 1); the end of the text when the line is past it."""
    start = 0
    for _ in range(line - 1):
        found = text.find("\n", start)
        if found < 0:
            return len(text)
        start = found + 1
    return min(start + column - 1, len(text))


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _scan(text: str) -> Iterator[tuple[int, str]]:
    """Every character of *text* that is code, with its index: not inside a string, an IRI or a comment.

    A single-quoted string ends at the end of its line, so one that is never closed does not swallow the file.
    """
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "#":
            i = text.find("\n", i) if text.find("\n", i) >= 0 else n
        elif c == "<":
            end = text.find(">", i)
            i = n if end < 0 else end + 1
        elif c in "\"'":
            i = _end_of_string(text, i)
        else:
            yield i, c
            i += 1


def _end_of_string(text: str, start: int) -> int:
    quote = text[start]
    long = text.startswith(quote * 3, start)
    i = start + (3 if long else 1)
    while i < len(text):
        if text[i] == "\\":
            i += 2
        elif long and text.startswith(quote * 3, i):
            return i + 3
        elif not long and text[i] == quote:
            return i + 1
        elif not long and text[i] == "\n":
            return i
        else:
            i += 1
    return len(text)


def _terminators(text: str) -> list[int]:
    """The index of every full stop that ends a statement: followed by white space, a comment or the end."""
    ends = []
    for i, c in _scan(text):
        after = text[i + 1 : i + 2]
        before = text[i - 1 : i] if i else ""
        if c == "." and (after == "" or after in " \t\r\n#") and not before.isdigit():
            ends.append(i)
    return ends


def _statement_span(text: str, offset: int) -> tuple[int, int | None]:
    """The start and the end (excluded) of the statement that holds *offset*; no end when no full stop follows it."""
    ends = _terminators(text)
    before = [e for e in ends if e < offset]
    after = [e for e in ends if e >= offset]
    return (before[-1] + 1 if before else 0), (after[0] + 1 if after else None)


# ── the repairs ─────────────────────────────────────────────────────────────


def _lines(text: str) -> list[str]:
    return text.split("\n")


def _previous_code_line(lines: list[str], before: int) -> int | None:
    """The index of the last line before index *before* that holds something other than a comment."""
    for index in range(before - 1, -1, -1):
        stripped = lines[index].strip()
        if stripped and not stripped.startswith("#"):
            return index
    return None


def _stray_name(lines: list[str], issue: SyntaxIssue) -> Iterator[tuple[Repair, list[str]]]:
    """A prefixed name or an IRI alone on a line is read as a subject, and the next statement then fails."""
    if "is not a valid RDF object" not in issue.message:
        return
    index = _previous_code_line(lines, issue.line - 1)
    if index is None:
        return
    token = lines[index].strip()
    if _LONE_NAME.match(token) and not lines[index].lstrip().lower().startswith("@prefix"):
        kept = lines[:index] + lines[index + 1 :]
        yield Repair("stray-name", f"Delete the stray {token} on line {index + 1}", index + 1), kept


def _terminator(lines: list[str], issue: SyntaxIssue) -> Iterator[tuple[Repair, list[str]]]:
    """A statement that ends with the wrong mark, or none, before the next one starts."""
    index = _previous_code_line(lines, issue.line - 1)
    if index is None:
        return
    text = lines[index].rstrip()
    if "is not a valid RDF object" in issue.message and text.endswith(";"):
        changed = [*lines[:index], text[:-1].rstrip() + " .", *lines[index + 1 :]]
        yield (
            Repair(
                "terminator", f"Replace the ; at the end of line {index + 1} with a .", index + 1
            ),
            changed,
        )
    first_on_line = (
        len(lines[issue.line - 1]) - len(lines[issue.line - 1].lstrip()) + 1 == issue.column
    )
    if "A dot is expected at the end of statements" in issue.message and first_on_line:
        changed = [*lines[:index], text + " .", *lines[index + 1 :]]
        yield (
            Repair("terminator", f"Add the missing . at the end of line {index + 1}", index + 1),
            changed,
        )


def _escape(lines: list[str], issue: SyntaxIssue) -> Iterator[tuple[Repair, list[str]]]:
    """A character a local name cannot hold unescaped (a slash, a bracket), right after a name."""
    row = lines[issue.line - 1] if issue.line <= len(lines) else ""
    at = issue.column - 1
    if not 0 < at < len(row) or row[at] not in _ESCAPABLE or not _NAMELIKE.match(row[at - 1]):
        return
    start, end = at, at + 1
    while start > 0 and _NAMELIKE.match(row[start - 1]):
        start -= 1
    while end < len(row) and _NAMELIKE.match(row[end]):
        end += 1
    name = row[start:end]
    changed = [*lines[: issue.line - 1], row[:at] + "\\" + row[at:], *lines[issue.line :]]
    yield Repair("escape", f"Escape the {row[at]} in {name}", issue.line), changed


def _declare_prefix(
    lines: list[str], issue: SyntaxIssue, known: Mapping[str, str]
) -> Iterator[tuple[Repair, list[str]]]:
    """A prefix that is used and never declared, when the project or the vocabularies say what it stands for."""
    found = _UNDECLARED.search(issue.message)
    if found is None or found.group(1) not in known:
        return
    prefix = found.group(1)
    last = max(
        (i for i, row in enumerate(lines) if row.lstrip().lower().startswith("@prefix")), default=-1
    )
    declaration = f"@prefix {prefix}: <{known[prefix]}> ."
    changed = [*lines[: last + 1], declaration, *lines[last + 1 :]]
    yield Repair("declare-prefix", f"Declare the prefix {prefix}:", last + 2), changed


def _candidates(
    text: str, issue: SyntaxIssue, known: Mapping[str, str]
) -> Iterator[tuple[Repair, str]]:
    lines = _lines(text)
    if issue.line > len(lines):
        return  # the parser stopped past the last line (the end of the text): nothing there to change
    for make in (_stray_name, _terminator, _escape):
        for repair, changed in make(lines, issue):
            yield repair, "\n".join(changed)
    for repair, changed in _declare_prefix(lines, issue, known):
        yield repair, "\n".join(changed)


def repair(text: str, parse: Parse, known_prefixes: Mapping[str, str] | None = None) -> Repaired:
    """Apply the repairs that are sure, one after another, until the text reads or none is left.

    A change is kept only when the text then reads, or the parser stops further on than it did: a change that
    moves nothing is not a repair, and one that breaks something earlier is not kept.
    """
    known = {**WELL_KNOWN_PREFIXES, **(known_prefixes or {})}
    made: list[Repair] = []
    issue = parse(text)
    for _ in range(MAX_STEPS):
        if issue is None:
            break
        step = _first_that_moves_on(text, issue, parse, known)
        if step is None:
            break
        change, text, issue = step
        made.append(change)
    return Repaired(text, tuple(made), issue)


def _first_that_moves_on(
    text: str, issue: SyntaxIssue, parse: Parse, known: Mapping[str, str]
) -> tuple[Repair, str, SyntaxIssue | None] | None:
    here = _offset(text, issue.line, issue.column)
    for change, changed in _candidates(text, issue, known):
        after = parse(changed)
        # Every change is made before the issue, so where the issue stood is moved by the change in length.
        if after is None or _offset(changed, after.line, after.column) > here + len(changed) - len(
            text
        ):
            return change, changed, after
    return None


# ── reading what can be read ────────────────────────────────────────────────


def skip_broken(text: str, parse: Parse) -> Skipped:
    """Blank the statements that do not read, each one in place, so the rest can be loaded.

    The blank keeps the line breaks, so every line stays where it was and an issue found later is still
    reported at its line in the file. ``complete`` is false when a statement could not be cut out cleanly
    (no full stop follows it) or there are too many: the text is then cut at the first one, and everything
    from there is left out.
    """
    skips: list[Skip] = []
    for _ in range(MAX_STEPS):
        issue = parse(text)
        if issue is None:
            return Skipped(text, tuple(skips), True)
        at = _offset(text, issue.line, issue.column)
        start, end = _statement_span(text, at)
        first = _line_of(text, start + _leading_space(text, start))
        if end is None:
            skips.append(Skip(first, _line_of(text, len(text)), issue))
            return Skipped(_blank(text, start, len(text)), tuple(skips), False)
        skips.append(Skip(first, _line_of(text, end - 1), issue))
        text = _blank(text, start, end)
    return _cut_the_rest(text, parse, skips)


def _cut_the_rest(text: str, parse: Parse, skips: list[Skip]) -> Skipped:
    """The limit was reached: what still does not read, and all that follows it, is left out."""
    issue = parse(text)
    if issue is None:
        return Skipped(text, tuple(skips), False)
    start, _end = _statement_span(text, _offset(text, issue.line, issue.column))
    first = _line_of(text, start + _leading_space(text, start))
    skips.append(Skip(first, _line_of(text, len(text)), issue))
    return Skipped(_blank(text, start, len(text)), tuple(skips), False)


def _leading_space(text: str, start: int) -> int:
    """How far from *start* the statement really begins: the white space after the previous full stop is not it."""
    return len(text[start:]) - len(text[start:].lstrip())


def _blank(text: str, start: int, end: int) -> str:
    """*text* with *start* to *end* replaced by nothing but its line breaks."""
    return text[:start] + re.sub(r"[^\n]", "", text[start:end]) + text[end:]


# ── showing the change ──────────────────────────────────────────────────────


def diff(before: str, after: str, name: str) -> str:
    """The change as a unified diff of the lines, the way a person reads one; empty when nothing changed."""
    return "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=name,
            tofile=name,
            n=2,
        )
    )


def declared_prefixes(text: str) -> dict[str, str]:
    """The prefixes a Turtle text declares, by name: what the project's other files say a prefix stands for."""
    return {name or "": iri for name, iri in _DECLARATION.findall(text)}


def excerpt(text: str, line: int, column: int, around: int = 2, width: int = 90) -> str:
    """The lines of *text* around *line*, numbered, with the line marked and a caret under *column*.

    A line longer than *width* is shown only around the column, with ``…`` where it is cut, so one very long
    line (a literal that holds a paragraph) does not push the caret off the screen.
    """
    lines = text.split("\n")
    first, last = max(1, line - around), min(len(lines), line + around)
    number_width = len(str(last))
    shown: list[str] = []
    for number in range(first, last + 1):
        row, caret = _window(lines[number - 1], column if number == line else 1, width)
        shown.append(f"{'>' if number == line else ' '} {number:>{number_width}} | {row}")
        if number == line:
            shown.append(f"  {' ' * number_width} | {' ' * caret}^")
    return "\n".join(shown)


def _window(row: str, column: int, width: int) -> tuple[str, int]:
    """*row*, cut to *width* characters around *column*, and where the column is in what is left."""
    if len(row) <= width:
        return row, max(column - 1, 0)
    start = max(0, min(column - 1 - width // 2, len(row) - width))
    cut = row[start : start + width]
    lead = "…" if start else ""
    tail = "…" if start + width < len(row) else ""
    return f"{lead}{cut}{tail}", len(lead) + (column - 1 - start)
