"""BDD step definitions for tests/features/tui/syntax_errors.feature."""

from __future__ import annotations

import asyncio
import stat
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from textual.widgets import Button, Static

from ster import editor_launch, server_settings
from ster.tui.app import OntologyApp
from ster.tui.repair_diff_modal import RepairDiffModal
from ster.tui.syntax_problems_modal import SyntaxProblemsModal
from tests.support.broken_turtle import GOOD, KEPT, MISTAKES, STRAY
from tests.support.turtle_parse import parse_turtle

pytestmark = [pytest.mark.tui, pytest.mark.mutation]  # noqa: V107  # pytest reads it

scenarios("../../features/tui/syntax_errors.feature")

_RECORD = '#!/bin/sh\nprintf \'%s\' "$*" > "$0.tmp" && /bin/mv "$0.tmp" "$0.args"\n'


class _Session:
    """One running app that the steps of a scenario drive in turn.

    Textual's test context must be entered and left by the same task, so the app lives in one task of the session's
    event loop, and each step sends it the work to do as a coroutine function and waits for the answer.
    """

    def __init__(self, settle: Callable[..., Awaitable[bool]]) -> None:
        self.loop = asyncio.new_event_loop()
        self._settle = settle
        self.app: OntologyApp | None = None
        self.pilot: Any = None
        self._jobs: (
            asyncio.Queue[tuple[Callable[[], Awaitable[Any]], asyncio.Future[Any]] | None] | None
        ) = None
        self._task: asyncio.Task[None] | None = None

    def start(self, app: OntologyApp) -> None:
        self.app = app
        self._jobs = asyncio.Queue()
        ready: asyncio.Future[None] = self.loop.create_future()

        async def serve() -> None:
            async with app.run_test(size=(150, 50)) as pilot:
                self.pilot = pilot
                ready.set_result(None)
                while (job := await self._jobs.get()) is not None:
                    work, done = job
                    try:
                        done.set_result(await work())
                    except BaseException as error:  # noqa: BLE001  # handed back to the step that asked
                        done.set_exception(error)

        self._task = self.loop.create_task(serve())
        self.loop.run_until_complete(ready)

    def run(self, work: Callable[[], Awaitable[Any]]) -> Any:
        assert self._jobs is not None
        done: asyncio.Future[Any] = self.loop.create_future()
        self._jobs.put_nowait((work, done))
        return self.loop.run_until_complete(done)

    def until(self, predicate: Callable[[], bool]) -> bool:
        return self.run(lambda: self._settle(self.pilot, predicate))

    def press(self, button: Button) -> None:
        # Pressed in code, not clicked: a click is placed by the layout, and a window that has not been laid out
        # yet (the suite under load) takes it for a miss and the step then waits for a screen that never opens.
        async def pressed() -> None:
            button.press()
            await self.pilot.pause()

        self.run(pressed)

    def close(self) -> None:
        if self._task is not None and self._jobs is not None:
            self._jobs.put_nowait(None)
            self.loop.run_until_complete(self._task)
        self.loop.close()


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settle: Any) -> Iterator[dict[str, Any]]:
    from ster.nav import prefs

    monkeypatch.setattr(prefs, "_prefs_path", lambda: tmp_path / "prefs.json")
    monkeypatch.setattr(prefs, "_lang_prefs_path", lambda: tmp_path / "lang.json")
    monkeypatch.setattr(prefs, "_configured_langs_path", lambda: tmp_path / "clangs.json")
    monkeypatch.setattr(server_settings, "_SERVER_CONFIG_FILE", tmp_path / "server_config.json")
    monkeypatch.setattr(server_settings, "_TOKEN_FILE", tmp_path / "api_token")
    commands = tmp_path / "commands"
    commands.mkdir()
    monkeypatch.setattr(  # a real editor on this machine must not answer
        "ster.editor_launch.shutil.which",
        lambda program: str(commands / program) if (commands / program).exists() else None,
    )
    monkeypatch.setattr("ster.editor_launch.APPLICATION_FOLDERS", ())
    project = tmp_path / "project"
    project.mkdir()
    session = _Session(settle)
    yield {
        "project": project,
        "commands": commands,
        "session": session,
        "original": {},
        "context": [],
    }
    session.close()


def _write(ctx: dict[str, Any], name: str, text: str) -> Path:
    path = ctx["project"] / name
    path.write_text(text, encoding="utf-8")
    ctx["original"][name] = text
    return path


