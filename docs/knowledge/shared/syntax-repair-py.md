---
type: Tool
title: syntax_repair
description: Repairs a Turtle file that cannot be read with the changes ster is sure of, and reads what
  can be read of it by leaving out the statements that do not read.
code:
- ster/syntax_repair.py
---
# syntax_repair

What ster does with a Turtle file that does not read. It reads no file and imports no parser: it is given the text and a
`parse` function (`None` when a text reads, else the first `SyntaxIssue` with its line, column and the parser's words), so
it is tested on plain text and the Rust parser is reached only through `ster.store`.

`repair` applies, one after another, the changes ster is sure of: delete a stray `prefix:` (or IRI) alone on a line, replace
a `;` that ends a statement with a `.`, add the full stop missing before the next statement, escape a character a local name
cannot hold (`/`, `(`, …), and declare a prefix that is used and not declared (from the project's other files, else a list
of well-known vocabularies). A change is kept only when the text then reads or the parser stops further on, so a change that
moves nothing is never made. Nothing is written: the caller shows `diff` and writes only when it is confirmed.

`skip_broken` blanks the statements that do not read, in place (every line stays where it was), so the rest can be loaded.
A small scanner finds the statement around the error by its full stop, ignoring strings, IRIs and comments; when no full
stop follows, everything from the statement to the end is left out and the result says it is not complete. `excerpt` shows
the lines around an error with a caret, cutting a very long line around the column.

The store uses it to read a project leniently (`store.load(skip_broken=True)`) and to diagnose and repair a file
(`store.diagnose`, `store.write_repaired`); the terminal editor shows the result (see
[the terminal editor](../driving/tui.md)).
