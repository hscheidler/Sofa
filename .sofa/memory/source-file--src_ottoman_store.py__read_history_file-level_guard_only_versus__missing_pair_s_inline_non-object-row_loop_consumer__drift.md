---
schema: 1
key: source-file--src_ottoman_store.py__read_history_file-level_guard_only_versus__missing_pair_s_inline_non-object-row_loop_consumer__drift
created: '2026-12-17T12:02:02Z'
expires: null
status: active
source:
- sofa-1e213293e390433cc166df3070a46ab6
links: []
supersedes: []
---

{"created": "2026-12-17T12:02:02Z", "evidence": "Diff hunk @@ -604,11 +694,11 (row guard stays inline); _read_history and _adopt_or_report_history bodies in the diff; _drift's body is not supplied, so its behavior on a non-object last row is not visible.", "expected": "Row-level non-object validation at the shared helper so every consumer of history rows sees validated dicts.", "id": "history-row-validation-only-in-missing-pair", "location": "src/ottoman/store.py — _read_history (file-level guard only) versus _missing_pair's inline non-object-row loop; consumer _drift", "observed": "The row.get non-object guard the project added lives in _missing_pair alone; _read_history validates file-level corruption only, so the readable-pair arm feeds _drift unvalidated rows and no check runs this shape (the non-object-row tests delete master and state so only _missing_pair executes). Reachability is unchanged from base, so this is not caused by this change. New this round.", "path": "src/ottoman/store.py — _read_history (file-level guard only) versus _missing_pair's inline non-object-row loop; consumer _drift", "revision": "b3cda375f23275beb2450f05008e44f0ff2690ce", "scenario": "A readable pair whose history log contains a line that parses to a non-object (e.g. 123): the readable-pair arm receives events from _read_history with no problem, and _drift reads the last history row for the rev comparison.", "severity": "minor", "source": "sofa-1e213293e390433cc166df3070a46ab6"}