def _screen_text(ctx: dict[str, Any]) -> str:
    """Everything the screen on top says, one line each."""
    app = ctx["session"].app
    return "\n".join(str(widget.render()) for widget in app.screen.query(Static))


def _buttons(ctx: dict[str, Any]) -> list[Button]:
    return list(ctx["session"].app.screen.query(Button))


def _button(ctx: dict[str, Any], label: str) -> Button:
    found = [b for b in _buttons(ctx) if str(b.label).startswith(label)]
    assert found, f"no button starts with {label!r}: {[str(b.label) for b in _buttons(ctx)]}"
    return found[0]


# ── Given ────────────────────────────────────────────────────────────────────


@given(parsers.parse('a project folder with the ontology file "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def a_project(ctx: dict[str, Any], name: str) -> None:
    _write(ctx, name, GOOD)


@given(parsers.parse('"{name}" has {mistake}'))  # noqa: V103  # pytest-bdd step, collected by decorator
def has_mistake(ctx: dict[str, Any], name: str, mistake: str) -> None:
    _write(ctx, name, MISTAKES[mistake])


@given(parsers.parse('"{name}" holds a stray "ex:" alone on a line and then a good class "Kept"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def has_stray_then_kept(ctx: dict[str, Any], name: str) -> None:
    _write(ctx, name, STRAY + KEPT)


@given(  # noqa: V103  # pytest-bdd step, collected by decorator
    parsers.parse(
        'the file "{name}" holds a stray "ex:" alone on a line and then a good class "Kept"'
    )
)
def file_has_stray_then_kept(ctx: dict[str, Any], name: str) -> None:
    _write(ctx, name, STRAY + KEPT)


@given(parsers.parse('the file "{name}" has a stray "ex:" alone on a line'))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_has_stray(ctx: dict[str, Any], name: str) -> None:
    _write(ctx, name, STRAY)


@given(parsers.parse('the file "{name}" declares "{prefix}" as "{iri}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def file_declares(ctx: dict[str, Any], name: str, prefix: str, iri: str) -> None:
    _write(ctx, name, f"@prefix {prefix} <{iri}> .\n" + GOOD)


@given(parsers.parse('the "{program}" command is on PATH'))  # noqa: V103  # pytest-bdd step, collected by decorator
def command_on_path(ctx: dict[str, Any], program: str) -> None:
    command = ctx["commands"] / program
    command.write_text(_RECORD)
    command.chmod(command.stat().st_mode | stat.S_IXUSR)


@given("no code editor command is on PATH")  # noqa: V103  # pytest-bdd step, collected by decorator
def no_command() -> None:
    """The folder of commands starts empty."""


# ── When ─────────────────────────────────────────────────────────────────────


def _open(ctx: dict[str, Any], main: str, together: list[str]) -> None:
    project = ctx["project"]
    context = [project / name for name in together]
    app = OntologyApp(
        None,
        source=main,
        path=project / main,
        progressive_startup=True,
        context=context or None,
    )
    session: _Session = ctx["session"]
    session.start(app)
    assert session.until(lambda: isinstance(app.screen, SyntaxProblemsModal)), (
        "nothing was declared"
    )


@when(parsers.parse('ster is opened on "{main}" with "{other}" read with it'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_with_context(ctx: dict[str, Any], main: str, other: str) -> None:
    _open(ctx, main, [other])


@when(parsers.parse('ster is opened on "{main}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_alone(ctx: dict[str, Any], main: str) -> None:
    _open(ctx, main, [])


def _loaded(ctx: dict[str, Any]) -> bool:
    app = ctx["session"].app
    return bool(app._loaded_successfully) and not app._loading


@when(parsers.parse('I choose "{label}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def choose(ctx: dict[str, Any], label: str) -> None:
    session: _Session = ctx["session"]
    session.press(_button(ctx, label))
    if label.startswith("Fix and reload"):
        assert session.until(lambda: isinstance(session.app.screen, RepairDiffModal))
    elif label.startswith("Open anyway"):
        assert session.until(lambda: _loaded(ctx))


@when("I confirm the change")  # noqa: V103  # pytest-bdd step, collected by decorator
def confirm(ctx: dict[str, Any]) -> None:
    session: _Session = ctx["session"]
    session.press(_button(ctx, "Apply and reload"))
    assert session.until(lambda: not isinstance(session.app.screen, RepairDiffModal))
    # The write happens in the callback of the window, after it has gone: wait for the backup, which is made first.
    assert session.until(lambda: bool(list(ctx["project"].glob("*.bak*"))))
    assert session.until(lambda: _loaded(ctx))


@when("I decline the change")  # noqa: V103  # pytest-bdd step, collected by decorator
def decline(ctx: dict[str, Any]) -> None:
    session: _Session = ctx["session"]
    session.press(_button(ctx, "Cancel"))
    assert session.until(lambda: isinstance(session.app.screen, SyntaxProblemsModal)), (
        type(session.app.screen).__name__,
        _screen_text(ctx)[:600],
    )


@when(parsers.parse('I open the line in "{label}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def open_line(ctx: dict[str, Any], label: str) -> None:
    session: _Session = ctx["session"]
    session.press(_button(ctx, f"Open in {label} at line"))
    assert session.until(
        lambda: any(Path(str(p) + ".args").exists() for p in ctx["commands"].iterdir())
    )


def _open_problems(session: _Session) -> None:
    """Ask for the Problems list from inside the app's loop, as a key press would, and wait for the window."""

    async def ask() -> None:
        assert session.app is not None
        session.app.action_problems()

    session.run(ask)
    assert session.until(lambda: isinstance(session.app.screen, SyntaxProblemsModal))


@when("the Problems list is opened")  # noqa: V103  # pytest-bdd step, collected by decorator
def open_list(ctx: dict[str, Any]) -> None:
    _open_problems(ctx["session"])


# ── Then ─────────────────────────────────────────────────────────────────────


@then(parsers.parse('ster declares "{name}" as {kind} at line {line:d} column {column:d}'))  # noqa: V103  # pytest-bdd step, collected by decorator
def declares(ctx: dict[str, Any], name: str, kind: str, line: int, column: int) -> None:
    editable = kind == "an editable file"
    word = "editable" if editable else "read-only: ster never writes it"
    expected = f"{name}  ·  {word}  ·  line {line}, column {column}"
    ctx["session"].until(
        lambda: expected in _screen_text(ctx)
    )  # the window opens after a worker has read the file
    assert expected in _screen_text(ctx), _screen_text(ctx)


@then("the lines around the error are shown with line 8 marked")  # noqa: V103  # pytest-bdd step, collected by decorator
def excerpt_shown(ctx: dict[str, Any]) -> None:
    ctx["session"].until(
        lambda: "> 8 | " in _screen_text(ctx)
    )  # the window opens after a worker has read the file
    text = _screen_text(ctx)
    assert "> 8 | ex:C a owl:Class ." in text
    assert "  6 | ex:" in text


@then(parsers.parse('ster offers the repair "{label}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def offers_repair(ctx: dict[str, Any], label: str) -> None:
    offer = f"✓ {label}"
    ctx["session"].until(
        lambda: offer in _screen_text(ctx)
    )  # the window opens after a worker has read the file
    assert offer in _screen_text(ctx), _screen_text(ctx)


@then(parsers.parse('ster offers no repair for "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def offers_no_repair(ctx: dict[str, Any], name: str) -> None:
    assert "✓" not in _screen_text(ctx)
    assert not [b for b in _buttons(ctx) if str(b.label).startswith("Fix and reload")]


@then("ster offers to open the line in an editor and to open anyway")  # noqa: V103  # pytest-bdd step, collected by decorator
def offers_the_way_out(ctx: dict[str, Any]) -> None:
    assert _button(ctx, "Open anyway")
    by_hand = "To edit it by hand:" in _screen_text(ctx)
    in_an_editor = any(str(b.label).startswith("Open in ") for b in _buttons(ctx))
    assert by_hand or in_an_editor


@then(parsers.parse('the diff shows the change to "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def diff_shown(ctx: dict[str, Any], name: str) -> None:
    lines = _screen_text(ctx).splitlines()
    assert f"--- {name}" in lines
    assert any(line[:1] in "+-" and line[:3] not in ("+++", "---") for line in lines)


@then(parsers.parse('"{name}" was repaired and its old text kept in "{backup}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def repaired(ctx: dict[str, Any], name: str, backup: str) -> None:
    project = ctx["project"]
    assert (project / backup).read_text(encoding="utf-8") == ctx["original"][name]
    now = (project / name).read_text(encoding="utf-8")
    assert now != ctx["original"][name]
    assert parse_turtle(now) is None


@then(parsers.parse('ster opens "{name}" with its entities'))  # noqa: V103  # pytest-bdd step, collected by decorator
def opens_with_entities(ctx: dict[str, Any], name: str) -> None:
    session: _Session = ctx["session"]
    assert session.until(lambda: _loaded(ctx))
    assert session.app.tax.owl_classes


@then(parsers.parse('"{name}" declares "{prefix}" as "{iri}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def declares_prefix(ctx: dict[str, Any], name: str, prefix: str, iri: str) -> None:
    assert f"@prefix {prefix} <{iri}> ." in (ctx["project"] / name).read_text(encoding="utf-8")


@then(parsers.parse('"{name}" is unchanged'))  # noqa: V103  # pytest-bdd step, collected by decorator
def unchanged(ctx: dict[str, Any], name: str) -> None:
    assert (ctx["project"] / name).read_text(encoding="utf-8") == ctx["original"][name]


@then(parsers.parse('no backup of "{name}" was written'))  # noqa: V103  # pytest-bdd step, collected by decorator
def no_backup(ctx: dict[str, Any], name: str) -> None:
    assert not list(ctx["project"].glob(f"{name}.bak*"))


@then(parsers.parse('ster still declares "{name}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def still_declares(ctx: dict[str, Any], name: str) -> None:
    assert name in _screen_text(ctx)


@then(parsers.parse('"{program}" was started with the place "{where}"'))  # noqa: V103  # pytest-bdd step, collected by decorator
def started_at(ctx: dict[str, Any], program: str, where: str) -> None:
    arguments = Path(str(ctx["commands"] / program) + ".args").read_text()
    assert arguments.replace(f"{ctx['project']}/", "") == where


@then(parsers.parse('ster shows the place "{where}" to open by hand'))  # noqa: V103  # pytest-bdd step, collected by decorator
def shows_place(ctx: dict[str, Any], where: str) -> None:
    assert f"To edit it by hand: {ctx['project']}/{where}" in _screen_text(ctx)


@then(parsers.parse('the class "Kept" of "{name}" is in the tree'))  # noqa: V103  # pytest-bdd step, collected by decorator
def kept_in_tree(ctx: dict[str, Any], name: str) -> None:
    tax = ctx["session"].app.tax
    assert "https://example.org/Kept" in tax.owl_classes
    if name != "main.ttl":
        assert tax.context_source["https://example.org/Kept"] == ctx["project"] / name


@then("ster says statements were left out")  # noqa: V103  # pytest-bdd step, collected by decorator
def says_left_out(ctx: dict[str, Any]) -> None:
    app = ctx["session"].app
    assert ctx["session"].until(
        lambda: any("Opened without" in n.message for n in app._notifications)
    )


@then(  # noqa: V103  # pytest-bdd step, collected by decorator
    parsers.parse(
        'the Problems list shows the statement of "{name}" at lines {first:d} to {last:d}'
    )
)
def list_shows(ctx: dict[str, Any], name: str, first: int, last: int) -> None:
    session: _Session = ctx["session"]
    _open_problems(session)
    assert f"{name}  ·  " in _screen_text(ctx)
    assert f"lines {first}-{last}" in _screen_text(ctx)


@then("an edit is refused with the reason that statements were left out")  # noqa: V103  # pytest-bdd step, collected by decorator
def edit_refused(ctx: dict[str, Any]) -> None:
    app = ctx["session"].app
    assert app._service is None
    assert "could not be read, and saving would delete them" in app._read_only_message()


@then("the Problems list has no statement left out")  # noqa: V103  # pytest-bdd step, collected by decorator
def nothing_left_out(ctx: dict[str, Any]) -> None:
    session: _Session = ctx["session"]
    assert session.until(lambda: not session.app.tax.load_problems)


@then("ster says the file reads now")  # noqa: V103  # pytest-bdd step, collected by decorator
def says_reads_now(ctx: dict[str, Any]) -> None:
    app = ctx["session"].app

    def said() -> bool:
        return any("The file reads now" in n.message for n in app._notifications)

    ctx["session"].until(said)  # the notice comes when the reload that follows the repair is done
    assert said()


@then("an edit is accepted")  # noqa: V103  # pytest-bdd step, collected by decorator
def edit_accepted(ctx: dict[str, Any]) -> None:
    session: _Session = ctx["session"]
    session.until(lambda: session.app._service is not None)
    assert session.app._service is not None


_ = (
    editor_launch,
    MISTAKES,
)  # imported for the patches the fixture makes and the table the steps read
