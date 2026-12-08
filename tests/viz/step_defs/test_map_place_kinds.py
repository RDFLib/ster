"""Step definitions for map_place_kinds.feature.

The rule is unit-tested in tests/viz/test_place_kinds.py. The page scenarios read the served page's source, like the
other map scenarios; tests/viz/test_map_page_syntax.py backs them up with a parse check.
"""

from __future__ import annotations

import pytest
import rdflib
from pytest_bdd import given, parsers, scenarios, then, when

from ster.viz_map import geo_shapes
from ster.viz_map.geo_map_html import DEFAULT_MAP_QUERY, render_map_html

scenarios("../../features/viz/map_place_kinds.feature")

NS = "https://example.org/z#"
TTL = f"""\
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex:   <{NS}> .
ex:Zone  a owl:Class .
ex:Agri  a owl:Class ; rdfs:subClassOf ex:Zone ; rdfs:label "Agricultural" .
ex:Urban a owl:Class ; rdfs:subClassOf ex:Zone ; rdfs:label "Urban" .
"""


@pytest.fixture
def ctx() -> dict:
    return {}


@given("a graph where zones are typed by subclasses of one zone class")  # noqa: V103  # pytest-bdd step, collected by decorator
def graph(ctx: dict) -> None:
    ctx["graph"] = rdflib.Graph()
    ctx["graph"].parse(data=TTL, format="turtle")


@given(parsers.parse('the urban class declares the colour "{value}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def declare(ctx: dict, value: str) -> None:
    ctx["graph"].add(
        (
            rdflib.URIRef(NS + "Urban"),
            rdflib.URIRef("https://ster.dev/ns/map#colour"),
            rdflib.Literal(value),
        )
    )


@when("the colours of the kinds are worked out")  # noqa: V103  # pytest-bdd step, collected by decorator
def work_out(ctx: dict) -> None:
    ctx["kinds"] = geo_shapes.kind_colours(ctx["graph"], [NS + "Agri", NS + "Urban"])
    ctx["reversed"] = geo_shapes.kind_colours(ctx["graph"], [NS + "Urban", NS + "Agri"])


@when("the colours of one kind alone are worked out")  # noqa: V103  # pytest-bdd step, collected by decorator
def work_out_one(ctx: dict) -> None:
    ctx["kinds"] = geo_shapes.kind_colours(ctx["graph"], [NS + "Agri"])


@when("the map page is rendered")  # noqa: V103  # pytest-bdd step, collected by decorator
def render(ctx: dict) -> None:
    ctx["page"] = render_map_html(DEFAULT_MAP_QUERY)


@then("two kinds carry different colours")  # noqa: V103  # pytest-bdd step, collected by decorator
def differ(ctx: dict) -> None:
    assert ctx["kinds"][NS + "Agri"]["colour"] != ctx["kinds"][NS + "Urban"]["colour"]


@then("the colours do not depend on the order of the places")  # noqa: V103  # pytest-bdd step, collected by decorator
def stable(ctx: dict) -> None:
    assert ctx["kinds"] == ctx["reversed"]


@then(parsers.parse('the urban kind carries "{colour}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def carries(ctx: dict, colour: str) -> None:
    assert ctx["kinds"][NS + "Urban"]["colour"] == colour


@then("the urban kind carries a colour of the palette")  # noqa: V103  # pytest-bdd step, collected by decorator
def palette(ctx: dict) -> None:
    assert ctx["kinds"][NS + "Urban"]["colour"] in geo_shapes.KIND_PALETTE


@then("no colour is given")  # noqa: V103  # pytest-bdd step, collected by decorator
def none_given(ctx: dict) -> None:
    assert ctx["kinds"] == {}


@then("the page draws a legend in the side panel with a swatch, a label and a count per kind")  # noqa: V103  # pytest-bdd step, collected by decorator
def legend(ctx: dict) -> None:
    page = ctx["page"]
    assert '<aside><div id="kinds"></div>' in page
    assert "function drawKindLegend" in page
    assert "kind-swatch" in page


@then("a shape is filled with the colour of its kind")  # noqa: V103  # pytest-bdd step, collected by decorator
def fill(ctx: dict) -> None:
    page = ctx["page"]
    assert "kindFill(only)" in page
    assert "kindUri:found.kindUri" in page
