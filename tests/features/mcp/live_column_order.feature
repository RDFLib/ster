Feature: A live endpoint's columns come back in the order the query asked for
  Some stores (Fluree, for one) name the variables of a result alphabetically instead of in the order of the SELECT.
  Whatever reads a row by position would then take a label for an address. ster gives the columns back in the order
  the query lists them, so an agent reading "?s ?l" gets the subject first.

  Scenario: An endpoint that answers alphabetically does not swap the columns of a query
    Given a live SPARQL endpoint that names its variables alphabetically
    When an agent asks for the subject and its label
    Then the columns are the subject then the label
    And each row has the address first and the label second

  Scenario: SELECT * keeps the order the endpoint gave
    Given a live SPARQL endpoint that names its variables alphabetically
    When an agent asks for everything with SELECT *
    Then the columns are the ones the endpoint named, in its order
