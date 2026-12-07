"""BDD step definitions for tests/features/tui/load_error.feature."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Static

from ster import server_settings
from ster.tui.app import OntologyApp
from ster.tui.app._constants import _LOADING_SELECTOR
from tests.support.broken_turtle import GOOD, STRAY

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/tui/load_error.feature")


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    from ster.nav import prefs

    monkeypatch.setattr(prefs, "_prefs_path", lambda: tmp_path / "prefs.json")
    monkeypatch.setattr(prefs, "_lang_prefs_path", lambda: tmp_path / "lang.json")
    monkeypatch.setattr(prefs, "_configured_langs_path", lambda: tmp_path / "clangs.json")
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "server_config.json")
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "api_token")
    return {"dir": tmp_path, "shown": ""}


@given(parsers.parse('a project with the file "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def a_project(ctx: dict[str, Any], name: str) -> None:
    (ctx["dir"] / name).write_text(GOOD, encoding="utf-8")


@given(parsers.parse('the file "{name}" has a stray "ex:" alone on a line, after accented text'))  # noqa: V103  # pytest-bdd step, collected by decorator
def stray_prefix(ctx: dict[str, Any], name: str) -> None:
    (ctx["dir"] / name).write_text(STRAY, encoding="utf-8")


@given(parsers.parse('the file "{name}" is cut short'))  # noqa: V103  # pytest-bdd step, collected by decorator
def cut_short(ctx: dict[str, Any], name: str) -> None:
    (ctx["dir"] / name).write_text('{"@id": ', encoding="utf-8")


def _open(ctx: dict[str, Any], settle: Any, opened: str, together: list[str]) -> None:
    """Open ster on *opened* with *together* read with it, and keep what the screen says once the load has failed."""
    main = ctx["dir"] / opened
    context = [ctx["dir"] / name for name in together]

    async def scenario() -> None:
        app = OntologyApp(
            None,
            source=opened,
            path=main,
            progressive_startup=True,
            context=context or None,
        )
        async with app.run_test(size=(120, 40)) as pilot:

            def failed() -> bool:
                return "Unable to load" in str(app.query_one(_LOADING_SELECTOR, Static).render())

            assert await settle(pilot, failed)
            ctx["shown"] = str(app.query_one(_LOADING_SELECTOR, Static).render())

    asyncio.run(scenario())


@when(parsers.parse('ster is opened on "{opened}" with "{other}" read with it'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_with_context(ctx: dict[str, Any], settle: Any, opened: str, other: str) -> None:
    _open(ctx, settle, opened, [other])


@when(parsers.parse('ster is opened on "{opened}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_alone(ctx: dict[str, Any], settle: Any, opened: str) -> None:
    _open(ctx, settle, opened, [])


@then(parsers.parse('ster says it cannot load "{name}" at line {line:d} column {column:d}'))  # noqa: V103  # pytest-bdd step, collected by decorator
def says_where(ctx: dict[str, Any], name: str, line: int, column: int) -> None:
    assert f"Unable to load {name}: Parser error at line {line} column {column}:" in ctx["shown"]


@then(parsers.parse('ster says it cannot load "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def says_which(ctx: dict[str, Any], name: str) -> None:
    assert f"Unable to load {name}: " in ctx["shown"]


@then(parsers.parse('ster says "{name}" is read together with "{opened}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def says_together(ctx: dict[str, Any], name: str, opened: str) -> None:
    assert f"Unable to load {name}: " in ctx["shown"]
    assert f"(it is read together with {opened})" in ctx["shown"]


@then("ster does not say a file is read together with another")  # noqa: V103  # pytest-bdd step, collected by decorator
def says_no_together(ctx: dict[str, Any]) -> None:
    assert "read together" not in ctx["shown"]


@then("ster does not show a byte string")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_bytes(ctx: dict[str, Any]) -> None:
    assert "b'" not in ctx["shown"]
    assert "<>" not in ctx["shown"]
