---
schema: 1
id: sofa-slrafc7qssnp6mjr
title: Cover all five step_log_tail refusal and degradation paths
type: chore
created: '2026-12-20T05:41:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:e6a1dedfb849e4f7fe3153ba16cb9d94
links:
- type: duplicates
  target: sofa-d6yzecbteo3xdngq
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component runner · component level
Location: src/sofa/runner.py:issue_detail_suppliers.step_log_tail
Observed: Five distinct refusal/degradation paths in one nested closure, none mapped to a named test in the supplied evidence; a regression that widens the containment check or drops the symlink test would not be distinguished from correct behaviour.
Expected: A table-driven test over the supplier proving, for each branch, the observable result: foreign id → 'run belongs to another item'; ledger raise → 'log unavailable'; unparseable pin with a foreign pinned path → 'log unavailable' and no fallback outside the owned run; symlink / not-a-regular-file / out-of-root path → 'log unavailable'; missing file → 'log unavailable'; permission error → raises, so research.read_issue reports a read failure rather than absence.
Evidence: Branches in the closure: `if run_id not in owned: return {"error": "run belongs to another item"}`; ledger `except Exception: return {"error": "log unavailable"}`; `except ValueError: pin, readable = {}, False`; `if path.is_symlink() or not path.is_file(): return {"error": "log unavailable"}`; `inside = path.resolve().is_relative_to(Path(root).resolve())` else 'log unavailable'; `except FileNotFoundError: return {"error": "log unavailable"}` with other OSErrors left to propagate.
Suggested change: Extract the path-safety decision into a small pure helper (root, pinned path, owned-run check → path or error) and test that helper exhaustively, then keep one end-to-end supplier test per error string.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: New tests in tests/sofa/test_runner.py (or a dedicated test_runner_issue_suppliers.py): test_step_log_refuses_foreign_run, test_step_log_unavailable_on_ledger_fault, test_step_log_refuses_symlink_and_outside_root, test_step_log_propagates_non_filenotfound_oserror; run with `python -m unittest tests.sofa.test_runner`.
Affected paths: src/sofa/runner.py, tests/sofa/test_runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Five distinct refusal/degradation paths in one nested closure, none mapped to a named test in the supplied evidence; a regression that widens the containment check or drops the symlink test would not be distinguished from correct behaviour.
Finding key: step-log-tail-branches
