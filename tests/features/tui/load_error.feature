Feature: A file that cannot be read is named, with the parser's own message

  A syntax error in one file of a project used to be shown as "Unable to load" the file that was opened, with a
  message from a second parser that quotes bytes and puts its caret in the wrong place. Now the screen names the
  file that is broken, says which file it is read together with, and gives the line and the column.

  Scenario: A broken file read with the one opened is named, with its line and column
    Given a project with the file "corpus.ttl"
    And the file "comparison.ttl" has a stray "ex:" alone on a line, after accented text
    When ster is opened on "corpus.ttl" with "comparison.ttl" read with it
    Then ster says it cannot load "comparison.ttl" at line 8 column 6
    And ster says "comparison.ttl" is read together with "corpus.ttl"
    And ster does not show a byte string

  Scenario: The file opened is the broken one
    Given a project with the file "corpus.ttl"
    And the file "comparison.ttl" has a stray "ex:" alone on a line, after accented text
    When ster is opened on "comparison.ttl"
    Then ster says it cannot load "comparison.ttl" at line 8 column 6
    And ster does not say a file is read together with another

  Scenario: A format the Rust parser does not read still gets a reason
    Given a project with the file "corpus.ttl"
    And the file "data.jsonld" is cut short
    When ster is opened on "corpus.ttl" with "data.jsonld" read with it
    Then ster says it cannot load "data.jsonld"
    And ster says "data.jsonld" is read together with "corpus.ttl"
