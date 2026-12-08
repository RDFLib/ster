Feature: Undo and redo in the editor

  A change can be taken back with u or Ctrl+Z, and done again with U or Ctrl+Y, whichever file it was written
  in. A new class that was put in another file goes back with its creation.

  Background:
    Given "gear.ttl" with the class "Wheel", and "parts.ttl" read beside it and editable with the class "Bolt"

  Scenario: u takes the last change back
    When the label of "Wheel" is set to "Big wheel"
    And the person presses "u"
    Then the label of "Wheel" is "Wheel" in the editor and in "gear.ttl"

  Scenario: Ctrl+Z takes the last change back too
    When the label of "Wheel" is set to "Big wheel"
    And the person presses "ctrl+z"
    Then the label of "Wheel" is "Wheel" in the editor and in "gear.ttl"

  Scenario: U does it again
    When the label of "Wheel" is set to "Big wheel"
    And the person presses "u"
    And the person presses "U"
    Then the label of "Wheel" is "Big wheel" in the editor and in "gear.ttl"

  Scenario: Ctrl+Y does it again too
    When the label of "Wheel" is set to "Big wheel"
    And the person presses "ctrl+z"
    And the person presses "ctrl+y"
    Then the label of "Wheel" is "Big wheel" in the editor and in "gear.ttl"

  Scenario: A change in the other file is taken back in that file
    When the label of "Bolt" is set to "Big bolt"
    And the person presses "u"
    Then the label of "Bolt" is "Bolt" in the editor and in "parts.ttl"

  Scenario: A new class put in the other file goes back with its creation
    When a class "Nut" is created in the namespace of "parts.ttl"
    And the person presses "u"
    Then "Nut" is in neither file nor in the editor

  Scenario: A change in a file that was locked since is not taken back
    When the label of "Bolt" is set to "Big bolt"
    And "parts.ttl" is locked in the Files menu
    And the person presses "u"
    Then the label of "Bolt" is "Big bolt" in the editor and in "parts.ttl"

  Scenario: Nothing is offered to undo or redo before any change
    Then undo and redo are not offered

  Scenario: After a change, undo is offered and redo is not
    When the label of "Wheel" is set to "Big wheel"
    Then undo is offered and redo is not

  Scenario: After an undo, redo is offered and undo is not
    When the label of "Wheel" is set to "Big wheel"
    And the person presses "u"
    Then redo is offered and undo is not

  Scenario: Undo is in the File menu, after Files
    Then the File menu lists "Undo" and "Redo" with their keys
