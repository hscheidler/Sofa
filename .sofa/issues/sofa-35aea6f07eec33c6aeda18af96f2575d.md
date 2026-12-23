---
schema: 1
id: sofa-35aea6f07eec33c6aeda18af96f2575d
title: Make define-done refuse an executable criterion whose check is prose, naming
  the criterion id and check string
type: task
created: '2026-12-20T01:14:17Z'
author: sofa
source: null
external_ref: sofa:task:sofa-35aea6f07eec33c6aeda18af96f2575d
links:
- type: discovered-from
  target: sofa-q5eq5yiezxlnvsik
- type: grouped-into
  target: sofa-ba78087b038ff9d18f42d60736aa36de
attachments: []
---

- Gap: define-done accepts prose check under kind executable.
- Location: src/sofa/planning.py `criteria()` (validates id/kind/text only) and checked_output define-done branch after `requires_executable_surface`.
- Mechanism: earliest checkable point — write-time shape guard, reuse sofa.checks._is_shell_command.
- Reject an executable criterion whose check fails _is_shell_command, phrasing the refusal like the existing requires_executable_surface refusal.
- Refusal text carries criterion id (e.g. C2) and the offending check string, so the author sees the cause without opening the issue.
- Keep checklist criteria accepted unchanged.
- Cost: one predicate call per criterion at define-done; no runtime cost in the check or b-tree path.
- Guards: add cases to tests/sofa/test_define_done_surface.py; existing accepted-command case must stay green.
