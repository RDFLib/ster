"""scripts/check_sonar_parity.py: each trap SonarQube caught on a real PR is caught here first.

The bad samples are assembled from pieces (HASH, RUN): written out whole they would be the very findings
the check looks for in this file.
"""

from __future__ import annotations

import ast

import pytest

from scripts.check_sonar_parity import (
    comment_findings,
    dataclass_replace,
    findings_for,
    listed_iteration,
    nested_conditionals,
    overlapping_classes,
    pattern_findings,
    redundant_exceptions,
    repeated_literals,
    repeated_ranges,
    unused_parameters,
)

HASH = "#"
DASH = "—"
RUN = "\\s*"
_SOURCE, _LINES = "source", "lines"
_SOURCE_LINES = (_SOURCE, _LINES)
PLUS_RUN = "\\s+"
NOQA = f"{HASH} noqa:"
INLINE_FLAG = "(?" + "i)"
REASON_SYNTAX = "the reason of a noqa goes after a second '#', not after a dash (S7632)"


@pytest.mark.parametrize(
    "comment",
    [
        f"{NOQA} BLE001 - a missing server must not fail",
        f"{NOQA} F401 {DASH} availability probe",
        f"{NOQA} PLR0913, ARG001 - reason",
        f"{NOQA} S105: a test double",
    ],
)
def test_a_reason_after_a_dash_is_found(comment):
    assert comment_findings(comment) == [REASON_SYNTAX]


@pytest.mark.parametrize(
    "comment",
    [
        f"{NOQA} BLE001  {HASH} a missing server must not fail",
        f"{NOQA} F401",
        f"{HASH} NOSONAR - an RDF namespace IRI",
        f"{HASH} noqa",
    ],
)
def test_a_well_formed_suppression_is_left_alone(comment):
    assert not comment_findings(comment)


@pytest.mark.parametrize(
    "pattern",
    [
        f"src{RUN}=?{RUN}x",
        f"a{RUN}[\"']?{RUN}b",
        f"{PLUS_RUN}:?{PLUS_RUN}x",
    ],
)
def test_adjacent_whitespace_runs_are_found(pattern):
    assert any("S5852" in m for m in pattern_findings(pattern))


def test_possessive_runs_are_not_flagged():
    assert not pattern_findings(f"src{RUN}+=?+{RUN}+x")


def test_a_repeated_range_under_the_inline_flag_is_found():
    assert any("S5869" in m for m in pattern_findings(INLINE_FLAG + "[A-Za-z]+"))


def _ranges(source):
    return [message for _, _, message in repeated_ranges(ast.parse(source))]


def test_a_repeated_range_under_the_ignorecase_flag_is_found():
    assert _ranges('re.compile("[A-Za-z]+", re.I)') == ["a repeated range under IGNORECASE (S5869)"]
    assert _ranges('re.compile("[A-Za-z]+", flags=re.IGNORECASE)')


def test_a_range_without_the_flag_is_left_alone():
    assert not _ranges('re.compile("[A-Za-z]+")')
    assert not _ranges('re.compile("[a-z]+", re.I)')


@pytest.mark.parametrize(
    "handler, redundant, base",
    [
        ("(OSError, URLError)", "URLError", "OSError"),
        ("(HTTPError, OSError)", "HTTPError", "OSError"),
        ("(FileNotFoundError, OSError)", "FileNotFoundError", "OSError"),
        ("(urllib.error.URLError, OSError)", "URLError", "OSError"),
        ("(ValueError, json.JSONDecodeError)", "JSONDecodeError", "ValueError"),
    ],
)
def test_an_exception_beside_its_base_is_found(handler, redundant, base):
    tree = ast.parse(f"try:\n    pass\nexcept {handler}:\n    pass\n")
    assert [m for _, m in redundant_exceptions(tree)] == [
        f"{redundant} is already caught by {base} (S5713)"
    ]


def test_unrelated_exceptions_are_left_alone():
    tree = ast.parse("try:\n    pass\nexcept (OSError, ValueError):\n    pass\n")
    assert not list(redundant_exceptions(tree))


def test_only_touched_lines_are_judged():
    source = f"a = 1  {NOQA} F401 - old\nb = 2  {NOQA} F401 - new\n"
    assert findings_for("m.py", source, {2}) == [f"m.py:2: {REASON_SYNTAX}"]
    assert findings_for("m.py", source, set()) == []


def test_a_bad_comment_inside_a_string_is_not_a_bad_comment():
    source = f'SAMPLE = "x  {NOQA} F401 - not a comment"\n'
    assert findings_for("m.py", source, {1}) == []


def test_a_file_that_does_not_parse_is_not_a_crash():
    assert findings_for("m.py", "x = (\n", {1}) == []


# -- S3358: a conditional expression inside another ------------------------------


@pytest.mark.parametrize(
    "source",
    ["x = a if b else c if d else e", "x = (a if b else c) if d else e"],
)
def test_a_nested_conditional_expression_is_found(source):
    assert [m for _, m in nested_conditionals(ast.parse(source))] == [
        "a conditional expression inside another: make it an if statement (S3358)"
    ]


def test_a_plain_conditional_expression_and_a_conditional_in_a_comprehension_are_left_alone():
    assert not list(nested_conditionals(ast.parse("x = a if b else c")))
    assert not list(nested_conditionals(ast.parse("x = [a for a in b if a]")))


# -- S5869: the same character twice in a character class ------------------------


def _overlaps(source):
    return [line for line, _ in overlapping_classes(ast.parse(source))]


