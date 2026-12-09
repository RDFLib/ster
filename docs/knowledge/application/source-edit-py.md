---
type: Tool
title: source_edit
description: 'Checking Turtle an entity''s source pane was edited into: it must parse (with the line of
  an error), say something different, and be about that entity only.'
code:
- ster/source_edit.py
---
# source_edit

The checks made on Turtle before an edit of an entity's source pane touches the model. `parse_turtle` reads the text and returns the graph or a `Diagnostic` with the line (an unclosed statement is reported on the last line); `same_statements` and `count_changes` compare it with the original up to blank-node renaming, so re-laying-out `[ ... ]` is no change; `foreign_diagnostics` flags a statement about any other entity on its line, since a pane replaces this entity's statements and nothing else.

Only statements are kept. Comments, ordering and spacing in the edited text are not written anywhere: ster saves a file by serialising its graph, as after every other edit, so a file is reformatted on its first save. A text-preserving writer is a separate piece of work. Pure functions over rdflib graphs; no widget, file or model.
