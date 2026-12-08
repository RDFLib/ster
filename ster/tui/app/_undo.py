"""Undo and redo from the keyboard and the File menu.

The history lives in :class:`ster.core.service.TaxonomyService`, which the HTTP API uses too; this mixin
only asks it to go back or forward, then repaints as after any change.
"""

from __future__ import annotations

from typing import Final

from ._constants import _READ_ONLY_MESSAGE
from ._state import _AppState

_WARNING: Final = "warning"
_TITLE: Final = "Undo"


class _UndoMixin(_AppState):
    """Mixin: take a change back, or do it again."""

    def can_undo(self) -> bool:
        """Whether there is a change to take back."""
        return self._steps()[0] != []

    def can_redo(self) -> bool:
        """Whether there is a change to do again."""
        return self._steps()[1] != []

    def _steps(self) -> tuple[list[str], list[str]]:
        if self._service is None or self._path is None:
            return [], []
        return self._service.history(self._path)

    def action_undo(self) -> None:  # noqa: V105  # Textual calls it for the u key
        """Take the last change back, in whatever file it was written."""
        self._travel(forward=False)

    def action_redo(self) -> None:  # noqa: V105  # Textual calls it for the U key
        """Do again the change that was taken back."""
        self._travel(forward=True)

    def _travel(self, *, forward: bool) -> None:
        if self._service is None or self._path is None:
            self.notify(_READ_ONLY_MESSAGE, severity=_WARNING)
            return
        named = self._steps()[1 if forward else 0]
        if not named:
            self.notify(f"Nothing to {'redo' if forward else 'undo'}.", title=_TITLE)
            return
        self._flush_save()  # what is written is what the history is measured against
        move = self._service.redo if forward else self._service.undo
        result = move(self._path, persist=False)
        if not result.ok:
            self.notify(result.error or "Could not do that.", title=_TITLE, severity=_WARNING)
            return
        self.tax = self._workspace.taxonomies[self._path]
        self._show_change(result.affected_uris, None)
        self.notify(f"{'Redid' if forward else 'Undid'}: {named[0]}.", title=_TITLE)
