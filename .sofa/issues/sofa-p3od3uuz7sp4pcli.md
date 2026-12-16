---
schema: 1
id: sofa-p3od3uuz7sp4pcli
title: 'File a store-contract work item: pin reconcile()''s behavior on an…'
type: chore
created: '2026-12-15T12:59:29Z'
author: sofa
source: null
external_ref: sofa:review-finding:83e3f2b526b79a392dcf25077b30cef3441182f832a477bde6682badfb78d2f1
links:
- type: discovered-from
  target: sofa-27536c6b9bd4e9aac83395775b0a582e
- type: blocks
  target: sofa-fa5im5m5u3mrje75
- type: duplicates
  target: sofa-3myw6zsxzpgq56zp
attachments: []
---

Independently found by the review of sofa-27536c6b9bd4e9aac83395775b0a582e (pull request #202) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py reconcile() (unchanged by this diff), as reached from src/sofa/controller.py:1400-1404 launch
scenario: Launch starts on a repo whose tracker store contains an unreadable or corrupt master record (e.g., a truncated or non-UTF-8 .md left by an interrupted write). reconcile() raises instead of returning a problem string; the exception propagates out of the new launch loop and launch ends via the pre-existing ERRORS path instead of reporting a problem and continuing.
expected: Per the task's no-abort promise one could expect every reconcile outcome to surface as a progress line with launch continuing; at minimum the store's behavior on unreadable masters should be pinned by a test so callers know whether store failures abort or report.
observed: The change wires reconcile() into launch with no exception handling (hunk @@ -1393). The implementer's verification discloses 'reconcile raising on an unreadable master would abort launch via ERRORS — pre-existing store behavior, unchanged by this diff'; no test covers that input class — the new guard seeds only a well-formed foreign copy. Before this change a corrupt master could not abort launch; the wiring makes the raise reachable at launch time, but the resulting abort is fail-closed and the raise behavior itself lives in unchanged store code.
evidence: Diff: bare `for problem in _store(repo).tracker.reconcile(): progress(f"Reconcile: {problem}")` with no try/except, confirmed in the diff; tests/sofa/test_launch_reconcile.py writes only a parseable front-matter copy; verification coverage line quoted above; reconcile() source not supplied, so the raise claim rests on the implementer's statement (reported-only) while the absence of launch-side handling is confirmed in code.
suggested fix: File a store-contract work item: pin reconcile()'s behavior on an unreadable/corrupt master record with a store-level test, and either pin launch's abort-via-ERRORS as the intended fail-closed outcome for store failures, or make reconcile report unreadable masters as returned problem strings so the launch no-abort promise covers the store-failure input class too.
