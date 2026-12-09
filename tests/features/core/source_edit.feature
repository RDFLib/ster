Feature: Checking Turtle an entity's pane was edited into

  Before an edit touches the model, the text is checked: it must parse, say something different from before
  to be worth applying, and be about the entity whose pane it is. Blank nodes are compared up to renaming.

  Background:
    Given the pane of "ex:Wheel" in the namespace "https://example.org/gear#", saying:
      """
      @prefix ex: <https://example.org/gear#> .
      @prefix owl: <http://www.w3.org/2002/07/owl#> .
      @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
      ex:Wheel a owl:Class ;
          rdfs:label "Wheel"@en .
      """

  Scenario: Text that parses has no diagnostics
    When the text is read
    Then it parses with no diagnostics

  Scenario: A syntax error says on which line
    Given the text is changed to:
      """
      @prefix ex: <https://example.org/gear#> .
      ex:Wheel a ex:Thing ;
          ex:p "x"
      ex:Axle ex:q "y" .
      """
    When the text is read
    Then it does not parse
    And there is a diagnostic on line 4

  Scenario: An unbound prefix is a diagnostic too
    Given the text is changed to:
      """
      ex:Wheel a owl:Class .
      """
    When the text is read
    Then it does not parse
    And there is a diagnostic on line 1

  Scenario: The same statements laid out differently are not a change
    Given the text is changed to:
      """
      @prefix ex: <https://example.org/gear#> .
      @prefix owl: <http://www.w3.org/2002/07/owl#> .
      @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
      ex:Wheel rdfs:label "Wheel"@en .
      ex:Wheel a owl:Class .
      """
    When the text is read
    Then it says the same as the original

  Scenario: A new statement is counted as added
    Given the text is changed to:
      """
      @prefix ex: <https://example.org/gear#> .
      @prefix owl: <http://www.w3.org/2002/07/owl#> .
      @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
      ex:Wheel a owl:Class ;
          rdfs:label "Wheel"@en ;
          rdfs:comment "Turns."@en .
      """
    When the text is read
    Then 1 statement is added and 0 removed

  Scenario: A changed statement is one added and one removed
    Given the text is changed to:
      """
      @prefix ex: <https://example.org/gear#> .
      @prefix owl: <http://www.w3.org/2002/07/owl#> .
      @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
      ex:Wheel a owl:Class ;
          rdfs:label "Big wheel"@en .
      """
    When the text is read
    Then 1 statement is added and 1 removed

  Scenario: A statement about another entity is refused, on its line
    Given the text is changed to:
      """
      @prefix ex: <https://example.org/gear#> .
      @prefix owl: <http://www.w3.org/2002/07/owl#> .
      ex:Wheel a owl:Class .
      ex:Axle a owl:Class .
      """
    When the text is read
    Then the other subject "Axle" is flagged on line 4

  Scenario: Blank nodes renamed or re-laid-out are not a change
    Given the pane saying:
      """
      @prefix ex: <https://example.org/gear#> .
      ex:Wheel ex:part [ ex:name "rim" ] .
      """
    And the text is changed to:
      """
      @prefix ex: <https://example.org/gear#> .
      ex:Wheel ex:part _:b1 .
      _:b1 ex:name "rim" .
      """
    When the text is read
    Then it says the same as the original
