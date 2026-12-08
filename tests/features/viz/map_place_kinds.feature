Feature: The map tells the kinds of place apart by colour
  A map of zones (agricultural, natural, urban...) is unreadable when every
  shape has the same colour. A place's kind is its most specific class, so an
  ontology that gives each zone type its own subclass gets one colour per type,
  and a legend in the side panel says which colour is which. An optional
  sm:colour on the class overrides the automatic palette.

  Scenario: Each kind of place gets its own colour, the same every time
    Given a graph where zones are typed by subclasses of one zone class
    When the colours of the kinds are worked out
    Then two kinds carry different colours
    And the colours do not depend on the order of the places

  Scenario: A class can choose its own colour
    Given a graph where zones are typed by subclasses of one zone class
    And the urban class declares the colour "#c8a415"
    When the colours of the kinds are worked out
    Then the urban kind carries "#c8a415"

  Scenario: A colour that is not plain hex never reaches the page
    Given a graph where zones are typed by subclasses of one zone class
    And the urban class declares the colour "red; background:url(//evil)"
    When the colours of the kinds are worked out
    Then the urban kind carries a colour of the palette

  Scenario: A single kind has nothing to tell apart
    Given a graph where zones are typed by subclasses of one zone class
    When the colours of one kind alone are worked out
    Then no colour is given

  Scenario: The side panel lists the kinds on show
    When the map page is rendered
    Then the page draws a legend in the side panel with a swatch, a label and a count per kind
    And a shape is filled with the colour of its kind
