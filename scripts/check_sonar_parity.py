"""Catch before the push what SonarQube rejects and ruff cannot see (diff-aware, like the ratchets).

Only lines this change added or modified are judged, as Sonar judges new code. Each check is a trap that
a real pull request fell into; see craft-gate's CRAFTSMANSHIP.md, "SonarQube - what it rejects that the
other gates do not". When Sonar raises a new kind of finding and it is fixed, add its check here (or a
ruff rule in pyproject.toml when ruff has one) so it never comes back.

    uv run python scripts/check_sonar_parity.py --base origin/main
"""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from collections.abc import Iterator
from pathlib import Path

from gitdiff import base_ref_parser, changed_lines, git

ROOTS = ("ster", "scripts", "tests", "agent-app")
PRODUCT = "ster/"  # the code Sonar judges for the findings below

# S7632: the reason after a code is part of the syntax Sonar parses; it belongs after a second '#'.
_SUPPRESSION_REASON = re.compile(
    r"#\s*noqa:\s*[A-Z]+\d+(?:\s*,\s*[A-Z]+\d+)*(?:\s+[-\u2013\u2014(]|\s*:)\s*\S"
)
# S5852: adjacent whitespace runs split only by one optional token backtrack polynomially (a possessive
# quantifier, \s*+, is the fix and is not matched here).
_ADJACENT_RUNS = re.compile(r"\\s[*+](?![+])(?:[=:/-]\?|[A-Za-z]\?|\[[^\]]+\]\?)\\s[*+]")
# S5869: a repeated range under IGNORECASE.
_INLINE_IGNORECASE = re.compile(r"\(\?i\)")
_FLAG_NAMES = {"I", "IGNORECASE"}
_CASE_RANGE = re.compile(r"\[A-Za-z")

# S5713: an exception listed beside its base is redundant. Builtins are resolved; the rest is named here.
_BASE_OF = {"URLError": "OSError", "HTTPError": "URLError", "JSONDecodeError": "ValueError"}


def comment_findings(comment: str) -> list[str]:
    """What is wrong with one source *comment*."""
    if _SUPPRESSION_REASON.search(comment):
        return ["the reason of a noqa goes after a second '#', not after a dash (S7632)"]
    return []


def pattern_findings(text: str) -> list[str]:
    """What is wrong with the text of one string literal that is, or builds, a regular expression."""
    found = []
    if _ADJACENT_RUNS.search(text):
        found.append(
            "adjacent whitespace runs can backtrack; make the quantifiers possessive (S5852)"
        )
    if _INLINE_IGNORECASE.search(text) and _CASE_RANGE.search(text):
        found.append("a repeated upper/lower-case range under the inline ignore-case flag (S5869)")
    return found


def token_findings(source: str, touched: set[int]) -> list[tuple[int, str]]:
    """``(line, message)`` for the comments and string literals that overlap a *touched* line.

    Tokens, not raw lines: a sample of a bad comment inside a test's string is not a bad comment.
    """
    found: list[tuple[int, str]] = []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        return found
    for token in tokens:
        if token.type not in (tokenize.COMMENT, tokenize.STRING):
            continue
        if not touched & set(range(token.start[0], token.end[0] + 1)):
            continue
        check = comment_findings if token.type == tokenize.COMMENT else pattern_findings
        found.extend((token.start[0], m) for m in check(token.string))
    return found


def _name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return node.attr if isinstance(node, ast.Attribute) else None


def _bases(name: str) -> set[str]:
    """Every base *name* is known to derive from, builtins resolved and the table above followed."""
    found: set[str] = set()
    while name in _BASE_OF:
        name = _BASE_OF[name]
        found.add(name)
    builtin = getattr(__builtins__, name, None) if isinstance(__builtins__, type(sys)) else None
    builtin = builtin or (__builtins__.get(name) if isinstance(__builtins__, dict) else None)
    if isinstance(builtin, type):
        found.update(b.__name__ for b in builtin.__mro__[1:] if b is not object)
    return found


