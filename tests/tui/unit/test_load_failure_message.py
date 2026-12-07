"""What the screen says when a load fails: the file that cannot be read, which may not be the one opened."""

from __future__ import annotations

from pathlib import Path

import pytest

from ster.exceptions import FileParseError
from ster.tui.app import OntologyApp

from .test_tui_data import DEMO

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it


def _load_error_message(source: str, error: Exception, monkeypatch) -> str:  # noqa: ANN001
    app = OntologyApp(None, source=source, path=DEMO)
    messages: list[str] = []
    monkeypatch.setattr(app, "_set_loading_message", messages.append)

    app._show_load_error(error)

    (message,) = messages
    return message


def test_a_load_error_names_the_file_that_is_broken_not_the_one_opened_regression(
    monkeypatch,
) -> None:
    """Regression: "Unable to load corpus.ttl" was shown for a syntax error in another file read with it."""
    error = FileParseError(
        Path("/p/graphe/comparison.ttl"),
        "Parser error at line 26 column 28: a is not a valid RDF object",
    )

    message = _load_error_message("corpus.ttl", error, monkeypatch)

    assert message == (
        "Unable to load comparison.ttl: Parser error at line 26 column 28: a is not a valid RDF object"
        "\n(it is read together with corpus.ttl)\n\nPress q to quit."
    )


def test_a_load_error_in_the_file_opened_does_not_say_it_is_read_together_with_itself(
    monkeypatch,
) -> None:
    error = FileParseError(Path("/p/corpus.ttl"), "Parser error at line 3 column 1: bad")

    message = _load_error_message("corpus.ttl", error, monkeypatch)

    assert message == (
        "Unable to load corpus.ttl: Parser error at line 3 column 1: bad\n\nPress q to quit."
    )
