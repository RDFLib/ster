"""A file ster cannot read: declare it, offer the repairs that are sure, open the project anyway, list what was left out.

Nothing here writes a file on its own: a repair is shown as a diff and written only when it is confirmed, with a
backup beside the file. A file ster only reads is never repaired, but it can be opened at its line in an editor and
the project can be opened without its broken statements.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Literal

from ster import editor_launch, syntax_repair
from ster.core.ports import FileDiagnosis
from ster.model import LoadProblem

from ..repair_diff_modal import RepairDiffModal
from ..syntax_problems_modal import (
    FIX,
    LINT,
    LIST,
    LOAD,
    OPEN,
    Place,
    ProblemRow,
    SyntaxProblemsModal,
)
from ._constants import _READ_ONLY_MESSAGE
from ._state import _AppState

_WARNING: Literal["warning"] = "warning"  # a literal, because Textual's notify() takes one


def row_of(diagnosis: FileDiagnosis) -> ProblemRow:
    """The row that declares *diagnosis*: its file, where the parser stopped and the repairs that are sure."""
    issue, repaired = diagnosis.issue, diagnosis.repaired
    note = ""
    if repaired.repairs and repaired.remaining is not None:
        left = repaired.remaining
        note = f"After these repairs the file still stops at line {left.line}, column {left.column}: {left.message}"
    return ProblemRow(
        path=diagnosis.path,
        editable=diagnosis.editable,
        place=Place(issue.line, issue.line, issue.column),
        message=issue.message,
        excerpt=syntax_repair.excerpt(diagnosis.original, issue.line, issue.column),
        note=note,
        repairs=tuple(change.label for change in repaired.repairs),
    )


def rows_of(problems: list[LoadProblem], diagnoses: list[FileDiagnosis]) -> list[ProblemRow]:
    """One row for each statement that was left out, with the repairs of its file on the file's first row."""
    by_path = {d.path: d for d in diagnoses}
    seen: set[Path] = set()
    rows = []
    for problem in problems:
        found = by_path.get(problem.path)
        first = problem.path not in seen
        seen.add(problem.path)
        rows.append(
            ProblemRow(
                path=problem.path,
                editable=found.editable if found else False,
                place=Place(problem.first_line, problem.last_line, problem.column),
                message=problem.message,
                excerpt=(
                    syntax_repair.excerpt(found.original, problem.first_line, problem.column)
                    if found
                    else ""
                ),
                note=_what_was_left_out(problem),
                repairs=tuple(c.label for c in found.repaired.repairs) if found and first else (),
            )
        )
    return rows


def _what_was_left_out(problem: LoadProblem) -> str:
    if problem.whole_file:
        return "The whole file is left out: its format cannot be read statement by statement."
    if problem.to_end:
        return (
            "No full stop follows it, so everything from here to the end of the file is left out."
        )
    return ""


