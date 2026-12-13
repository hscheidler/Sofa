---
schema: 1
id: sofa-5da9a0210dff4adecad4ef77410e523e
title: 'Report ledger opener: failure names the ledger path and opener'
type: task
created: '2026-12-13T05:41:48Z'
author: sofa
source: null
external_ref: sofa:task:sofa-5da9a0210dff4adecad4ef77410e523e
links:
- type: discovered-from
  target: sofa-laip7hjwm4kkoin2
- type: validates
  target: sofa-818751679de4998de95a66415c9e473b
- type: validates
  target: sofa-bd6159bbeec277b7548c841723116cee
attachments: []
---

Wrap the read-only sqlite open so a path that cannot be expressed as a URI fails with facts, not bare stdlib text.
- Location: shared opener idiom at src/sofa/report.py:101 (`sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)`), reached after the `is_file()` guard at src/sofa/report.py:99.
- Same opener is used by `build()` for `ledger_path` (src/sofa/report.py:156,171) and, on the PR63 branch, by `_read_only`/`recent_runs` (absent at checkout dc2735b, grep exit 1; fix once for all three).
- Also in scope: the same `as_uri()` shape outside report (src/sofa/backup.py:146,213; src/sofa/controller.py:438; src/sofa/project_planner.py:184; src/sofa/project_gc.py:78) -- apply the message fix only where a one-line change touches no contract; leave the rest as notes.
- Mechanism: error reporting whose message carries the facts. Raise ValueError naming the caller-supplied path string, its resolved absolute candidate (Path.resolve(), no is_file check), and the ledger role (report ledger). Do not silently fall back to `{}` when the file exists but cannot be opened: that path already hides the cause (only the absent-file case returns `{}` at src/sofa/report.py:99-100).
- Cost: report generation only, once per report; not a hot path. No metric, no schema, no public signature change. Tests touch one module.
- Reference counterexample that resolves first: src/sofa/experiment.py:123.
