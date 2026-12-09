"""BDD step definitions for tests/features/tui/turtle_highlight.feature."""

from __future__ import annotations

import pytest
from pytest_bdd import parsers, scenarios, then, when

from ster.tui.turtle_highlight import spans

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

scenarios("../../features/tui/turtle_highlight.feature")

_LINE, _MARKS = "line", "marks"


@pytest.fixture
def ctx() -> dict:
    return {}


@when(parsers.parse("the line '{line}' is coloured"))  # noqa: V103  # pytest-bdd reads it
def when_coloured(ctx, line):
    ctx[_LINE] = line
    ctx[_MARKS] = {line[s:e]: name for s, e, name in spans(line)}


_QUOTED = (
    r"(?P<text>\"[^\"]*\"|'[^']*')"  # "text", or 'text' when the text itself holds double quotes
)


@then(parsers.re(_QUOTED + r' is coloured "(?P<name>[^"]+)"'))  # noqa: V103  # pytest-bdd reads it
def then_coloured(ctx, text, name):
    assert ctx[_MARKS][text[1:-1]] == name


@then(parsers.parse('the text from the hash on is coloured "{name}"'))  # noqa: V103  # pytest-bdd reads it
def then_comment(ctx, name):
    line = ctx[_LINE]
    assert ctx[_MARKS][line[line.index("#") :]] == name


@then("nothing is coloured")  # noqa: V103  # pytest-bdd reads it
def then_nothing(ctx):
    assert ctx[_MARKS] == {}