class _SyntaxProblemsMixin(_AppState):
    """Mixin: the window for a file that does not read, the repair, "open anyway", and the list of what was left out."""

    # ── the project failed to open ───────────────────────────────────────────

    def _declare_load_failure(self) -> None:
        """Declare every file of the project that does not read, off the UI thread."""
        self.run_worker(
            partial(self._diagnose_worker, LOAD),
            thread=True,
            exclusive=True,
            group="syntax-diagnose",
            name="ster-syntax-diagnose",
        )

    def _diagnose_worker(self, mode: str) -> None:
        from ..repository import current

        try:
            diagnoses = current().diagnose(self._path, self._context_files) if self._path else []
        except Exception:  # noqa: BLE001  # a failure to look is not a reason to hide the load error
            diagnoses = []
        self.call_from_thread(self._show_declaration, diagnoses, mode)

    def _show_declaration(self, diagnoses: list[FileDiagnosis], mode: str) -> None:
        """Push the window; when no file is found at fault, the load error already on screen stays."""
        self._diagnoses = diagnoses
        if mode == LOAD:
            rows = [row_of(d) for d in diagnoses]
        else:
            rows = rows_of(self.tax.load_problems, diagnoses)
        if not rows:
            return
        lint_problems = mode == LIST and bool(self._blocking_errors())
        self.push_screen(
            SyntaxProblemsModal(rows, editor_launch.find_editors(), mode, lint_problems),
            partial(self._after_declaration, mode, rows),
        )

    def _after_declaration(self, mode: str, rows: list[ProblemRow], choice: tuple | None) -> None:
        if choice is None or choice[0] == "quit":
            if mode == LOAD:
                self.exit()
            return
        kind = choice[0]
        if kind == FIX:
            self._confirm_repair(mode)
        elif kind == OPEN:
            self._open_anyway()
        elif kind == LINT:
            self._open_lint_problems()
        elif kind == "edit":
            self._open_at_line(rows[choice[1]], choice[2])
            self._show_declaration(self._diagnoses, mode)

    def _open_at_line(self, row: ProblemRow, position: int) -> None:
        """Start the editor chosen at the line of *row*; the window is shown again when it has started."""
        editors = editor_launch.find_editors()
        if position >= len(editors):
            return
        editor = editors[position]
        try:
            editor_launch.open_at(editor, row.path, row.place.first_line, row.place.column)
        except OSError as error:
            self.notify(f"Couldn't start {editor.label}: {error}", severity="error")
            return
        self.notify(f"Opened {row.path.name} at line {row.place.first_line} in {editor.label}.")

    # ── the repair ───────────────────────────────────────────────────────────

    def _confirm_repair(self, mode: str) -> None:
        """Show the change the repairs make to the editable file as a diff; write it only when it is confirmed."""
        target = next((d for d in self._diagnoses if d.editable and d.repaired.repairs), None)
        if target is None:
            return
        diff = syntax_repair.diff(target.original, target.repaired.text, target.path.name)
        labels = [change.label for change in target.repaired.repairs]
        self.push_screen(
            RepairDiffModal(target.path.name, labels, diff),
            partial(self._after_diff, mode, target),
        )

    def _after_diff(self, mode: str, target: FileDiagnosis, confirmed: bool | None) -> None:
        if not confirmed:
            self._show_declaration(self._diagnoses, mode)
            return
        from ..repository import current

        try:
            backup = current().write_repaired(target.path, target.repaired.text)
        except OSError as error:
            self.notify(f"Could not write {target.path.name}: {error}", severity="error")
            self._show_declaration(self._diagnoses, mode)
            return
        count = len(target.repaired.repairs)
        plural = "change" if count == 1 else "changes"
        self.notify(
            f"Repaired {target.path.name} ({count} {plural}); the file as it was is kept as {backup.name}."
        )
        if mode == LOAD:
            self._restart_load()
            return
        self._reload_from_disk()
        if (
            self.tax.load_problems
        ):  # something is left out still: back to the list, so the person sees what remains
            self._show_declaration_for_the_list()
        else:
            self.notify("The file reads now: nothing is left out.")

    def _open_lint_problems(self) -> None:
        errors = self._blocking_errors()
        if errors:
            self._open_problems(errors)

    # ── opening anyway ───────────────────────────────────────────────────────

    def _restart_load(self) -> None:
        """Read the project again, as the first time, after a repair or the choice to open anyway."""
        self._loading = True
        self._set_loading_message(f"Loading {self.source}...")
        self._start_spinner()
        self._start_load_worker()

    def _open_anyway(self) -> None:
        """Read the project leaving out the statements that do not read; they are listed in the Problems list."""
        self._skip_broken = True
        self._restart_load()

    def _say_what_was_left_out(self) -> None:
        problems = self.tax.load_problems
        files = {problem.path for problem in problems}
        self.notify(
            f"Opened without {len(problems)} statement(s) of {len(files)} file(s) that do not read. "
            "Press ! to see them.",
            severity=_WARNING,
        )

    # ── the Problems list ────────────────────────────────────────────────────

    def _show_declaration_for_the_list(self) -> None:
        """Declare what was left out: the rows come from the load, the repairs from looking at the files now."""
        self.run_worker(
            partial(self._diagnose_worker, LIST),
            thread=True,
            exclusive=True,
            group="syntax-diagnose",
            name="ster-syntax-diagnose",
        )

    def _read_only_message(self) -> str:
        """Why an edit is refused: a file read without some of its statements cannot be written."""
        left_out = [p for p in self.tax.load_problems if p.path == self._path]
        if left_out:
            return (
                f"Read-only: {len(left_out)} statement(s) of {self._path.name if self._path else 'the file'} "
                "could not be read, and saving would delete them. Fix the file first (press !)."
            )
        return _READ_ONLY_MESSAGE
