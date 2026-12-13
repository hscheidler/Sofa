---
schema: 1
id: sofa-dlr2g4hy4gusqyqs
title: Reconcile the operational store with the files on disk at launch
type: chore
created: '2026-12-12T21:58:26Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-l4ayetxw7o4mrmvt
attachments: []
---

Observed

The tracker and the memory are git-plain files (.sofa/issues/*.md + *.state.json, .sofa/memory/*.md) versioned
with the project. Nothing prevents them being created or edited directly: a git pull or merge, a second
checkout, an editor, or another Sofa instance can add, modify or remove a file the running store never saw. The
store detects a foreign write by content hash (.gitattributes keeps .sofa/** byte-stable for exactly this
reason), but launch does not reconcile the files on disk with the operational state:

- an issue file that now exists on disk (filed elsewhere, or pulled) is not picked up;
- a file edited under the running store is not reported or repaired;
- a .state.json that disagrees with its .md, a dangling memory link, or an issue whose state contradicts its
  history is not surfaced;
- two stores of one project that are merged diverge silently.

Expected

sofa launch reconciles the on-disk issue and memory files with the operational store, deterministically and
safely to repeat:

- import files present on disk but absent from the store (the additive counterpart of the store sync);
- verify each record against its history and its own hash, and report a foreign write with the file and the
  disagreement rather than adopting it silently or discarding it;
- report a record whose state disagrees with its history, a dangling memory link, or a duplicate id, and park or
  repair it under a named policy;
- never silently drop a file, and never resurrect an intentionally deleted one without a record of the deletion.

This is the accepted design: direct file edits cannot be forbidden, so the boundary reconciles instead.

Gap

Sofa treats the store as if only it writes it. Any edit or creation outside a running instance is silently lost,
and a merge of two stores can corrupt the operational view with no launch-time check.
