---
schema: 1
id: sofa-rishqutmfcvxpjmg
title: 'Own work item: on rerun with an existing ledger, either write the pool''s…'
type: chore
created: '2026-12-12T22:01:48Z'
author: sofa
source: null
external_ref: sofa:review-finding:200b04698306dd8b898f13e1f4b817186e8c230e1ffd7614b55adfbee2cb97b1
links:
- type: discovered-from
  target: sofa-0143e3f9f68f46400d2d224407bc513d
- type: duplicates
  target: sofa-co5m7v7pdqeqwmwv
attachments: []
---

Independently found by the review of sofa-0143e3f9f68f46400d2d224407bc513d (pull request #62) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py initialize_config — rerun branch: Ledger.create skipped when the ledger exists while the unconditional operator.json write records the newly answered soft/hard (around lines 474-489; carry-over defaults at 399-402)
scenario: An operator reruns sofa init on an already-initialized project (ledger pool exists, e.g. 20/25) and answers the soft/hard prompts with new explicit values, e.g. 50/50, instead of accepting the carried defaults.
expected: After init, either the recorded binding and the enforcing pool agree, or init refuses or confirms when the answered limits differ from the existing pool.
observed: operator.json is rewritten with the new 50/50 while the existing ledger pool keeps 20/25; the record of approved authority and the enforced authority disagree. Base behaved the same way (pool stayed the bootstrap 1,1), so this change did not cause it — the change fixes the fresh-init half of the same inconsistency. Still open after this change; filed as its own work item.
evidence: Static reading of the diff: Ledger.create(db, soft, hard) is inside `if not db.exists()`; the limits dict is written unconditionally; limit() accepts any positive explicit answer (docstring: a fresh binding has no default to accept); the c3 test pins only empty-answer carry-over, not explicit changed answers. Not executed.
suggested fix: Own work item: on rerun with an existing ledger, either write the pool's current limits into operator.json instead of the newly answered ones, or refuse (or require explicit confirmation) when the answered limits differ from the pool; keep the fresh-init behavior introduced here.
