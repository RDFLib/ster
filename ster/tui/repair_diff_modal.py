"""The change a repair would make to a file, shown as a diff, to confirm or cancel before anything is written."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Button, Static

from .hint_bar import Hint
from .modal import ModalBase

_CANCEL = "cancel"
APPLY = "apply"
KEEP = "keep"  # the Cancel button: not "cancel", which the footer hint already is


_CSS = """
    #repair-box { width: 90%; max-width: 110; max-height: 92%; }
    #repair-diff { height: auto; max-height: 22; margin: 1 0; }
    #repair-box .added { color: $success; }
    #repair-box .removed { color: $error; }
    #repair-box .hunk { color: $accent; }
    #repair-box .repair-buttons { height: auto; }
    #repair-box Button { width: auto; margin-right: 1; }
    """


class RepairDiffModal(ModalBase[bool]):
    """Dismisses with True to write the change, False (or escape) to leave the file as it is."""

    DEFAULT_CSS = _CSS  # noqa: V107  # Textual reads it

    BINDINGS = [Binding("escape", _CANCEL, "Cancel")]

    def __init__(self, name: str, repairs: list[str], diff_text: str) -> None:
        super().__init__()
        self._name = name
        self._repairs = repairs
        self._diff = diff_text

    def compose(self) -> ComposeResult:
        with Vertical(id="repair-box", classes="modal-box"):
            yield Static(
                f"These changes will be made to {self._name}. The file as it is now is kept beside it as a backup copy (.bak).",
                markup=False,
            )
            for label in self._repairs:
                yield Static(f"• {label}", markup=False)
            with VerticalScroll(id="repair-diff"):
                for line in self._diff.splitlines():
                    yield Static(line, classes=self._style(line), markup=False)
            with Horizontal(classes="repair-buttons"):
                yield Button("Apply and reload", id=APPLY, variant="primary")
                yield Button("Cancel", id=KEEP)

    @staticmethod
    def _style(line: str) -> str:
        if line.startswith(("+++", "---", "@@")):
            return "hunk"
        return {"+": "added", "-": "removed"}.get(line[:1], "")

    def footer_hints(self) -> list[Hint]:
        return [Hint("⏎", "choose"), Hint("esc", _CANCEL, _CANCEL)]

    def on_mount(self) -> None:  # noqa: V105  # Textual calls it when the screen mounts
        self.query_one("#repair-box").border_title = f"Repair {self._name}"
        buttons = self.query(Button)
        if buttons:
            buttons.first().focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:  # noqa: V105  # Textual calls it
        self.dismiss(event.button.id == APPLY)

    def action_cancel(self) -> None:
        self.dismiss(False)
