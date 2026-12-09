"""Low-level RDF-graph parsing and indexing.

Two parallel paths build the same ``_Index`` (subject → [(predicate, object)],
rdf:type → [subjects], URIs implied to be classes): a fast native path via
pyoxigraph (:func:`_native_index`) and a generic rdflib-graph walk
(:func:`_graph_index`), used when pyoxigraph is unavailable or unmapped for the
format. :func:`_parse_graph`/:func:`_parse_into` build a plain rdflib Graph for
callers (e.g. format conversion) that need one directly."""

from __future__ import annotations

import io
import re
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import IO

from rdflib import RDF, BNode, Dataset, Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDFS, XSD
from rdflib.term import Node

from ster import syntax_repair
from ster.exceptions import FileParseError
from ster.model import LoadProblem

from ._format import _SNIFF_BYTES, _detect_format, _sniff_format

_Index = tuple[dict[str, list[tuple[Node, Node]]], dict[str, list[str]], set[str]]
_Iris = dict[
    str, URIRef
]  # the URIRef already made for an IRI, so each distinct IRI is built once per parse
_TURTLE = "turtle"
_UTF8 = "utf-8"
_OX_FORMATS = {"turtle": "TURTLE", "nt": "N_TRIPLES", "xml": "RDF_XML"}
_DATASET_FORMATS = {"trig"}


_LINE_SUFFIX = re.compile(
    r"\s*\(line \d+\)$"
)  # pyoxigraph repeats the line it has just given, in brackets


def _parser_message(exc: SyntaxError) -> str:
    """What pyoxigraph says about a syntax error, without the line it says twice, in brackets, at the end."""
    text = str(exc)
    head, found, tail = text.rpartition(" (line ")
    return head if found and tail.endswith(")") and tail[:-1].isdigit() else text


class NativeParseError(ValueError):
    """pyoxigraph rejected the bytes it was given; the message is its own, the line included."""


_XSD_STRING = str(XSD.string)
_RDF_TYPE = str(RDF.type)
# The only predicates whose terms imply a class; read once, since asking the namespace for them on every triple
# of a million-triple graph costs more than the parser does.
_CLASS_REF_PREDICATES = frozenset({str(RDFS.subClassOf), str(RDFS.domain), str(RDFS.range)})


def _parse_into(fmt: str, path: Path) -> Graph:
    """Parse *path* as *fmt* into a single Graph. Dataset formats (TriG) are read into a
    Dataset and every graph — named + default — merged, since ster models one flat graph."""
    if fmt in _DATASET_FORMATS:
        ds = Dataset()
        ds.parse(str(path), format=fmt)
        g = Graph()
        for s, p, o, _ctx in ds.quads((None, None, None, None)):
            g.add((s, p, o))
        return g

    g = Graph()
    g.parse(str(path), format=fmt)
    return g


def _ox_term(term: object) -> Node:
    """Convert one pyoxigraph term to its rdflib equivalent."""
    kind = type(term).__name__
    value = term.value  # type: ignore[attr-defined]
    if kind == "NamedNode":
        return URIRef(value)
    if kind == "BlankNode":
        return BNode(value)
    # A language-tagged literal also reports rdf:langString as its datatype;
    # rdflib refuses both at once, so the language tag wins.
    if lang := getattr(term, "language", None):
        return Literal(value, lang=lang)
    datatype = getattr(term, "datatype", None)
    # xsd:string is dropped to match rdflib's own parser. RDF 1.1 defines a plain
    # literal *as* an xsd:string, so pyoxigraph reports the datatype on every
    # string while rdflib preserves only what the file wrote. Left alone, the
    # same document round-trips differently depending on which parser read it.
    if datatype is not None and datatype.value == _XSD_STRING:
        return Literal(value)
    return Literal(value, datatype=URIRef(datatype.value) if datatype else None)


def _node(term: object, iris: _Iris) -> Node:
    """*term* as an rdflib node, an IRI built once however often the graph says it (predicates and types repeat)."""
    if type(term).__name__ != "NamedNode":
        return _ox_term(term)
    value = term.value  # type: ignore[attr-defined]
    node = iris.get(value)
    if node is None:
        node = iris[value] = URIRef(value)
    return node


