---
schema: 1
id: sofa-t6ulonjhhpozrl2t
title: Unify read_issue supplier failure shapes; steps() swallows ledger faults
type: chore
created: '2026-12-20T04:25:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:16dd57083e201bfe05a99b4ce481e6ae
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component runner · component level
Location: src/sofa/runner.py:issue_detail_suppliers.steps
Observed: The same supplier seam returns raises, error dictionaries, and silently degraded rows for equivalent backend failures.
Expected: read_issue consumers can uniformly detect failure and absence; a ledger fault never becomes an apparent unknown step/state.
Evidence: Docstring: "A fault is not swallowed into a missing answer: the read raises". In steps: `try: row = ledger.get(run_id) except Exception: row = None`, then appends `{"run": run_id, "step": None, "state": None}`. step_log_tail: `except Exception: return {"error": "log unavailable"}`. read: `store.issue(issue_id)` is called without a catch.
Suggested change: Define a supplier result convention (raise or `{"error": ...}`), make steps() re-raise ledger faults for owned runs, and map all supplier failures in research.read_issue to one "read failed" answer.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a supplier test with a fake ledger whose get() raises: steps() currently returns a row with state None; assert instead that read_issue reports a read failure (or a shared error envelope).
Affected paths: src/sofa/runner.py, tests/sofa/test_research_search_filters.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

issue_detail_suppliers() is the read-only tool surface consumed by research.read_issue and the model. Its docstring promises that a fault raises so the read answers "read failed", but `steps()` catches any ledger.get exception and reports the row with `state: None`. Meanwhile `step_log_tail()` returns `{"error": "log unavailable"}` and `read()` raises. Consumers must handle three failure conventions and can misread a transient ledger fault as absent data. Expected: one result envelope (or consistent raising), with a ledger fault on an owned step reported as unavailable, not unknown.
Finding key: supplier-error-conventions
