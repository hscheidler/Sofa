---
schema: 1
id: sofa-laip7hjwm4kkoin2
title: 'Own work item: in _read_only, resolve first (Path(path).resolve()) or validate…'
type: chore
created: '2026-12-12T20:11:19Z'
author: sofa
source: null
external_ref: sofa:review-finding:c4bf3ef0c36d845a5a26af49af179f2f7bf8ea9e4441906e1e6fc1b50655dc2c
links:
- type: discovered-from
  target: sofa-b22abe8d1ad4b68500bf9a1d268425f6
- type: blocks
  target: sofa-67lnxizsolkoxw3s
attachments: []
---

Independently found by the review of sofa-b22abe8d1ad4b68500bf9a1d268425f6 (pull request #63) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/report.py _read_only (new) and the pre-existing idiom it copies from src/sofa/report.py:101 (_ledger, present at base 9b0a225)
scenario: A caller passes an existing ledger by relative path, e.g. recent_runs('ledger.db', 5) or build() with a relative ledger path; Path(path).as_uri() raises ValueError for relative paths after the is_file() guard has already passed.
expected: The read-only ledger openers either resolve the path before as_uri() or fail with clear validation; an existing ledger yields rows instead of an unhandled ValueError.
observed: Both the pre-existing _ledger connect and the copied _read_only idiom call Path(path).as_uri() + '?mode=ro'; stdlib pathlib raises ValueError on a relative path, so an existing relative ledger crashes report generation. Every current caller passes absolute paths, so the defect is latent.
evidence: Diff hunks for _read_only/recent_runs and the removed inline connect in _ledger (old hunk: sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)); pathlib.as_uri contract: ValueError if the path is relative; no case in tests/sofa/test_dashboard.py or the recorded report tests exercises a relative path.
suggested fix: Own work item: in _read_only, resolve first (Path(path).resolve()) or validate and document the absolute-path requirement, and add a case for an existing relative ledger; fix once for _ledger and recent_runs since they now share the opener.