def _xmlns_prefixes(path: Path) -> dict[str, str] | None:
    """Prefix bindings declared in an RDF/XML document, or None if unsafe to read.

    pyoxigraph's RDF/XML parser does not report xmlns declarations, so they are
    read with expat, which streams the document without building a tree — on a
    32MB file that costs 0.9s against 8.1s for a full rdflib parse.

    Entity-expansion attacks ("billion laughs") need a DTD to declare the
    entities, so a document carrying one is refused outright and the caller falls
    back to rdflib rather than this reader seeing it. A DOCTYPE is only legal
    before the root element, so the head of the file is the whole search space.
    """
    import xml.etree.ElementTree as ET  # noqa: PLC0415

    try:
        if b"<!DOCTYPE" in path.read_bytes()[:_SNIFF_BYTES]:
            return None
    except OSError:
        return None

    found: dict[str, str] = {}
    try:
        # No DTD, so entity expansion cannot be triggered; external entities are
        # not resolved by ElementTree in any case.
        for _event, (prefix, uri) in ET.iterparse(str(path), events=("start-ns",)):  # noqa: S314
            found.setdefault(prefix, uri)
    except ET.ParseError:
        return None
    return found


def _bindings_graph(prefixes: dict[str, str]) -> Graph:
    """An empty Graph carrying *prefixes*, for :func:`_capture_namespaces`.

    Replaying them through rdflib's namespace manager keeps its disambiguation —
    a file binding ``geo:`` to wgs84 becomes ``geo1`` because rdflib reserves
    ``geo`` for GeoSPARQL — so the native path reports exactly what rdflib would.
    """
    g = Graph()
    for prefix, uri in prefixes.items():
        g.namespace_manager.bind(prefix, Namespace(uri), replace=False)
    return g


def _native_index_from_stream(
    stream: IO[bytes],
    ox_format: str,
    base_iri: str | None = None,
    triples: list[tuple[Node, Node, Node]] | None = None,
) -> tuple[_Index, dict[str, str]]:
    """Parse *stream* in Rust into ster's index and the prefixes it declared.

    *base_iri* is what a relative IRI is resolved against, as rdflib resolves it
    against the file; without one the Rust parser rejects such a file outright.

    *triples*, when given, receives every statement of the stream as rdflib terms, in file order. That is
    what lets the residue be measured against the one parse this makes, not against a second one.

    Bytes the parser rejects raise :class:`NativeParseError`: there is no second, more lenient parse
    behind it. Shared by the file path and by anything that holds the bytes already (a SPARQL
    endpoint's response).
    """
    import pyoxigraph  # noqa: PLC0415

    index: dict[str, list[tuple[Node, Node]]] = {}
    subjects_by_type: dict[str, list[str]] = {}
    class_refs: set[str] = set()
    iris: _Iris = {}
    try:
        # lenient: rdflib never validated an IRI, and a file may carry one a standard forbids (a
        # second '#', a space) on purpose, to have it flagged. Syntax is still checked.
        parser = pyoxigraph.parse(
            stream,
            format=getattr(pyoxigraph.RdfFormat, ox_format),
            base_iri=base_iri,
            lenient=True,
        )
        for quad in parser:
            _index_quad(quad, index, subjects_by_type, class_refs, iris)
            if triples is not None:
                triples.append(_triple_of(quad, iris))
        prefixes = dict(parser.prefixes)
    except SyntaxError as exc:
        raise NativeParseError(_parser_message(exc)) from exc
    return (index, subjects_by_type, class_refs), prefixes


def _triple_of(quad: object, iris: _Iris) -> tuple[Node, Node, Node]:
    """One pyoxigraph quad as an rdflib triple, its IRIs shared with the rest of the parse."""
    return (
        _node(quad.subject, iris),  # type: ignore[attr-defined]
        _node(quad.predicate, iris),  # type: ignore[attr-defined]
        _node(quad.object, iris),  # type: ignore[attr-defined]
    )


def _read_as(
    fmt: str, path: Path, triples: list[tuple[Node, Node, Node]] | None
) -> tuple[_Index, Graph] | None:
    """*path* read in Rust as *fmt*; None when *fmt* is not one pyoxigraph reads, or the file is another reader's."""
    ox_format = _OX_FORMATS.get(fmt)
    if ox_format is None:
        return None
    with path.open("rb") as handle:
        indexed, prefixes = _native_index_from_stream(
            handle, ox_format, path.absolute().as_uri(), triples
        )
    if fmt == "xml":
        # Losing the bindings would silently change what ster round-trips, so a header that cannot
        # be read safely (a DOCTYPE) leaves the file to rdflib.
        if (xml_prefixes := _xmlns_prefixes(path)) is None:
            return None
        prefixes = xml_prefixes
    return indexed, _bindings_graph(prefixes)


