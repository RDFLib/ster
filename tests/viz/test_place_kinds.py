"""The map tells the kinds of place apart: one colour per most specific class.

A zone map (agricultural, natural, urban...) is unreadable when every shape is the
same colour. The kind of a place is its most specific class, so an ontology that
gives each zone type a subclass gets one colour per type. Nothing here names an
ontology: the classes are whatever the file declares, and a class may choose its
own colour with ``sm:colour``.
"""

from __future__ import annotations

import pytest
import rdflib

from ster.viz_map import geo_shapes
from ster.viz_map.places import place_record

NS = "https://example.org/z#"

TTL = f"""\
@prefix owl:  <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix wgs:  <http://www.w3.org/2003/01/geo/wgs84_pos#> .
@prefix sm:   <https://ster.dev/ns/map#> .
@prefix ex:   <{NS}> .

ex:Zone  a owl:Class ; rdfs:label "Zone" .
ex:Agri  a owl:Class ; rdfs:subClassOf ex:Zone ; rdfs:label "Agricultural" .
ex:Natur a owl:Class ; rdfs:subClassOf ex:Zone ; rdfs:label "Natural" .
ex:Urban a owl:Class ; rdfs:subClassOf ex:Zone ; rdfs:label "Urban" .

ex:a1 a ex:Agri  ; wgs:lat "48.0" ; wgs:long "2.0" .
ex:a2 a ex:Agri  ; wgs:lat "48.1" ; wgs:long "2.1" .
ex:n1 a ex:Natur ; wgs:lat "48.2" ; wgs:long "2.2" .
ex:u1 a ex:Urban ; wgs:lat "48.3" ; wgs:long "2.3" .
"""


def _graph(extra: str = "") -> rdflib.Graph:
    graph = rdflib.Graph()
    graph.parse(data=TTL + extra, format="turtle")
    return graph


def _classes(*names: str) -> list[str]:
    return [NS + name for name in names]


def test_two_kinds_get_two_colours() -> None:
    kinds = geo_shapes.kind_colours(_graph(), _classes("Agri", "Natur"))

    assert kinds[NS + "Agri"]["colour"] != kinds[NS + "Natur"]["colour"]


def test_same_kind_same_colour() -> None:
    kinds = geo_shapes.kind_colours(_graph(), _classes("Agri", "Agri", "Natur"))

    assert list(kinds) == _classes("Agri", "Natur")


def test_the_legend_names_each_kind_by_its_label() -> None:
    kinds = geo_shapes.kind_colours(_graph(), _classes("Agri", "Natur"))

    assert kinds[NS + "Agri"]["label"] == "Agricultural"


def test_colour_is_stable_when_the_order_changes() -> None:
    graph = _graph()

    first = geo_shapes.kind_colours(graph, _classes("Agri", "Natur", "Urban"))
    second = geo_shapes.kind_colours(graph, _classes("Urban", "Agri", "Natur"))

    assert first == second


def test_a_class_can_choose_its_own_colour() -> None:
    graph = _graph(f'<{NS}Urban> <https://ster.dev/ns/map#colour> "#C8A415" .')

    kinds = geo_shapes.kind_colours(graph, _classes("Agri", "Urban"))

    assert kinds[NS + "Urban"]["colour"] == "#c8a415"


def test_a_chosen_colour_is_not_given_to_another_kind() -> None:
    first = geo_shapes.KIND_PALETTE[0]
    graph = _graph(f'<{NS}Urban> <https://ster.dev/ns/map#colour> "{first}" .')

    kinds = geo_shapes.kind_colours(graph, _classes("Agri", "Natur", "Urban"))

    assert [k["colour"] for k in kinds.values()].count(first) == 1


@pytest.mark.parametrize(
    "hostile", ["red; background:url(//evil)", "#12", "javascript:alert(1)", ""]
)
def test_a_colour_that_is_not_plain_hex_is_ignored(hostile: str) -> None:
    graph = _graph(f'<{NS}Urban> <https://ster.dev/ns/map#colour> "{hostile}" .')

    kinds = geo_shapes.kind_colours(graph, _classes("Agri", "Urban"))

    assert kinds[NS + "Urban"]["colour"] in geo_shapes.KIND_PALETTE


def test_one_kind_alone_has_nothing_to_tell_apart() -> None:
    assert geo_shapes.kind_colours(_graph(), _classes("Agri", "Agri")) == {}


def test_more_kinds_than_the_palette_wrap_round() -> None:
    names = [f"{NS}K{i}" for i in range(len(geo_shapes.KIND_PALETTE) + 3)]

    kinds = geo_shapes.kind_colours(_graph(), names)

    assert len(kinds) == len(names)
    assert all(k["colour"] for k in kinds.values())


def test_a_place_without_a_class_has_no_kind() -> None:
    graph = _graph(f'<{NS}bare> <http://www.w3.org/2003/01/geo/wgs84_pos#lat> "1" .')

    assert geo_shapes.place_class(graph, rdflib.URIRef(NS + "bare")) is None
    assert geo_shapes.kind_colours(graph, ["", NS + "Agri"]) == {}


def test_the_kind_is_the_most_specific_class() -> None:
    graph = _graph(f"<{NS}a1> a <{NS}Zone> .")

    assert geo_shapes.place_class(graph, rdflib.URIRef(NS + "a1")) == rdflib.URIRef(NS + "Agri")


def test_place_record_carries_its_kind() -> None:
    record = place_record(_graph(), NS + "n1", True)

    assert record is not None
    assert record["kindUri"] == NS + "Natur"
    assert record["kind"] == "Natural"


def test_a_place_without_a_class_carries_an_empty_kind_uri() -> None:
    record = place_record(
        _graph(f'<{NS}bare> <http://www.w3.org/2003/01/geo/wgs84_pos#lat> "1" .'), NS + "bare", True
    )

    assert record is not None
    assert record["kindUri"] == ""
