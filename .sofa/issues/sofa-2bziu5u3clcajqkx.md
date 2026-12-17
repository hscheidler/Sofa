---
schema: 1
id: sofa-2bziu5u3clcajqkx
title: 'small follow-up item: either add ValueError to the Worker.git normalization…'
type: chore
created: '2026-12-15T19:53:58Z'
author: sofa
source: null
external_ref: sofa:review-finding:413e2631cc08f98c37a06be756baa4bbaa27f855e4470de02ca80bdc99aca428
links:
- type: discovered-from
  target: sofa-4b919cfd0f91828dc2d9386b4eb4fc72
attachments: []
---

Independently found by the review of sofa-4b919cfd0f91828dc2d9386b4eb4fc72 (pull request #262) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py:668-672 (Worker.git subprocess.run call)
scenario: a Worker.git caller passes an argument containing an embedded NUL byte; subprocess.run raises ValueError('embedded null byte'), which is neither OSError nor subprocess.SubprocessError, so the exception escapes Worker.git raw and bypasses handlers that catch only Refused
expected: per the invariant that Worker.git failures surface as Refused, an invalid-argument failure would be normalized into Refused naming args[0] and the error
observed: at base 47b7be85 and at head a048f725 the ValueError escapes raw: the new handler's catch list (OSError, subprocess.SubprocessError) does not include it, and the change neither introduced the path nor widened its reach
evidence: diff context at src/sofa/implement.py:663-672 shows the only handler is the new (OSError, subprocess.SubprocessError) clause; ValueError is outside both classes; CPython subprocess raises ValueError for embedded null bytes in argv (documented behavior, not executed in this review); head suite is green 1138/1138, so no guard pins this residual path
suggested fix: small follow-up item: either add ValueError to the Worker.git normalization (Refused naming args[0] and the error) or validate argv for NUL bytes before subprocess.run, pinned by one guard case mocking sofa.implement.subprocess.run with side_effect=ValueError('embedded null byte') and asserting Refused