def _native_index(
    fmt: str, path: Path, triples: list[tuple[Node, Node, Node]] | None = None
) -> tuple[_Index, Graph] | None:
    """Parse *path* in Rust into ster's index, or None when the file is another reader's.

    *triples* is filled as :func:`_native_index_from_stream` fills it.

    None is decided by the format alone — JSON-LD, N3 and TriG, or RDF/XML carrying a DOCTYPE —
    and sends the file to rdflib. A file of a format pyoxigraph reads that it rejects is an
    error, unless its first bytes show it is in another format than its extension says: it is then
    read again as that one.
    """
    try:
        return _read_as(fmt, path, triples)
    except NativeParseError:
        sniffed = _sniff_format(path)
        if sniffed is None or sniffed == fmt:
            raise
        if triples is not None:
            triples.clear()  # what the failed attempt gathered is not this file's statements
        return _read_as(sniffed, path, triples)


def _index_quad(
    quad: object,
    index: dict[str, list[tuple[Node, Node]]],
    subjects_by_type: dict[str, list[str]],
    class_refs: set[str],
    iris: _Iris | None = None,
) -> None:
    """Fold one pyoxigraph quad into the index, mirroring :func:`_graph_index`.

    *iris* is shared by the quads of one parse so that an IRI is built once; without it each quad builds its own.
    """
    known = {} if iris is None else iris
    subject, predicate, obj = quad.subject, quad.predicate, quad.object  # type: ignore[attr-defined]
    p = _node(predicate, known)
    o = _node(obj, known)
    if predicate.value in _CLASS_REF_PREDICATES:  # type: ignore[attr-defined]
        _note_class_ref(class_refs, p, _node(subject, known), o)
    if type(subject).__name__ != "NamedNode":
        return
    uri = subject.value  # type: ignore[attr-defined]
    index.setdefault(uri, []).append((p, o))
    if predicate.value == _RDF_TYPE:  # type: ignore[attr-defined]
        subjects_by_type.setdefault(str(o), []).append(uri)


def _note_class_ref(refs: set[str], p: Node, s: Node, o: Node) -> None:
    """Record URIs that a schema predicate implies are classes.

    Collected while indexing so the caller never needs to re-scan the graph, and
    so blank-node subjects (which the index skips) still contribute their objects.
    """
    if p == RDFS.subClassOf:
        if isinstance(s, URIRef):
            refs.add(str(s))
        if isinstance(o, URIRef):
            refs.add(str(o))
    elif p in (RDFS.domain, RDFS.range) and isinstance(o, URIRef):
        refs.add(str(o))


def _graph_index(g: Graph) -> _Index:
    index: dict[str, list[tuple[Node, Node]]] = {}
    subjects_by_type: dict[str, list[str]] = {}
    class_refs: set[str] = set()
    for s, p, o in g:
        _note_class_ref(class_refs, p, s, o)
        if isinstance(s, URIRef):
            subject = str(s)
            index.setdefault(subject, []).append((p, o))
            if p == RDF.type:
                subjects_by_type.setdefault(str(o), []).append(subject)
    return index, subjects_by_type, class_refs


# While a load is lenient, a file that does not read is read without the statements that do not, and they are
# listed here instead of stopping the load. A ContextVar, so the reading functions need no extra argument.
_LENIENT: ContextVar[list[LoadProblem] | None] = ContextVar("ster_lenient_load", default=None)


@contextmanager
def skipping_broken_statements() -> Iterator[list[LoadProblem]]:
    """Within it a file that cannot be read is read without its broken statements; they are added to the list."""
    problems: list[LoadProblem] = []
    token = _LENIENT.set(problems)
    try:
        yield problems
    finally:
        _LENIENT.reset(token)


def lenient_problems() -> list[LoadProblem] | None:
    """The list the broken statements go to while a load is lenient, None when it is not."""
    return _LENIENT.get()


