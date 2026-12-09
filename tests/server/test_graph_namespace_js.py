"""The namespace colouring helpers of the graph page, run in node (the rest of the page needs a browser)."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from ster.viz_vowl import _app_js

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")  # noqa: V107  # pytest reads it

_START = "const NS_PALETTE="
_END = "const CY_STYLE="


def _run(expression: str) -> object:
    """Evaluate *expression* in node, with the colouring helpers cut out of the page's script."""
    js = _app_js()
    helpers = js[js.index(_START) : js.index(_END)]
    result = subprocess.run(
        ["node", "-e", f"{helpers}\nconsole.log(JSON.stringify({expression}))"],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    return json.loads(result.stdout)


@pytest.mark.parametrize(
    ("namespace", "short"),
    [
        ("https://example.org/onto#", "example.org/onto"),
        ("http://example.org/parts/", "example.org/parts"),
        (
            "http://example.org/a#/#/",
            "example.org/a",
        ),  # the closing run goes, whatever it is made of
        ("http://example.org/a/b", "example.org/a/b"),  # only the end is trimmed
        ("HTTP://Example.org/", "Example.org"),  # the scheme is read in any case
        (
            "1http://example.org/",
            "1http://example.org",
        ),  # a scheme starts with a letter: kept, only the end goes
        ("https://", "https://"),  # nothing is left once the scheme and the end go: kept whole
        ("///", "///"),
        (
            "urn:isbn:",
            "urn:isbn:",
        ),  # no scheme to strip, and nothing left once the colon goes: kept whole
    ],
)
def test_a_namespace_is_shortened_to_its_host_and_path(namespace: str, short: str) -> None:
    assert _run(f"nsShort({json.dumps(namespace)})") == short


def test_a_namespace_keeps_its_colour_and_two_namespaces_differ() -> None:
    colours = _run("[nsColour('a#'), nsColour('b#'), nsColour('a#')]")

    assert colours[0] == colours[2]
    assert colours[0] != colours[1]


def test_colours_are_handed_out_in_order_and_the_palette_wraps() -> None:
    result = _run(
        "(()=>{const first=[...Array(NS_PALETTE.length)].map((_, i)=>nsColour('n'+i));"
        "return [first.join()===NS_PALETTE.join(), nsColour('extra')===NS_PALETTE[0]];})()"
    )

    assert result == [True, True]


def test_a_namespace_of_a_hundred_thousand_slashes_is_shortened_at_once() -> None:
    # Regression: the trailing-run regex was quadratic here, which a file's namespace could use to stall the page.
    assert _run("nsShort('http://x' + '/'.repeat(100000) + 'y').length") == len(
        "x" + "/" * 100000 + "y"
    )