@pytest.mark.parametrize(
    "pattern",
    ["[\\s\\x00-\\x1f]", "[aa]", "[a-cb-d]", "[x-z\\x79]"],
)
def test_a_character_class_that_lists_a_character_twice_is_found(pattern):
    assert _overlaps(f're.compile(r"{pattern}")') == [1]


@pytest.mark.parametrize(
    "pattern",
    [
        "[<>\\x7f]|\\s|[\\x00-\\x1f]",
        "[-\\u2013\\u2014(]",
        "\\[a\\]",
        "[a-zA-Z0-9_.-]",
        "(?:[a-c]|[b-d])",
        "[abc]x[abc]",
        "(?:[^\\\\]|\\\\.)*[^\\\\]",  # a class of one escaped backslash closes at the ]
        "[]a]x[^]b]",  # a ] right after the [ is a member, not the end
    ],
)
def test_distinct_entries_and_separate_classes_are_left_alone(pattern):
    assert not _overlaps(f're.compile(r"{pattern}")')


def test_only_the_pattern_of_a_regex_call_is_read():
    assert not _overlaps('label = "[error]"')
    assert not _overlaps('print("[hello]")')
    assert _overlaps('re.sub(r"[aa]", "", text)') == [1]


# ── findings Sonar raised on this repo's own pull requests ───────────────────────────────────────────


def _lines(check, source):
    return [line for line, _message in check(ast.parse(source))]


def test_dataclasses_replace_is_found_by_either_spelling():
    named = "from dataclasses import replace\ndef f(x):\n    return replace(x, a=1)\n"
    dotted = "import dataclasses\ndef f(x):\n    return dataclasses.replace(x, a=1)\n"
    other = "def f(x):\n    return x.replace('a', 'b')\n"

    assert (_lines(dataclass_replace, named), _lines(dataclass_replace, dotted)) == ([3], [3])
    assert _lines(dataclass_replace, other) == []  # str.replace is not dataclasses.replace


@pytest.mark.parametrize(
    _SOURCE_LINES,
    [
        ("x = a if b else (c if d else e)\n", [1]),
        ("x = (a if b else c) if d else e\n", [1]),
        ("x = a if (b if c else d) else e\n", [1]),
        ("x = a if b else c\n", []),
        ("x = [a if b else c for d in e]\n", []),
    ],
)
def test_a_conditional_expression_inside_another_is_found(source, lines):
    assert _lines(nested_conditionals, source) == lines


@pytest.mark.parametrize(
    _SOURCE_LINES,
    [
        ("def f(a, b):\n    return a\n", [1]),
        ("def f(a, *, b):\n    return a\n", [1]),
        ("def f(a, b):\n    return a + b\n", []),
        ("def f(self, a):\n    return a\n", []),  # self is the instance, read or not
        ("def f(a, _b):\n    return a\n", []),  # an underscore says it is meant
        ("def f(a, b): ...\n", []),  # a stub names parameters for its implementers
        ("def f(a, b):\n    '''doc'''\n    raise NotImplementedError\n", []),
        (
            "def f(a, b):\n    return []\n",
            [1, 1],
        ),  # a body that returns something does read nothing
    ],
)
def test_a_parameter_the_function_never_reads_is_found(source, lines):
    assert _lines(unused_parameters, source) == lines


def test_a_literal_used_three_times_in_a_file_is_found_on_every_line():
    source = "def a():\n    return 'a-long-name'\ndef b():\n    return 'a-long-name'\nX = 'a-long-name'\n"

    assert _lines(repeated_literals, source) == [2, 4, 5]


@pytest.mark.parametrize(
    _SOURCE,
    [
        "a = 'long-name'\nb = 'long-name'\n",  # twice is allowed
        "a = 'abc'\nb = 'abc'\nc = 'abc'\n",  # under five characters is not counted
        "def f():\n    '''same doc'''\ndef g():\n    '''same doc'''\ndef h():\n    '''same doc'''\n",
    ],
)
def test_a_short_or_twice_used_literal_or_a_docstring_is_not_found(source):
    assert _lines(repeated_literals, source) == []


@pytest.mark.parametrize(
    _SOURCE_LINES,
    [
        ("for x in list(y):\n    pass\n", [1]),
        ("z = [x for x in list(y)]\n", [1]),
        ("for x in y:\n    pass\n", []),
        ("for x in list(y, z):\n    pass\n", []),
        ("for x in sorted(y):\n    pass\n", []),
    ],
)
def test_a_copy_made_only_to_be_iterated_is_found(source, lines):
    assert _lines(listed_iteration, source) == lines


def test_the_findings_above_are_judged_in_product_code_only():
    source = "def f(a, b):\n    return a\n"

    assert findings_for("tests/x.py", source, {1}) == []
    assert findings_for("ster/x.py", source, {1}) != []
    assert findings_for("ster/x.py", source, {5}) == []  # and only on lines the change touched


@pytest.mark.parametrize(
    ("source", "found"),
    [
        ("def f(a, b):\n    return a\n", 1),
        ("def f(a, b):  # NOSONAR - the port's signature\n    return a\n", 0),
        ("def f(a,\n      b):  # NOSONAR - the port's signature\n    return a\n", 0),
        ("def f(a,  # NOSONAR - a\n      b):\n    return a\n", 1),  # only the line it is on
    ],
)
def test_a_finding_on_a_line_marked_nosonar_is_not_reported(source, found):
    path = "ster/x.py"
    assert len(findings_for(path, source, touched={1, 2, 3})) == found
