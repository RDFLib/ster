Feature: A file that cannot be read is declared, can be repaired, and can be opened anyway

  A syntax error in one file used to leave ster on a message and "Press q to quit". Now ster declares every file
  at fault with the line and the lines around it, offers the repairs it is sure of (each shown as a diff and
  confirmed, with a backup beside the file), links to the line in the person's editor, and can open the project
  anyway: the statements that do not read are left out and stay in the Problems list. A file ster only reads is
  never repaired: it can be opened at its line, or left out of the project's statements.

  Background:
    Given a project folder with the ontology file "main.ttl"

  Scenario: The broken file is declared with its line, its column and the lines around it
    Given "main.ttl" has a stray "ex:" alone on a line
    When ster is opened on "main.ttl"
    Then ster declares "main.ttl" as an editable file at line 8 column 6
    And the lines around the error are shown with line 8 marked

  Scenario Outline: A repair ster is sure of is shown as a diff and made when confirmed
    Given "main.ttl" has <mistake>
    When ster is opened on "main.ttl"
    Then ster offers the repair "<repair>"
    When I choose "Fix and reload"
    Then the diff shows the change to "main.ttl"
    When I confirm the change
    Then "main.ttl" was repaired and its old text kept in "main.ttl.bak"
    And ster opens "main.ttl" with its entities

    Examples:
      | mistake                                   | repair                          |
      | a stray "ex:" alone on a line             | Delete the stray ex: on line 6  |
      | a full stop missing before the next class | Add the missing . at the end of line 4 |
      | the name "ex:a/b" where a name is expected | Escape the / in ex:a/b          |
      | the prefix "dc:" used and not declared    | Declare the prefix dc:          |

  Scenario: A prefix is declared as another file of the project declares it
    Given "main.ttl" has the prefix "dc:" used and not declared
    And the file "other.ttl" declares "dc:" as "https://e.org/dc#"
    When ster is opened on "main.ttl" with "other.ttl" read with it
    And I choose "Fix and reload"
    And I confirm the change
    Then "main.ttl" declares "dc:" as "https://e.org/dc#"

  Scenario: A mistake with no sure repair is declared without one
    Given "main.ttl" has a literal that is never closed
    When ster is opened on "main.ttl"
    Then ster declares "main.ttl" as an editable file at line 4 column 11
    And ster offers no repair for "main.ttl"
    But ster offers to open the line in an editor and to open anyway

  Scenario: Declining the change leaves the file as it was
    Given "main.ttl" has a stray "ex:" alone on a line
    When ster is opened on "main.ttl"
    And I choose "Fix and reload"
    And I decline the change
    Then "main.ttl" is unchanged
    And no backup of "main.ttl" was written
    And ster still declares "main.ttl"

  Scenario Outline: A link opens the file at the line in the editor
    Given "main.ttl" has a stray "ex:" alone on a line
    And the "<program>" command is on PATH
    When ster is opened on "main.ttl"
    And I open the line in "<label>"
    Then "<program>" was started with the place "<where>"

    Examples:
      | program | label   | where                    |
      | code    | VS Code | --goto main.ttl:8:6      |
      | cursor  | Cursor  | --goto main.ttl:8:6      |
      | zed     | Zed     | main.ttl:8:6             |

  Scenario: Without an editor the place is given to copy
    Given "main.ttl" has a stray "ex:" alone on a line
    And no code editor command is on PATH
    When ster is opened on "main.ttl"
    Then ster shows the place "main.ttl:8:6" to open by hand

  Scenario: Every file at fault is declared, not only the first the parser met
    Given "main.ttl" has a stray "ex:" alone on a line
    And the file "other.ttl" has a stray "ex:" alone on a line
    When ster is opened on "main.ttl" with "other.ttl" read with it
    Then ster declares "main.ttl" as an editable file at line 8 column 6
    And ster declares "other.ttl" as a file it only reads at line 8 column 6

  Scenario: A file ster only reads is never repaired
    Given the file "other.ttl" has a stray "ex:" alone on a line
    When ster is opened on "main.ttl" with "other.ttl" read with it
    Then ster declares "other.ttl" as a file it only reads at line 8 column 6
    And ster offers no repair for "other.ttl"
    But ster offers to open the line in an editor and to open anyway

  Scenario: Opening anyway leaves out the broken statements of a file ster reads and lists them
    Given the file "other.ttl" holds a stray "ex:" alone on a line and then a good class "Kept"
    When ster is opened on "main.ttl" with "other.ttl" read with it
    And I choose "Open anyway"
    Then ster opens "main.ttl" with its entities
    And the class "Kept" of "other.ttl" is in the tree
    And ster says statements were left out
    And the Problems list shows the statement of "other.ttl" at lines 6 to 8

  Scenario: Opening anyway on an editable file that does not read opens it read-only
    Given "main.ttl" holds a stray "ex:" alone on a line and then a good class "Kept"
    When ster is opened on "main.ttl"
    And I choose "Open anyway"
    Then the class "Kept" of "main.ttl" is in the tree
    And an edit is refused with the reason that statements were left out
    And the Problems list shows the statement of "main.ttl" at lines 6 to 8

  Scenario: The Problems list offers the repair, and the file is editable again once it is made
    Given "main.ttl" holds a stray "ex:" alone on a line and then a good class "Kept"
    When ster is opened on "main.ttl"
    And I choose "Open anyway"
    And the Problems list is opened
    And I choose "Fix and reload"
    And I confirm the change
    Then the Problems list has no statement left out
    And ster says the file reads now
    And an edit is accepted
