Feature: Turtle is coloured as it is typed

  The source editor colours each line of Turtle, so a statement reads at a glance and a mistake stands out.

  Scenario: A statement is coloured token by token
    When the line 'ex:Wheel a owl:Class ; rdfs:label "Wheel"@en .' is coloured
    Then "ex:Wheel" is coloured "type"
    And "a" is coloured "keyword"
    And "owl:Class" is coloured "type"
    And ";" is coloured "punctuation.delimiter"
    And '"Wheel"' is coloured "string"
    And "@en" is coloured "constant"

  Scenario: A directive and its address
    When the line '@prefix ex: <https://example.org/> .' is coloured
    Then "@prefix" is coloured "keyword"
    And "<https://example.org/>" is coloured "link.uri"

  Scenario: A comment hides what is inside it
    When the line 'ex:a ex:b "x" . # a "quoted" <thing>' is coloured
    Then the text from the hash on is coloured "comment"

  Scenario: Numbers, booleans, datatypes and blank nodes
    When the line 'ex:a ex:b -1.5e3, true, "1"^^xsd:integer, _:b1 .' is coloured
    Then "-1.5e3" is coloured "number"
    And "true" is coloured "keyword"
    And "^^" is coloured "operator"
    And "_:b1" is coloured "variable.builtin"

  Scenario: A line with nothing to colour
    When the line '   ' is coloured
    Then nothing is coloured
