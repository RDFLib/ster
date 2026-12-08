"""BDD step definitions for tests/features/mcp/live_column_order.feature."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from ster import sparql_endpoint as ep
from ster.live_source import attach_live_endpoint
from ster.model import Taxonomy
from ster.sparql_endpoint import EndpointSource
from tests.support.fake_endpoint import FakeEndpoint
from tests.support.mcp_calls import call_tool

scenarios("../../features/mcp/live_column_order.feature")

ADDRESS, LABEL = "https://example.org/e#a", "A label"
ALPHABETICAL = ["l", "s"]
SERVER, ANSWER, TAXONOMY = "server", "answer", "taxonomy"


def _alphabetical(_query: str):
    body = {
        "head": {"vars": ALPHABETICAL},
        "results": {
            "bindings": [
                {"l": {"type": "literal", "value": LABEL}, "s": {"type": "uri", "value": ADDRESS}}
            ]
        },
    }
    return 200, "application/sparql-results+json", json.dumps(body).encode()


@pytest.fixture
def ctx(tmp_path, monkeypatch) -> dict[str, Any]:
    monkeypatch.setattr(ep, "_CONFIG_FILE", tmp_path / "endpoint.json")
    state: dict[str, Any] = {}
    yield state
    if SERVER in state:
        state[SERVER].close()


@given("a live SPARQL endpoint that names its variables alphabetically")  # noqa: V103
def alphabetical_endpoint(ctx):
    ctx[SERVER] = FakeEndpoint(_alphabetical)
    taxonomy = Taxonomy()
    attach_live_endpoint(taxonomy, EndpointSource(ctx[SERVER].url))
    ctx[TAXONOMY] = taxonomy


@when("an agent asks for the subject and its label")  # noqa: V103
def ask_subject_and_label(ctx):
    ctx[ANSWER] = call_tool(
        ctx[TAXONOMY], "run_sparql", query="SELECT ?s ?l WHERE { ?s ?p ?l } LIMIT 5"
    )


@when("an agent asks for everything with SELECT *")  # noqa: V103
def ask_star(ctx):
    ctx[ANSWER] = call_tool(
        ctx[TAXONOMY], "run_sparql", query="SELECT * WHERE { ?s ?p ?l } LIMIT 5"
    )


@then("the columns are the subject then the label")  # noqa: V103
def columns_in_order(ctx):
    assert ctx[ANSWER]["columns"] == ["s", "l"]


@then("each row has the address first and the label second")  # noqa: V103
def rows_in_order(ctx):
    assert ctx[ANSWER]["rows"] == [[ADDRESS, LABEL]]


@then("the columns are the ones the endpoint named, in its order")  # noqa: V103
def columns_as_given(ctx):
    assert ctx[ANSWER]["columns"] == ALPHABETICAL
