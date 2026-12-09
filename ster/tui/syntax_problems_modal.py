"""The window that declares the files ster cannot read, and what can be done about each.

It is shown when a project fails to open (ster declares every file at fault, not only the first one the parser
met) and again from the Problems list once the project was opened anyway, with the statements that were left out.
Nothing in it changes a file: each choice is handed back to the application, which asks again before writing.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Static

from ..editor_launch import FoundEditor
from .hint_bar import Hint
from .modal import ModalBase

_CANCEL = "cancel"
FIX, OPEN, QUIT, CLOSE, LINT = "fix", "open", "quit", "close", "lint"
LOAD, LIST = "load", "list"  # opened because the project failed to open, or from the Problems list


@dataclass(frozen=True)
class Place:
    """Where in a file: its lines (one for a place, several for a statement that was left out) and the column."""

    first_line: int
    last_line: int
    column: int


@dataclass(frozen=True)
class ProblemRow:
    """One place ster could not read: the file, where, what the parser said, and the repairs that are sure."""

    path: Path
    editable: bool
    place: Place
    message: str
    excerpt: str
    note: str = ""  # what was left out, when it is more than the statement
    repairs: tuple[str, ...] = ()


Choice = tuple  # ("fix",), ("open",), ("quit",), ("close",), ("lint",) or ("edit", row index, editor index)


_CSS = """
    #syntax-box { width: 90%; max-width: 110; max-height: 92%; }
    #syntax-rows { height: auto; max-height: 26; margin: 1 0; }
    #syntax-box .syntax-title { text-style: bold; margin-top: 1; }
    #syntax-box .syntax-message { color: $error; }
    #syntax-box .syntax-excerpt { color: $text-muted; }
    #syntax-box .syntax-repair { color: $success; }
    #syntax-box .syntax-note { color: $warning; }
    #syntax-box .syntax-buttons { height: auto; margin-top: 1; }
    #syntax-box Button { width: auto; margin-right: 1; }
    """


class SyntaxProblemsModal(ModalBase[Choice | None]):
    """Lists *rows* and dismisses with the choice made, or None to cancel."""

    DEFAULT_CSS = _CSS  # noqa: V107  # Textual reads it

    BINDINGS = [Binding("escape", _CANCEL, "Cancel")]

    def __init__(
        self,
        rows: list[ProblemRow],
        editors: list[FoundEditor],
        mode: str = LOAD,
        lint_problems: bool = False,
    ) -> None:
        super().__init__()
        self._rows = rows
        self._editors = editors
        self._mode = mode
        self._lint_problems = lint_problems

    @property
    def repair_count(self) -> int:
        return sum(len(row.repairs) for row in self._rows if row.editable)

    def compose(self) -> ComposeResult:
        with Vertical(id="syntax-box", classes="modal-box -danger"):
            yield Static(self._intro(), markup=False)
            with VerticalScroll(id="syntax-rows"):
                for index, row in enumerate(self._rows):
                    yield from self._row(index, row)
            with Horizontal(classes="syntax-buttons"):
                yield from self._buttons()

    def _intro(self) -> str:
        if self._mode == LOAD:
            return "ster cannot open this project: a file does not read. Nothing is changed unless you choose it."
        count = len(self._rows)
        plural = "statement was" if count == 1 else "statements were"
        return (
            f"{count} {plural} left out so that the rest could be opened. "
            "A file ster opened this way is read-only until it is fixed."
        )

    def _row(self, index: int, row: ProblemRow) -> ComposeResult:
        kind = "editable" if row.editable else "read-only: ster never writes it"
        yield Static(
            f"{row.path.name}  ·  {kind}  ·  {self._where(row)}",
            classes="syntax-title",
            markup=False,
        )
        yield Static(row.message, classes="syntax-message", markup=False)
        if row.note:
            yield Static(row.note, classes="syntax-note", markup=False)
        yield Static(row.excerpt, classes="syntax-excerpt", markup=False)
        yield from self._repairs(row)
        yield from self._links(index, row)

    @staticmethod
    def _where(row: ProblemRow) -> str:
        lines = (
            f"line {row.place.first_line}"
            if row.place.last_line <= row.place.first_line
            else f"lines {row.place.first_line}-{row.place.last_line}"
        )
        return f"{lines}, column {row.place.column}"

    @staticmethod
    def _repairs(row: ProblemRow) -> ComposeResult:
        if not row.editable:
            return
        if not row.repairs:
            yield Static(
                "No repair ster is sure of: edit it by hand, or open anyway.",
                classes="syntax-note",
                markup=False,
            )
        for label in row.repairs:
            yield Static(f"✓ {label}", classes="syntax-repair", markup=False)

    def _links(self, index: int, row: ProblemRow) -> ComposeResult:
        place = f"{row.path}:{row.place.first_line}:{row.place.column}"
        if not self._editors:
            yield Static(f"To edit it by hand: {place}", markup=False)
            return
        with Horizontal(classes="syntax-buttons"):
            for position, editor in enumerate(self._editors):
                yield Button(
                    f"Open in {editor.label} at line {row.place.first_line}",
                    id=f"edit-{index}-{position}",
                )

    def _buttons(self) -> ComposeResult:
        if self.repair_count:
            plural = "repair" if self.repair_count == 1 else "repairs"
            yield Button(
                f"Fix and reload ({self.repair_count} {plural})", id=FIX, variant="primary"
            )
        if self._mode == LOAD:
            yield Button("Open anyway: leave out what does not read", id=OPEN)
            yield Button("Quit", id=QUIT)
        else:
            if self._lint_problems:
                yield Button("Other problems", id=LINT)
            yield Button("Close", id=CLOSE)

    def footer_hints(self) -> list[Hint]:
        return [
            Hint("⏎", "choose"),
            Hint("esc", "quit" if self._mode == LOAD else "close", _CANCEL),
        ]

    def on_mount(self) -> None:  # noqa: V105  # Textual calls it when the screen mounts
        title = "ster cannot read a file" if self._mode == LOAD else "Syntax problems"
        self.query_one("#syntax-box").border_title = title
        buttons = self.query(Button)
        if buttons:
            buttons.first().focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:  # noqa: V105  # Textual calls it
        identifier = event.button.id or ""
        if identifier.startswith("edit-"):
            _kind, row, editor = identifier.split("-")
            self.dismiss(("edit", int(row), int(editor)))
        else:
            self.dismiss((identifier,))

    def action_cancel(self) -> None:
        self.dismiss(None)
