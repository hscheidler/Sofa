---
schema: 1
id: sofa-i5ux3vtdg4zd55ga
title: Operator-facing recovery/limitations documentation for the ledger is absent
type: chore
created: '2026-12-24T06:24:52Z'
author: sofa
source: null
external_ref: sofa:quality-review:98c106903ccbf4f4d7be22fc07a8cdfa
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component ledger · component level
Location: src/diwan/__init__.py:report/main and Ledger pause/clear_* methods
Observed: Recovery semantics and the report CLI's purpose, read-only guarantee and limits are documented only in test files.
Expected: The module docstring and the report CLI entry document pause semantics, auto-clear vs operator-clear paths, the read-only guarantee on the report path, and the known limitation that a corrupt ledger raises while a table-less ledger degrades to empty.
Evidence: Pause tokens appear as bare literals across methods ('unreconciled provider request' in cancel/clear_unreconciled_pause/clear_reconciled_pause/retire_local_attempt); tests/sofa/test_ledger_wedge_sweep.py docstring carries the acceptance narrative ('a real Ledger paused 'unreconciled provider request' ... is retired and the pause clears inside one ledger_gate call, with no operator action'); test_report_corrupt_ledger.py documents the one deliberate degrading caller (dashboard._ledger_data) in prose because no source doc states the readability policy.
Suggested change: Add an 'Operating the ledger' docstring section and --help text covering pause tokens and who clears them, the uncertain-reservation rule, set_budget resume behavior, the report CLI's read-only mode, and the corrupt vs table-less ledger distinction.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: python -m diwan.report? / mp = run of report.main('--help') mentions read-only and degradation semantics; plus a docstring assertion test.
Affected paths: src/diwan/__init__.py, tests/sofa/test_ledger_wedge_sweep.py, tests/sofa/test_report_corrupt_ledger.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Operational knowledge needed to run the ledger is scattered only in test docstrings and memory notes: what a pool pause means ('unreconciled provider request' vs 'budget-exhausted' vs 'provider budget-exhausted'), which pauses clear on their own (retire_local_attempt / clear_reconciled_pause) and which need an operator (clear_unreconciled_pause), what an uncertain request keeps reserved and why, how set_budget clears a covered budget pause, and how to run the read-only report CLI (report/main with argparse). None of this is documented on the module or on the CLI parse entry. An operator who sees a paused pool has to read Ledger internals or tests such as tests/sofa/test_ledger_wedge_sweep.py to learn the recovery procedure.
Finding key: ledger-operator-recovery-undocumented
