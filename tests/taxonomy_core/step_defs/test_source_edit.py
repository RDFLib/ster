"""BDD step definitions for tests/features/core/source_edit.feature."""

from __future__ import annotations

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster.source_edit import (
    count_changes,
    foreign_diagnostics,
    parse_turtle,
    same_statements,
)

pytestmark = [pytest.mark.mutation]  # noqa: V107  # pytest reads it to select the mutation tests

scenarios("../../features/core/source_edit.feature")

_ENTITY, _ORIGINAL, _TEXT, _PARSED = "entity", "original", "text", "parsed"


@pytest.fixture
def ctx() -> dict:
    return {}


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the pane of "{name}" in the namespace "{namespace}", saying:'),
)
def given_pane(ctx, name, namespace, docstring):
    ctx[_ENTITY] = namespace + name.split(":", 1)[1]
    ctx[_ORIGINAL] = parse_turtle(docstring).graph
    ctx[_TEXT] = docstring


@given("the pane saying:")  # noqa: V103  # pytest-bdd reads it
def given_pane_saying(ctx, docstring):
    ctx[_ORIGINAL] = parse_turtle(docstring).graph
    ctx[_TEXT] = docstring


@given("the text is changed to:")  # noqa: V103  # pytest-bdd reads it
def given_changed(ctx, docstring):
    ctx[_TEXT] = docstring


@when("the text is read")  # noqa: V103  # pytest-bdd reads it
def when_read(ctx):
    ctx[_PARSED] = parse_turtle(ctx[_TEXT])


@then("it parses with no diagnostics")  # noqa: V103  # pytest-bdd reads it
def then_parses(ctx):
    assert ctx[_PARSED].ok
    assert ctx[_PARSED].diagnostics == ()


@then("it does not parse")  # noqa: V103  # pytest-bdd reads it
def then_not_parse(ctx):
    assert not ctx[_PARSED].ok
    assert ctx[_PARSED].graph is None


@then(parsers.parse("there is a diagnostic on line {line:d}"))  # noqa: V103  # pytest-bdd reads it
def then_line(ctx, line):
    (diagnostic,) = ctx[_PARSED].diagnostics
    assert diagnostic.line == line
    assert diagnostic.message


@then("it says the same as the original")  # noqa: V103  # pytest-bdd reads it
def then_same(ctx):
    assert same_statements(ctx[_ORIGINAL], ctx[_PARSED].graph)
    assert count_changes(ctx[_ORIGINAL], ctx[_PARSED].graph) == (0, 0)


@then(parsers.parse("{added:d} statement is added and {removed:d} removed"))  # noqa: V103
def then_counts(ctx, added, removed):
    assert not same_statements(ctx[_ORIGINAL], ctx[_PARSED].graph)
    assert count_changes(ctx[_ORIGINAL], ctx[_PARSED].graph) == (added, removed)


@then(parsers.parse('the other subject "{name}" is flagged on line {line:d}'))  # noqa: V103
def then_foreign(ctx, name, line):
    (diagnostic,) = foreign_diagnostics(ctx[_PARSED].graph, ctx[_ENTITY], ctx[_TEXT])
    assert diagnostic.line == line
    assert name in diagnostic.message
