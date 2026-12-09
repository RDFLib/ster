"""BDD step definitions for tests/features/ui/graph_namespace_colours.feature."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.model import Label, OWLIndividual, OWLProperty, RDFClass, Taxonomy
from ster.viz_vowl import _app_js, render_vowl_html
from ster.viz_vowl._graph_builders import build_vowl_graph
from ster.viz_vowl._query_result import build_query_result_graph

scenarios("../../features/ui/graph_namespace_colours.feature")

_TAX, _GRAPH, _HTML = "taxonomy", "graph", "html"


@pytest.fixture
def ctx() -> dict:
    return {_TAX: Taxonomy()}


def _add_class(taxonomy: Taxonomy, name: str, namespace: str) -> str:
    uri = namespace + name
    taxonomy.owl_classes[uri] = RDFClass(uri=uri, labels=[Label("en", name)])
    return uri


def _uri_of(taxonomy: Taxonomy, name: str) -> str:
    return next(
        uri for uri in (*taxonomy.owl_classes, *taxonomy.owl_individuals) if uri.endswith(name)
    )


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        'an ontology with the class "{first}" in "{first_ns}" and the class "{second}" in "{second_ns}"'
    )
)
def given_ontology(ctx, first, first_ns, second, second_ns):
    _add_class(ctx[_TAX], first, first_ns)
    _add_class(ctx[_TAX], second, second_ns)


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('"{cls}" has a datatype property "{name}" ranging over "xsd:integer"')
)
def given_datatype(ctx, cls, name):
    domain = _uri_of(ctx[_TAX], cls)
    uri = domain + "_" + name
    ctx[_TAX].owl_properties[uri] = OWLProperty(
        uri=uri,
        prop_type="DatatypeProperty",
        labels=[Label("en", name)],
        domains=[domain],
        ranges=["http://www.w3.org/2001/XMLSchema#integer"],
    )


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('"{name}" is an individual of "{cls}" in "{namespace}"')
)
def given_individual(ctx, name, cls, namespace):
    uri = namespace + name
    ctx[_TAX].owl_individuals[uri] = OWLIndividual(
        uri=uri, labels=[Label("en", name)], types=[_uri_of(ctx[_TAX], cls)]
    )


@when("the graph is built")  # noqa: V103  # pytest-bdd reads it
def when_built(ctx):
    ctx[_GRAPH] = build_vowl_graph(ctx[_TAX])


@when(parsers.parse('the graph is built for a query result holding "{name}"'))  # noqa: V103
def when_built_for_result(ctx, name):
    ctx[_GRAPH] = build_query_result_graph(ctx[_TAX], {_uri_of(ctx[_TAX], name)})


@when("the graph page is rendered")  # noqa: V103  # pytest-bdd reads it
def when_rendered(ctx):
    ctx[_HTML] = render_vowl_html(ctx[_TAX], None)


def _node(ctx, name: str) -> dict:
    uri = _uri_of(ctx[_TAX], name)
    return next(n for n in ctx[_GRAPH]["nodes"] if n["id"] == uri)


@then(parsers.parse('the node "{name}" is in the namespace "{namespace}"'))  # noqa: V103
def then_namespace(ctx, name, namespace):
    assert _node(ctx, name)["ns"] == namespace


@then("the datatype node carries no namespace")  # noqa: V103  # pytest-bdd reads it
def then_datatype(ctx):
    (node,) = [n for n in ctx[_GRAPH]["nodes"] if n["type"] == "datatype"]
    assert "ns" not in node


@then("the page can colour by namespace and lists the namespaces beside the legend")  # noqa: V103
def then_page(ctx):
    js = _app_js()
    for needle in (
        "function setColourBy(",
        "function colourByNodes(",
        "function nsColour(",
        "nscolour",
    ):
        assert needle in js
    assert ".ns-sw" in ctx[_HTML]
