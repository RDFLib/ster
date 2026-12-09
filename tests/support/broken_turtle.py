"""Turtle text for the tests of a file that cannot be read: a good file and one with a stray prefix in it."""

from __future__ import annotations

PREFIXES = (
    "@prefix ex: <https://example.org/> .\n"
    "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
)
GOOD = PREFIXES + 'ex:A a owl:Class ; rdfs:label "Animal"@fr .\n'
# A prefix with nothing after it, alone on its line, between two statements: the next statement then has `a`
# where an object should be (line 8, column 6). Accented characters come before it, as in the file this was found
# in: they are what shifted the caret of the parser that was used before.
STRAY = (
    PREFIXES
    + 'ex:B a owl:Class ; rdfs:label "Café — 40 hab/km² et moins de 2 500 habitants"@fr .\n'
    + "\nex:\n\nex:C a owl:Class .\n"
)

# The mistakes a project folder can hold, by what the feature file calls them: the whole text of the file.
MISTAKES = {
    'a stray "ex:" alone on a line': STRAY,
    "a full stop missing before the next class": (
        PREFIXES + 'ex:A a owl:Class ; rdfs:label "A"@en\n\nex:B a owl:Class .\n'
    ),
    'the name "ex:a/b" where a name is expected': (
        PREFIXES + "ex:A a owl:Class .\nex:a/b a owl:Class .\n"
    ),
    'the prefix "dc:" used and not declared': (PREFIXES + 'ex:A a owl:Class ; dc:title "x" .\n'),
    "a literal that is never closed": PREFIXES + 'ex:A ex:p "abc .\nex:B a owl:Class .\n',
}
KEPT = 'ex:Kept a owl:Class ; rdfs:label "Kept"@en .\n'
