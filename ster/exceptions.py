"""Domain exceptions for ster operations."""

from __future__ import annotations

from pathlib import Path


class SkostaxError(Exception):
    """Base class for all ster errors."""


class HandleNotFoundError(SkostaxError):
    def __init__(self, handle: str) -> None:
        super().__init__(f"Handle or URI not found: {handle!r}")
        self.handle = handle


class ConceptNotFoundError(SkostaxError):
    def __init__(self, uri: str) -> None:
        super().__init__(f"Concept not found: {uri!r}")
        self.uri = uri


class ConceptAlreadyExistsError(SkostaxError):
    def __init__(self, uri: str) -> None:
        super().__init__(f"Concept already exists: {uri!r}")
        self.uri = uri


class SchemeNotFoundError(SkostaxError):
    def __init__(self, uri: str) -> None:
        super().__init__(f"Concept scheme not found: {uri!r}")
        self.uri = uri


class HasChildrenError(SkostaxError):
    def __init__(self, uri: str, count: int) -> None:
        super().__init__(
            f"Concept {uri!r} has {count} child(ren). Use cascade=True to remove them."
        )
        self.uri = uri
        self.count = count


class CircularHierarchyError(SkostaxError):
    def __init__(self, uri: str, ancestor_uri: str) -> None:
        super().__init__(
            f"Moving {uri!r} under {ancestor_uri!r} would create a circular hierarchy."
        )


class RelatedHierarchyConflictError(SkostaxError):
    def __init__(self, uri_a: str, uri_b: str) -> None:
        super().__init__(
            f"Cannot add skos:related between {uri_a!r} and {uri_b!r}: "
            "they are already in a hierarchical relationship."
        )


class ClassNotFoundError(SkostaxError):
    def __init__(self, uri: str) -> None:
        super().__init__(f"OWL class not found: {uri!r}")
        self.uri = uri


class URIAlreadyExistsError(SkostaxError):
    def __init__(self, uri: str) -> None:
        super().__init__(f"URI already exists in taxonomy: {uri!r}")
        self.uri = uri


class FileParseError(SkostaxError, ValueError):
    """*path* cannot be read as RDF; *reason* is the parser's own words, with the line and the column.

    Raised for the file that is broken, whichever file the person opened: a file read together with the
    first one is named, not the first.
    """

    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path.name}: {reason}")
        self.path = path
        self.reason = reason

    def __reduce__(self) -> tuple[type, tuple[Path, str]]:
        return (
            type(self),
            (self.path, self.reason),
        )  # an exception with two arguments does not pickle without it


class UnreadStatementsError(SkostaxError):
    """*path* was read without *count* statements that did not read, so writing it would lose them."""

    def __init__(self, path: Path, count: int) -> None:
        plural = "statement" if count == 1 else "statements"
        super().__init__(
            f"{path.name} was opened without {count} {plural} ster could not read: "
            "saving would delete them. Fix the file, then open it again."
        )
        self.path = path
        self.count = count
