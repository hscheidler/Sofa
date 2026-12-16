---
schema: 1
id: sofa-cbcda6311a2ce105edc86bf4a1de5f88
title: Record which suite legs executed, not only the pass count
type: task
created: '2026-12-16T18:43:53Z'
author: sofa
source: null
external_ref: sofa:task:sofa-cbcda6311a2ce105edc86bf4a1de5f88
links:
- type: discovered-from
  target: sofa-roygwoqmvjr4d2ho
- type: validates
  target: sofa-c9513c8475675a17366ee48f334ca5ad
- type: validates
  target: sofa-d66ce9046ae8b4bcee04d2cc2cd74eb7
attachments: []
---

Location: src/sofa/baseline.py:63-83 (`evidence`) and src/sofa/candidate_checks.py:225-240 (`checks_pass`). Records keep exit, diagnostics and counts only. `test_inventory` (implement.py:1131) knows which cases exist, never which ran.
What it would have shown: whether tests/sofa/test_deploy.py::SettingsTests legs executed at all on the 1263-pass run.
Mechanism: logging where state is meaningful — carry executed case ids (or per-module pass counts) with the check record and its revision; verify-done compares a criterion's named case against them.
Cost: parse of a -v log if the profile's unit command emits it; otherwise an existing discovery pass (implement.py:1149, timeout 120s) already pays the enumeration. No new suite run if log parsing suffices; state the extra run if not.
Risk: medium, several files in one component with working tests; no wire format change.
Note: if the profile's unit command emits no per-case names, the implementer records that limitation and the task becomes a note.