def turtle_issue(text: str) -> syntax_repair.SyntaxIssue | None:
    """None when *text* reads as Turtle, else where it stops and the parser's own words for it."""
    import pyoxigraph  # noqa: PLC0415

    try:
        # Reading every statement is what finds the error; none is kept.
        deque(
            pyoxigraph.parse(
                io.BytesIO(text.encode(_UTF8)), format=pyoxigraph.RdfFormat.TURTLE, lenient=True
            ),
            maxlen=0,
        )
    except SyntaxError as exc:
        return syntax_repair.SyntaxIssue(
            exc.lineno or 1, exc.offset or 1, str(exc.msg), exc.end_offset
        )
    return None


def read_skipping(path: Path, problems: list[LoadProblem]) -> str | None:
    """The text of *path* without the statements that do not read, which are added to *problems*.

    None when the file is not Turtle: its statements cannot be told apart by their full stops, so the whole
    file is listed as left out.
    """
    text = path.read_text(encoding=_UTF8, errors="replace")
    try:
        is_turtle = _detect_format(path) == _TURTLE
    except ValueError:
        is_turtle = False
    if not is_turtle:
        problems.append(
            LoadProblem(
                path,
                1,
                text.count("\n") + 1,
                1,
                "the file does not read, and its format cannot be read statement by statement",
                whole_file=True,
            )
        )
        return None
    kept = syntax_repair.skip_broken(text, turtle_issue)
    for index, skip in enumerate(kept.skips):
        last = index == len(kept.skips) - 1
        problems.append(
            LoadProblem(
                path,
                skip.first_line,
                skip.last_line,
                skip.issue.column,
                skip.issue.message,
                to_end=last and not kept.complete,
            )
        )
    return kept.text


def native_index_of_text(
    text: str, path: Path, triples: list[tuple[Node, Node, Node]] | None
) -> tuple[_Index, Graph]:
    """The Turtle *text*, read as the file *path* would be, in Rust."""
    indexed, prefixes = _native_index_from_stream(
        io.BytesIO(text.encode(_UTF8)), "TURTLE", path.absolute().as_uri(), triples
    )
    return indexed, _bindings_graph(prefixes)


def _parse_graph(path: Path) -> Graph:
    """Parse *path* into a Graph; a file that cannot be read raises :class:`FileParseError` naming it.

    While a load is lenient the broken statements are left out and listed instead.
    """
    try:
        return _parse_sniffing(path)
    except Exception as exc:
        if isinstance(exc, OSError):
            raise  # a file that is not there, or not allowed, is not a syntax error
        problems = _LENIENT.get()
        if problems is None:
            raise FileParseError(path, _reason_for(path, exc)) from exc
        return _graph_without_the_broken(path, problems)


def _graph_without_the_broken(path: Path, problems: list[LoadProblem]) -> Graph:
    graph = Graph()
    kept = read_skipping(path, problems)
    if kept is not None:
        graph.parse(data=kept, format=_TURTLE, publicID=path.absolute().as_uri())
    return graph


def _parse_sniffing(path: Path) -> Graph:
    """Parse *path* into a Graph, falling back to sniffed format if extension-based parse fails."""
    fmt = _detect_format(path)
    try:
        return _parse_into(fmt, path)
    except Exception as exc:
        sniffed = _sniff_format(path)
        if sniffed and sniffed != fmt:
            return _parse_into(sniffed, path)
        raise exc


def _reason_for(path: Path, exc: Exception) -> str:
    """Why *path* cannot be read: the Rust parser's message when it reads that format, else rdflib's first line.

    rdflib quotes a byte string around the failure and places its caret by character in it, so the caret
    lands early in a file with accents; pyoxigraph gives the line, the column and the token.
    """
    try:
        ox_format = _OX_FORMATS.get(_detect_format(path))
    except ValueError:
        ox_format = None
    found = _native_reason(path, ox_format) if ox_format else None
    if found:
        return found
    first = next((line.strip() for line in str(exc).splitlines() if line.strip()), "")
    return first or type(exc).__name__


def _native_reason(path: Path, ox_format: str) -> str | None:
    """What pyoxigraph says about *path*, or None when it reads the file without complaint."""
    import pyoxigraph  # noqa: PLC0415

    try:
        with path.open("rb") as stream:
            # Reading every statement is what finds the error; none is kept.
            deque(
                pyoxigraph.parse(
                    stream,
                    format=getattr(pyoxigraph.RdfFormat, ox_format),
                    base_iri=path.resolve().as_uri(),
                    lenient=True,
                ),
                maxlen=0,
            )
    except SyntaxError as exc:
        return _parser_message(exc)
    return None
