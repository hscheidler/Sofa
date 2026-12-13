---
schema: 1
id: sofa-k4nhlqzykaayiquv
title: Attach the cited source files to protection and review inputs
type: chore
created: '2026-12-12T21:27:41Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Observed

protect-tests, verify-done and adversarial-review receive criteria and touchpoints that cite file:line, but not
the file bodies, so the step invents the seams it pins. Verbatim asks from the last 16 hours of retrospectives:

- "Criteria cite file:line in modules whose content was not in the message, so guards had to invent the seams
  they pin."
- "bodies of the reused modules (src/sofa/report.py, src/sofa/controller.py) were not in the step input, so the
  guard pins the documented contract and had to invent the fake store/env/repo surface instead of observed
  shapes."
- "The bodies of open_decision and decide (src/sofa/decisions.py:27-37, 73-91) were not in the payload; the
  record shape and the choice-consequence text had to be inferred from the description plus test assertions."
- "wanted: the cited source files (src/sofa/report.py:156, src/sofa/controller.py:161, :453, :518-531) supplied
  with this step, so reuse call shapes and the real ledger location could be pinned exactly."

Expected

When a step's criteria, touchpoints or design cite a repository path, the bundle includes that file's content at
the step's revision (bounded and truncated like the other inputs). Where a whole file is too large, include the
cited line range plus its enclosing definition. Review packets should carry the base revision of the files the
diff changes, so a citation can be checked without opening the tree.

Gap

Invented seams produce guards that pin the wrong contract, and reviewers that cannot confirm a citation without
opening the tree — each costing a rework round. The cited paths are already known to the runner; only the bodies
are missing from the payload.
