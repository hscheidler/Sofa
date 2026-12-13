---
schema: 1
id: sofa-f32bbcfdb2dd3da6adbe8f670aadca65
title: Degrade to empty when a ledger file has no runs table
type: task
created: '2026-12-13T06:16:09Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f32bbcfdb2dd3da6adbe8f670aadca65
links:
- type: discovered-from
  target: sofa-wrtn4bvemhq7qhqx
- type: validates
  target: sofa-3b0fcd8a543a76b2089009f17102486a
- type: validates
  target: sofa-b1eb3582fe4a5a0e4c95755cb85e7018
- type: validates
  target: sofa-73b15fe131dda2479c5b4b2be2af9549
attachments: []
---

src/sofa/report.py:97-103 `_read_only` opens mode=ro only. Add runs-table probe (sqlite_master) or catch sqlite3.OperationalError inside the one place both consumers share.
Consumers: `_ledger` src/sofa/report.py:107-112, `recent_runs` src/sofa/report.py:139-153.
Missing file returns {}/[]; present-but-table-less file raises `sqlite3.OperationalError: no such table: runs`.
Keep documented shape: _ledger {}, recent_runs []. Optional named diagnostic.
Update recent_runs docstring src/sofa/report.py:140-158: cover invalid-schema file, not only missing file.
Cheapest point: single table probe at open, before any SELECT. Cost: one extra sqlite_master query per open, no hot path.
