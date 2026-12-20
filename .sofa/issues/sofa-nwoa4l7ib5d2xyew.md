---
schema: 1
id: sofa-nwoa4l7ib5d2xyew
title: Remove duplicate report-block normalization in result
type: chore
created: '2026-12-20T04:18:36Z'
author: sofa
source: null
external_ref: sofa:quality-review:dae1ad91728cd1955777e9a0e35aa2e1
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: src/sofa/runner.py:result
Observed: Report blocks are normalized twice on every non-delivery result; the redundant second owner can drift from validate_report.
Expected: One normalization entry point; result relies on validate_report and does not re-run _report_block.
Evidence: `validate_report(value)` is followed immediately by `for name, fields in REPORT_CONTRACT.items(): value[name] = _report_block(value[name], fields)`, while validate_report's body already performs `value[name] = _report_block(value.get(name), fields)` for the same mapping.
Suggested change: Delete the second REPORT_CONTRACT loop in result; if a normalized return value is needed, have validate_report return it.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.test_output_contract tests.sofa.test_runner` plus a test with an off-contract enum or malformed block asserting the block is normalized once.
Affected paths: src/sofa/runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

result calls validate_report(value), which already loops REPORT_CONTRACT and applies _report_block, then repeats the identical loop. The same normalization rule has two owners and runs twice.
Finding key: runner-double-report-normalize