def redundant_exceptions(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for each ``except (A, B)`` where B already derives from A."""
    for node in ast.walk(tree):
        if not (isinstance(node, ast.ExceptHandler) and isinstance(node.type, ast.Tuple)):
            continue
        names = [n for n in (_name(e) for e in node.type.elts) if n]
        for name in names:
            covering = _bases(name) & set(names)
            if covering:
                yield node.lineno, f"{name} is already caught by {sorted(covering)[0]} (S5713)"


def _ignores_case(call: ast.Call) -> bool:
    flags = [*call.args[1:], *(k.value for k in call.keywords if k.arg == "flags")]
    return any(
        _name(n) in _FLAG_NAMES
        for f in flags
        for n in ast.walk(f)
        if isinstance(n, ast.Name | ast.Attribute)
    )


def repeated_ranges(tree: ast.AST) -> Iterator[tuple[int, int, str]]:
    """``(first line, last line, message)`` for a regex call with [A-Za-z] and the IGNORECASE flag."""
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and node.args and _ignores_case(node)):
            continue
        pattern = node.args[0]
        if (
            isinstance(pattern, ast.Constant)
            and isinstance(pattern.value, str)
            and _CASE_RANGE.search(pattern.value)
        ):
            end = node.end_lineno or node.lineno
            yield node.lineno, end, "a repeated range under IGNORECASE (S5869)"


_REGEX_CALLS = {"compile", "match", "search", "fullmatch", "sub", "findall", "finditer", "split"}
_CLASS_ITEM = re.compile(r"\\x[0-9A-Fa-f]{2}|\\u[0-9A-Fa-f]{4}|\\[sSdDwW]|\\.|.", re.DOTALL)
_SPACE = {chr(c) for c in range(0x300) if chr(c).isspace()}


def _char(item: str) -> int | None:
    """The code of a single written character (``a``, ``\\x1f``, ``\\n``), or None for a ``\\s``-style escape."""
    if len(item) == 1:
        return ord(item)
    if item[:2] in ("\\x", "\\u"):
        return int(item[2:], 16)
    return (
        {"n": 10, "t": 9, "r": 13, "f": 12, "v": 11}.get(item[1:])
        if item[1:] in "ntrfv"
        else ord(item[1:])
    )


def _classes_of(pattern: str) -> Iterator[str]:
    """The text inside each character class of *pattern*; an escaped ``[`` or ``]`` opens or closes none."""
    i = 0
    while i < len(pattern):
        if pattern[i] == "\\":
            i += 2
        elif pattern[i] == "[":
            j = i + 2 if pattern[i + 1 : i + 2] == "^" else i + 1
            start = j
            if pattern[j : j + 1] == "]":
                j += 1  # a ] right after [ or [^ is a literal member
            while j < len(pattern) and pattern[j] != "]":
                j += 2 if pattern[j] == "\\" else 1
            yield pattern[start:j]
            i = j + 1
        else:
            i += 1


def _class_sets(body: str) -> list[set[str]]:
    """The characters each entry of a character class matches; ``\\s`` is the space characters."""
    items = _CLASS_ITEM.findall(body)
    sets: list[set[str]] = []
    i = 0
    while i < len(items):
        lo = (
            _char(items[i])
            if items[i][:2] not in ("\\s", "\\S", "\\d", "\\D", "\\w", "\\W")
            else None
        )
        if items[i] == "\\s":
            sets.append(_SPACE)
        elif lo is None:
            pass  # another category: not compared
        elif i + 2 < len(items) and items[i + 1] == "-" and _char(items[i + 2]) is not None:
            hi = _char(items[i + 2]) or lo
            sets.append({chr(c) for c in range(lo, min(hi, 0x2FF) + 1)})
            i += 2
        else:
            sets.append({chr(lo)})
        i += 1
    return sets


def overlapping_classes(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for a regex whose character class lists the same character twice (``[\\s\\x00-\\x1f]``)."""
    for call in ast.walk(tree):
        node = call.args[0] if isinstance(call, ast.Call) and call.args else None
        is_pattern = isinstance(call, ast.Call) and _name(call.func) in _REGEX_CALLS
        if not (is_pattern and isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        for body in _classes_of(node.value):
            sets = _class_sets(body)
            if any(a & b for i, a in enumerate(sets) for b in sets[i + 1 :]):
                yield node.lineno, "duplicates in this character class (S5869)"
                break


# ── what Sonar flagged in this repo's own pull requests, one check each ────────────────────────────────


def _is_dataclasses_replace(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Name):
        return func.id == "replace"
    return (
        isinstance(func, ast.Attribute)
        and func.attr == "replace"
        and _name(func.value) == "dataclasses"
    )


def dataclass_replace(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for each ``dataclasses.replace(...)``: Sonar types its result as DataclassInstance."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _is_dataclasses_replace(node):
            yield (
                node.lineno,
                (
                    "dataclasses.replace returns a DataclassInstance to Sonar; build the dataclass directly (S5886)"
                ),
            )


def nested_conditionals(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for a conditional expression inside another one."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.IfExp):
            continue
        inner = [n for part in (node.test, node.body, node.orelse) for n in ast.walk(part)]
        if any(isinstance(n, ast.IfExp) for n in inner):
            yield (
                node.lineno,
                "a conditional expression inside another: make it an if statement (S3358)",
            )


def _is_stub(body: list[ast.stmt]) -> bool:
    """A body Sonar does not read parameters from: nothing but ``...``, ``pass``, a docstring or a raise."""
    for stmt in body:
        if isinstance(stmt, ast.Pass | ast.Raise):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        return False
    return True


def unused_parameters(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for a named parameter its function never reads (``_name`` and ``self`` are exempt)."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) or _is_stub(node.body):
            continue
        read = {n.id for stmt in node.body for n in ast.walk(stmt) if isinstance(n, ast.Name)}
        params = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        for param in params:
            if (
                param.arg not in read
                and param.arg not in ("self", "cls")
                and not param.arg.startswith("_")
            ):
                yield (
                    param.lineno,
                    f"parameter '{param.arg}' is never used: remove it, or name it _{param.arg} (S1172)",
                )


_LITERAL_MIN, _LITERAL_REPEATS = 5, 3


def _docstring_nodes(tree: ast.AST) -> set[int]:
    found: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                found.add(id(first.value))
    return found


def repeated_literals(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for each string used three or more times in the file, anywhere in it.

    Sonar counts across the whole file, not per function, so a literal spread over four methods is flagged
    although no function repeats it.
    """
    skip = _docstring_nodes(tree)
    where: dict[str, list[int]] = {}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in skip
            and len(node.value) >= _LITERAL_MIN
        ):
            where.setdefault(node.value, []).append(node.lineno)
    for value, lines in where.items():
        if len(lines) >= _LITERAL_REPEATS:
            for line in sorted(lines):
                yield (
                    line,
                    f"the string {value!r} appears {len(lines)} times in the file: use a constant (S1192)",
                )


def listed_iteration(tree: ast.AST) -> Iterator[tuple[int, str]]:
    """``(line, message)`` for ``for x in list(y)``: an unnecessary copy, unless the loop changes *y*."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.For | ast.comprehension):
            continue
        it = node.iter
        if (
            isinstance(it, ast.Call)
            and _name(it.func) == "list"
            and len(it.args) == 1
            and not it.keywords
        ):
            yield (
                it.lineno,
                (
                    "list() on something already iterable (S7504); if the loop changes it, collect what to change "
                    "first with a comprehension and loop over that"
                ),
            )


def findings_for(path: str, source: str, touched: set[int]) -> list[str]:
    """Every finding on the *touched* lines of one file, as ``path:line: message``."""
    out = [f"{path}:{n}: {m}" for n, m in token_findings(source, touched)]
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out
    out.extend(f"{path}:{n}: {m}" for n, m in redundant_exceptions(tree) if n in touched)
    out.extend(
        f"{path}:{a}: {m}" for a, b, m in repeated_ranges(tree) if touched & set(range(a, b + 1))
    )
    for check in (nested_conditionals, overlapping_classes):
        out.extend(f"{path}:{n}: {m}" for n, m in check(tree) if n in touched)

    if path.startswith(
        PRODUCT
    ):  # Sonar did not judge the tests: their fixtures and repeated names pass
        for check in (
            dataclass_replace,
            nested_conditionals,
            unused_parameters,
            repeated_literals,
            listed_iteration,
        ):
            out.extend(f"{path}:{n}: {m}" for n, m in check(tree) if n in touched)
    return [found for found in out if not _suppressed(found, source)]


def _suppressed(finding: str, source: str) -> bool:
    """True when the line a ``path:line: message`` finding names carries ``NOSONAR``, as Sonar reads it."""
    lines = source.splitlines()
    number = int(finding.split(":", 2)[1])
    return 0 < number <= len(lines) and "NOSONAR" in lines[number - 1]


def main(argv: list[str] | None = None) -> int:
    args = base_ref_parser(__doc__).parse_args(argv)
    root = Path.cwd()
    names = git(["diff", "--name-only", "--diff-filter=AM", args.base, "--", *ROOTS], cwd=root)
    problems = []
    for rel in (n for n in names.splitlines() if n.endswith(".py")):
        touched = changed_lines(args.base, root, rel)
        problems += findings_for(rel, (root / rel).read_text(encoding="utf-8"), touched)
    for problem in problems:
        print(f"✗ {problem}")
    if problems:
        print("\nSonarQube would reject these on the PR. See CRAFTSMANSHIP.md, 'SonarQube'.")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
