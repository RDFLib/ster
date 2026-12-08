"""A store that names its variables alphabetically must not turn a search result's URI into its label."""

from __future__ import annotations

import json

import pytest

from ster import sparql_endpoint as ep
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint

JSON = "application/sparql-results+json"
A_LABEL, AN_ADDRESS = "A label", "https://e/a"
SUBJECT_AND_LABEL = "SELECT ?s ?l WHERE { ?s <https://e/label> ?l }"


def _answering(names: list[str], bindings: list[dict[str, str]]) -> FakeEndpoint:
    """An endpoint that always answers with *names* as its variables, whatever the query lists."""
    body = {
        "head": {"vars": names},
        "results": {
            "bindings": [
                {name: {"type": "literal", "value": value} for name, value in row.items()}
                for row in bindings
            ]
        },
    }
    return FakeEndpoint((200, JSON, json.dumps(body).encode()))


def _ask(server: FakeEndpoint, text: str) -> ep.RemoteAnswer:
    try:
        return ep.query(EndpointSource(server.url), text, 5)
    finally:
        server.close()


def test_columns_follow_the_select_when_the_endpoint_names_them_alphabetically():
    server = _answering(["l", "s"], [{"l": A_LABEL, "s": AN_ADDRESS}])

    answer = _ask(server, SUBJECT_AND_LABEL)

    assert answer.columns == ["s", "l"]
    assert answer.rows == [[AN_ADDRESS, A_LABEL]]


def test_an_aggregate_alias_takes_its_place_in_the_list():
    server = _answering(["n", "s", "t"], [{"n": "3", "s": AN_ADDRESS, "t": "https://e/T"}])

    answer = _ask(
        server, "SELECT ?t (COUNT(?x) AS ?n) ?s WHERE { ?s a ?t . ?s ?p ?x } GROUP BY ?t ?s"
    )

    assert answer.columns == ["t", "n", "s"]
    assert answer.rows == [["https://e/T", "3", AN_ADDRESS]]


def test_distinct_and_a_prologue_do_not_change_the_rule():
    server = _answering(["a", "b"], [{"a": "1", "b": "2"}])

    answer = _ask(server, "PREFIX e: <https://e/> SELECT DISTINCT ?b ?a WHERE { ?a e:p ?b }")

    assert answer.columns == ["b", "a"]
    assert answer.rows == [["2", "1"]]


def test_select_star_keeps_the_endpoints_order():
    server = _answering(["o", "p", "s"], [{"o": "3", "p": "2", "s": "1"}])

    answer = _ask(server, "SELECT * WHERE { ?s ?p ?o }")

    assert answer.columns == ["o", "p", "s"]
    assert answer.rows == [["3", "2", "1"]]


@pytest.mark.parametrize("star", ["SELECT *", "select  *", "SELECT DISTINCT *", "SELECT REDUCED *"])
def test_every_spelling_of_select_star_is_left_alone(star):
    server = _answering(["b", "a"], [{"b": "2", "a": "1"}])

    assert _ask(server, f"{star} WHERE {{ ?a ?p ?b }}").columns == ["b", "a"]


def test_a_list_that_is_not_the_variables_answered_keeps_the_endpoints_order():
    # the endpoint left a variable out of its answer: the two lists no longer match, so nothing is guessed
    server = _answering(["s"], [{"s": AN_ADDRESS}])

    answer = _ask(server, SUBJECT_AND_LABEL)

    assert answer.columns == ["s"]


def test_a_query_this_parser_cannot_read_keeps_the_endpoints_order():
    server = _answering(["l", "s"], [{"l": A_LABEL, "s": AN_ADDRESS}])

    answer = _ask(server, "SELECT ?s ?l WHERE { this is not sparql")

    assert answer.columns == ["l", "s"]


def test_an_ask_has_no_columns_to_order():
    server = FakeEndpoint((200, JSON, json.dumps({"head": {}, "boolean": True}).encode()))

    answer = _ask(server, "ASK { ?s ?p ?o }")

    assert answer.columns == []
    assert answer.boolean is True


def test_an_endpoint_that_already_answers_in_order_is_untouched():
    server = _answering(["s", "l"], [{"s": AN_ADDRESS, "l": A_LABEL}])

    answer = _ask(server, SUBJECT_AND_LABEL)

    assert answer.columns == ["s", "l"]
    assert answer.rows == [[AN_ADDRESS, A_LABEL]]
