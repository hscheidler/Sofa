---
schema: 1
id: sofa-dee3f62774a5d1fa720ff20e3da0dfbc
title: Add report_html flag to quality summary
type: task
created: '2026-12-23T20:29:59Z'
author: sofa
source: null
external_ref: sofa:task:sofa-dee3f62774a5d1fa720ff20e3da0dfbc
links:
- type: parent-child
  target: sofa-jtubtq6x6ehzbiqj
attachments: []
---

Change src/sofa/dashboard_m3.py::_quality_summary. Import quality. Compute report_html as (Path(repo) / '.sofa' / quality.QUALITY_DIR / quality.HTML_REPORT_FILE).is_file() before review-state.json read. Return {} only when repo is None. For non-None repo return dict with report_html even when review-state.json missing or invalid. When valid keep completed, last_component, last_at, last_status, filed, reused, leads unchanged.

Add new tests in tests/sofa/test_dashboard_m3.py ProjectionTests; do not edit existing assertions. Cases: report-only true, neither false, valid state true with keys kept, repo None {}.

Invariants: no writes; existing keys unchanged; existing tests green on this head. Must merge before task-2 because both touch tests/sofa/test_dashboard_m3.py.
