---
schema: 1
id: sofa-hawiyi5boo323rr7
title: Documented .sofa/quality state inventory omits report.html and review/status
  files
type: chore
created: '2026-12-23T10:45:23Z'
author: sofa
source: null
external_ref: sofa:quality-review:9cdac4d17cfd2cb87ada1474725e23f2
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component quality · component level
Location: src/sofa/quality.py:<module docstring>
Observed: Three persisted files under `.sofa/quality` are absent from the documented state inventory.
Expected: The state inventory lists every persisted artifact with its purpose and whether it is operational state, an immutable snapshot or a generated report.
Evidence: Docstring lists only `components.json`, `heatmaps/*.json`, `latest.json` and `report.md`. The module defines `HTML_REPORT_FILE = "report.html"`, `REVIEW_STATE_FILE = "review-state.json"` and `SCAN_STATUS_FILE = "scan-status.json"`. `tests/sofa/test_quality_html.py` reads `.sofa/quality/report.html`, and `tests/sofa/test_quality.py` writes and reads `scan-status.json`.
Suggested change: Extend the `.sofa/quality` state list with `report.html`, `review-state.json` and `scan-status.json`, noting each file's purpose and retention/cleanup expectations.
Impact: medium · Effort: s · Confidence: high
Check/sensor: grep -n "HTML_REPORT_FILE\|REVIEW_STATE_FILE\|SCAN_STATUS_FILE\|report.md" src/sofa/quality.py; python -m unittest tests.sofa.test_quality_html.WriteHtmlTests.test_writes_report_beside_latest_and_selects_previous_snapshot tests.sofa.test_quality.QualityScanTests.test_scan_writes_an_active_scan_status_for_status_reporting
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The module docstring enumerates the state under `.sofa/quality` but leaves out files the implementation writes and tests read. Operators and maintainers cannot tell the purpose or lifecycle of the HTML report, review state or scan status from the documentation.
Finding key: quality-doc-state-files
