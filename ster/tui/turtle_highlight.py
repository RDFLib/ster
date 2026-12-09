"""Pure regex-based Turtle syntax highlighter for the source editor.

Textual's ``TextArea`` ships tree-sitter grammars for a fixed list of languages and Turtle is not one of them,
so, like :mod:`ster.tui.sparql_highlight`, each line is tokenised with one regex and every token mapped to a
``TextArea`` highlight name (``keyword``, ``string``, ``comment``, ``number``, ``link.uri``, ``type``,
``operator``, ``punctuation.*``). Kept Textual-free so it is fully unit-testable.

One line at a time, so a ``\"\"\"`` string that runs over several lines is coloured only where it starts and
ends on the same line. The syntax *check* (:mod:`ster.source_edit`) does not share that limit: it parses the
whole text.
"""

from __future__ import annotations

import re

_TOKEN_RE = re.compile(
    r"(?P<comment>#[^\n]*)"
    r"|(?P<string>\"\"\"(?:[^\\]|\\.)*?\"\"\"|'''(?:[^\\]|\\.)*?'''"
    r"|\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')"
    r"|(?P<iri><[^>\s]*>)"
    r"|(?P<directive>@(?:prefix|base)\b|(?i:PREFIX|BASE)\b(?=\s))"
    r"|(?P<lang>@[A-Za-z]+(?:-[A-Za-z0-9]+)*)"
    r"|(?P<datatype>\^\^)"
    r"|(?P<bnode>_:[A-Za-z0-9_.\-]+)"
    r"|(?P<number>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)"
    r"|(?P<qname>[A-Za-z_][\w.\-]*:[A-Za-z0-9_.\-]*|:[A-Za-z0-9_.\-]*)"
    r"|(?P<word>[A-Za-z_]\w*)"
    r"|(?P<bracket>[\[\]()])"
    r"|(?P<delim>[.;,])"
)
_KEYWORDS = frozenset({"a", "true", "false"})

# Token group → Textual TextArea highlight name (styled by the editor's theme).
_NAME: dict[str, str] = {
    "comment": "comment",
    "string": "string",
    "iri": "link.uri",
    "directive": "keyword",
    "lang": "constant",
    "datatype": "operator",
    "bnode": "variable.builtin",
    "number": "number",
    "qname": "type",
    "bracket": "punctuation.bracket",
    "delim": "punctuation.delimiter",
}


def spans(line: str) -> list[tuple[int, int, str]]:
    """``(start_col, end_col, highlight_name)`` for every Turtle token in *line*."""
    out: list[tuple[int, int, str]] = []
    for match in _TOKEN_RE.finditer(line):
        kind = match.lastgroup
        if kind == "word":
            name = "keyword" if match.group() in _KEYWORDS else None
        else:
            name = _NAME.get(kind or "")
        if name is not None:
            out.append((match.start(), match.end(), name))
    return out
