---
schema: 1
id: sofa-zqjmf4n6bugclg6a
title: Cache pool spend / avoid repeated full-table spend scans in admit, remaining
  and report
type: chore
created: '2026-12-24T06:35:28Z'
author: sofa
source: null
external_ref: sofa:quality-review:b2f4d6fac4afca81a6f478e573671023
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component ledger · function level
Location: src/diwan/__init__.py:Ledger.admit / Ledger.remaining / report
Observed: Period spend is recomputed by the same JOIN/SUM aggregate at three sites; each admit and each report/render call scans requests.
Expected: One named period-spend definition behind a single helper, with a supporting index or maintained aggregate so admission and report reads are O(1) with respect to request count.
Evidence: Same SQL fragment `SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run WHERE period=?` is repeated in admit, remaining and report (verified duplicated-code and shotgun-surgery observations, high confidence).
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Run `python -m unittest discover tests/diwan` plus a timing probe that settles 10k requests then times 1000 admit() calls; also `grep -n "JOIN runs ON runs.id=run" src/diwan/__init__.py` should return one site.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Each admission and report recomputes period spend with the same correlated aggregate over requests JOIN runs. Under a project with many settled requests this is a full scan on every admit/remaining/report call, and the definition is duplicated in three sites so it can drift. Centralise the period-spend query in one helper and index requests(run) (or cache/maintain a running total per period in the pool row) so admission cost is O(1) rather than O(rows).
Finding key: period-spend-recomputed-three-sites
