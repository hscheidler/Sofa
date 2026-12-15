---
schema: 1
id: sofa-g6jxynblz6inobsk
title: Design and done-criteria cite paths or lines that do not exist at the base
  revision
type: chore
created: '2026-12-15T00:00:50Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Design and done-criteria cite paths/lines that do not exist at the base revision

## Observed

Recent retrospectives show the design/define-done steps citing anchors that are wrong or absent, and later
steps paying for it:

- `tnuazo2o` (plan-tasks): "Design block cited wrong line anchors (report.py:156, controller.py:518) vs actual
  :204/:602; had to re-derive"; wanted "Design step cite exact function definition lines, or quote function
  names instead of line numbers."
- `64f03yie` (plan-tasks): "Item done_criteria names a test file and ArgumentGuards class that do not exist in
  the checkout; grep of tests/ returned nothing, forcing inference."
- `nvo_qhob` (define-done): "Design field cites line numbers I read... dedupe lines ... are draft claims, not
  re-verified."

A wrong `path:line` or a fabricated class/file in a criterion sends the implementer and verifier after
something that is not there, and verify-done later scores the criterion unverifiable.

## Expected

A citation in a design or done criterion resolves at the item's base revision: the path exists, the line range
is in the file, and a named symbol exists there. Prefer function/symbol names; a raw line number that moved or
never existed is corrected before the task is planned, not after a failed round.

## Acceptance

- A deterministic check over the design/criteria rejects (or flags before planning) a cited path that is
  absent at the base revision, a line range past EOF, or a symbol not defined at that location.
- A criterion that names a test file/class/case confirms those exist in the base checkout.
- A fixture design citing a non-existent path or line is refused by this check.
