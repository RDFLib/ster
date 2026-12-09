---
type: Package
title: store
description: Public surface of ster.store, now split across submodules.
code:
- ster/store
relations:
  imports:
  - /application/core.md
  - /application/diagnosis-py.md
  - /application/provenance-py.md
  - /domain/domain.md
  - /domain/exceptions-py.md
  - /domain/handles-py.md
  - /domain/model-py.md
  - /domain/workspace-ops-py.md
  - /shared/init-py.md
  - /shared/paths-py.md
  - /shared/syntax-repair-py.md
  - /shared/version-py.md
---
# store

Public surface of ster.store, now split across submodules.

A file that cannot be read as RDF raises `FileParseError` (`ster.exceptions`), naming that file and giving the Rust parser's own message, with the line and the column: the file opened, or any file read with it. The editor shows it as "Unable to load <that file>" and says which file it was read together with.

`load(skip_broken=True)` reads a project whose files do not all read: a Turtle file is read without the statements that do not (`ster.syntax_repair.skip_broken`), a file in another format not at all, and what was left out is listed in `Taxonomy.load_problems` (a `LoadProblem` with the file, the lines, the column and the parser's words). A lenient load is never cached, and `save` refuses to write a file that was read without some of its statements (`UnreadStatementsError`), since the write would delete them. `diagnose(path, context)` (through the repository port) names every file that does not read, with the repairs that are sure for the editable one only; `write_repaired(path, text)` keeps the file beside it as a `.bak` (never overwriting an older one) and writes the text atomically.

`save(taxonomy, path)` writes the editable file and also every context file the edits changed. At load, each context file's ground triples (as the merged model serialises them) are kept in `Taxonomy.context_baseline`; at save, the difference from that baseline is applied to the file as it is on disk, so only what changed is touched and anything ster does not model stays. A statement is placed by `ster.provenance` (exact triple, or the same subject, predicate and language). Every file is staged to a synced temp file first and only then moved into place, so a failure before the moves leaves all of them as they were; a file nothing touched is not rewritten. `save(taxonomy, <a context file>)` writes that file alone. Only files named in `load(..., unlock=[...])` are ever written: a context file left locked is read-only (its entities are refused an edit and a save never touches it).

A save rebuilds a Turtle file from the model, which holds no comments, so `_comments.carry_comments` merges the text of the file as it is on disk with what rdflib wrote: a statement whose subject says the same as before stays as written with its comments, a changed one is rdflib's text under the comments written above it, a removed one goes with its comments, a new one is appended before the closing comments. It gives up, and the rdflib text is written, when the old file cannot be read or a prefix means another namespace. Statements about a blank node and comments inside a statement are not carried.

Imports: [core](../application/core.md), [diagnosis](../application/diagnosis-py.md), [provenance](../application/provenance-py.md), [domain](../domain/domain.md), [exceptions](../domain/exceptions-py.md), [handles](../domain/handles-py.md), [model](../domain/model-py.md), [workspace_ops](../domain/workspace-ops-py.md), [__init__](../shared/init-py.md), [paths](../shared/paths-py.md), [syntax_repair](../shared/syntax-repair-py.md), [_version](../shared/version-py.md).
