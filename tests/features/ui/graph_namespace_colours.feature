Feature: The graph view can colour nodes by namespace

  Nodes of one vocabulary share a colour, so which namespace a node comes from reads at a glance. The server
  says which namespace each entity node belongs to; the page colours by it when asked, and lists the
  namespaces with their colours.

  Background:
    Given an ontology with the class "Wheel" in "https://example.org/gear#" and the class "Bolt" in "https://example.org/parts/"

  Scenario: Each class node carries its namespace
    When the graph is built
    Then the node "Wheel" is in the namespace "https://example.org/gear#"
    And the node "Bolt" is in the namespace "https://example.org/parts/"

  Scenario: A datatype node belongs to no namespace
    Given "Wheel" has a datatype property "diameter" ranging over "xsd:integer"
    When the graph is built
    Then the datatype node carries no namespace

  Scenario: Nodes of an explored class carry their namespace too
    Given "Rex" is an individual of "Wheel" in "https://example.org/pets#"
    When the graph is built for a query result holding "Rex"
    Then the node "Rex" is in the namespace "https://example.org/pets#"

  Scenario: The page offers the switch and the namespace legend
    When the graph page is rendered
    Then the page can colour by namespace and lists the namespaces beside the legend
