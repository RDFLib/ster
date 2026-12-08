"""BDD step definitions for tests/features/tui/undo.feature.

The When steps record what the person does; the first Then plays it all in one app, as Textual wants its
event loop and its contexts kept together, and the Thens read what was left.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from ster import store
from ster.core.commands import OwlCreateClass, OwlSetLabel
from ster.nav.actions import Menu, key_label, menu_entries
from ster.tui.app import OntologyApp

pytestmark = pytest.mark.tui  # noqa: V107  # pytest reads it

scenarios("../../features/tui/undo.feature")

OWL = """\
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/{ns}#> .
<https://example.org/{ns}#> a owl:Ontology .
ex:{cls} a owl:Class ; rdfs:label "{cls}"@en .
"""
_GEAR_FILE, _PARTS_FILE, _UTF8 = "gear.ttl", "parts.ttl", "utf-8"
_GEAR_NS, _PARTS_NS = "gear", "parts"
_NS = {"Wheel": _GEAR_NS, "Bolt": _PARTS_NS, "Nut": _PARTS_NS}
_FOLDER, _APP, _SCRIPT, _OFFERED, _PLAYED = "folder", "app", "script", "offered", "played"


def _uri(name: str) -> str:
    return f"https://example.org/{_NS[name]}#{name}"


@pytest.fixture
def ctx(tmp_path: Path) -> dict:
    gear, parts = tmp_path / _GEAR_FILE, tmp_path / _PARTS_FILE
    gear.write_text(OWL.format(ns=_GEAR_NS, cls="Wheel"), encoding=_UTF8)
    parts.write_text(OWL.format(ns=_PARTS_NS, cls="Bolt"), encoding=_UTF8)
    app = OntologyApp(
        store.load(gear, context=[parts], unlock=[parts]),
        source=_GEAR_FILE,
        path=gear,
        context=[parts],
    )
    app._unlocked_files = [parts]
    return {_FOLDER: tmp_path, _APP: app, _SCRIPT: [], _PLAYED: False}


async def _settle(app, pilot) -> None:
    for _ in range(3):  # lets the repaint after a change finish
        await pilot.pause()
    await app.workers.wait_for_complete()


def _offered_now(app) -> tuple[bool, bool]:
    return app.check_action("undo", ()) is True, app.check_action("redo", ()) is True


def _play(ctx) -> None:
    """Do what the person did, once, in one app."""
    if ctx[_PLAYED]:
        return
    app = ctx[_APP]

    async def scenario() -> None:
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            for act in ctx[_SCRIPT]:
                await act(app, pilot)
                await _settle(app, pilot)
            ctx[_OFFERED] = _offered_now(app)

    asyncio.run(scenario())
    ctx[_PLAYED] = True


@given(  # noqa: V103  # pytest-bdd reads it
    parsers.parse(
        '"gear.ttl" with the class "Wheel", and "parts.ttl" read beside it and editable with the class "Bolt"'
    )
)
def given_files(ctx):
    assert (ctx[_FOLDER] / _GEAR_FILE).exists()


@when(parsers.parse('the label of "{name}" is set to "{value}"'))  # noqa: V103  # pytest-bdd reads it
def when_labelled(ctx, name, value):
    async def act(app, _pilot):
        app._apply_command(OwlSetLabel(app._path, _uri(name), "en", value))

    ctx[_SCRIPT].append(act)


@when(parsers.parse('a class "{name}" is created in the namespace of "parts.ttl"'))  # noqa: V103
def when_created(ctx, name):
    async def act(app, _pilot):
        uri = _uri(name)
        app._apply_command(OwlCreateClass(app._path, uri, None, (("en", name),)), select=uri)

    ctx[_SCRIPT].append(act)


@when(parsers.parse('"{name}" is locked in the Files menu'))  # noqa: V103  # pytest-bdd reads it
def when_locked(ctx, name):
    async def act(app, _pilot):
        app.toggle_lock(ctx[_FOLDER] / name)

    ctx[_SCRIPT].append(act)


@when(parsers.parse('the person presses "{key}"'))  # noqa: V103  # pytest-bdd reads it
def when_pressed(ctx, key):
    async def act(_app, pilot):
        await pilot.press(key)

    ctx[_SCRIPT].append(act)


def _label(taxonomy, name: str) -> str:
    (label,) = [x.value for x in taxonomy.owl_classes[_uri(name)].labels if x.lang == "en"]
    return label


@then(  # noqa: V103  # pytest-bdd reads it
    parsers.parse('the label of "{name}" is "{value}" in the editor and in "{file}"')
)
def then_label(ctx, name, value, file):
    _play(ctx)
    assert _label(ctx[_APP].tax, name) == value
    assert _label(store.load(ctx[_FOLDER] / file), name) == value


@then(parsers.parse('"{name}" is in neither file nor in the editor'))  # noqa: V103  # pytest-bdd reads it
def then_gone(ctx, name):
    _play(ctx)
    assert _uri(name) not in ctx[_APP].tax.owl_classes
    for file in (_GEAR_FILE, _PARTS_FILE):
        assert name not in (ctx[_FOLDER] / file).read_text(encoding=_UTF8)


@then("undo and redo are not offered")  # noqa: V103  # pytest-bdd reads it
def then_none(ctx):
    _play(ctx)
    assert ctx[_OFFERED] == (False, False)


@then("undo is offered and redo is not")  # noqa: V103  # pytest-bdd reads it
def then_undo(ctx):
    _play(ctx)
    assert ctx[_OFFERED] == (True, False)


@then("redo is offered and undo is not")  # noqa: V103  # pytest-bdd reads it
def then_redo(ctx):
    _play(ctx)
    assert ctx[_OFFERED] == (False, True)


@then('the File menu lists "Undo" and "Redo" with their keys')  # noqa: V103  # pytest-bdd reads it
def then_menu(ctx):
    entries = [(e.label, key_label(e.keys)) for e in menu_entries(Menu.FILE)]
    assert ("Undo", "u") in entries and ("Redo", "U") in entries
    labels = [label for label, _ in entries]
    assert labels.index("Files…") < labels.index("Undo") < labels.index("Redo")
