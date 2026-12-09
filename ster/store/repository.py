"""The taxonomy repositories: the file adapter of :class:`~ster.core.ports.TaxonomyRepository`, and a fake in memory.

The core owns the port and imports neither; the composition root picks the repository a front-end gets.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from pathlib import Path

from ..core.ports import FileDiagnosis
from ..model import Taxonomy


class FileRepository:
    """Taxonomies in RDF files, read and written by :mod:`ster.store` (the write is atomic)."""

    def load(
        self,
        path: Path,
        progress: Callable[[int, str], None] | None = None,
        context: list[Path] | None = None,
        unlock: Sequence[Path] = (),
        skip_broken: bool = False,
    ) -> Taxonomy:
        from .. import (
            store,  # noqa: PLC0415  # looked up per call, so a patched store.load is the one used
        )

        return store.load(
            path,
            progress_callback=progress,
            context=context,
            unlock=unlock,
            skip_broken=skip_broken,
        )

    def diagnose(self, path: Path, context: list[Path] | None = None) -> list[FileDiagnosis]:
        from . import _diagnose  # noqa: PLC0415

        return _diagnose.diagnose(path, context)

    def write_repaired(self, path: Path, text: str) -> Path:
        from . import _diagnose  # noqa: PLC0415

        return _diagnose.write_repaired(path, text)

    def save(self, taxonomy: Taxonomy, path: Path) -> None:
        from .. import (
            store,  # noqa: PLC0415  # looked up per call, so a patched store.save is the one used
        )

        store.save(taxonomy, path)


class InMemoryRepository:
    """Taxonomies kept by path in memory, for tests: no file, no format, no cache.

    Like a file, it hands out a fresh copy on every load and keeps a snapshot on every save, so a taxonomy edited
    after a save is not what the next load returns.
    """

    def __init__(self, taxonomies: dict[Path, Taxonomy] | None = None) -> None:
        self._taxonomies = {Path(path): copy.deepcopy(t) for path, t in (taxonomies or {}).items()}

    def load(
        self,
        path: Path,
        progress: Callable[[int, str], None] | None = None,
        context: list[Path] | None = None,
        unlock: Sequence[Path] = (),
        skip_broken: bool = False,  # NOSONAR - the port's signature
    ) -> Taxonomy:
        if progress is not None:
            progress(100, "Done")
        try:
            taxonomy = copy.deepcopy(self._taxonomies[Path(path)])
        except KeyError:
            raise FileNotFoundError(path) from None
        taxonomy.set_unlocked(
            set(map(Path, unlock)) & set(map(Path, context or ()))
        )  # as store.load
        return taxonomy

    def save(self, taxonomy: Taxonomy, path: Path) -> None:
        self._taxonomies[Path(path)] = copy.deepcopy(taxonomy)

    def diagnose(
        self,
        path: Path,  # NOSONAR - the port's signature
        context: list[Path] | None = None,  # NOSONAR - the port's signature
    ) -> list[FileDiagnosis]:
        return []  # nothing here is a file that could fail to read

    def write_repaired(self, path: Path, text: str) -> Path:
        raise NotImplementedError("an in-memory repository has no file to repair")
