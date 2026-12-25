---
schema: 1
id: sofa-zedvkaez6qp2t7jq
title: SQL uses json_extract over untrusted pin JSON and state strings
type: chore
created: '2026-12-24T06:38:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:7cfb8696ee24bbed140e772c86b85998
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component ledger · function level
Location: src/diwan/__init__.py:CONCURRENCY_INDEXES
Observed: Pin JSON is used directly in SQL expressions with no validation boundary.
Expected: Write-time validation of pin shape and parameterized predicates with a single state vocabulary.
Evidence: `CREATE UNIQUE INDEX ... json_extract(pin,'$.classifier_slot') ...` and repeated `state NOT IN ('done','failed','cancelled')` literals across admit/resume/clear_* and report joins.
Suggested change: Validate pin JSON on insert/update and route state predicates through shared parameterized helpers rather than repeated string literals.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: No direct test; add a test inserting invalid pin JSON and assert no SQLite OperationalError leaks.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Multiple SQL statements build predicates on json_extract(pin,'$.classifier_slot') and state literals; malformed JSON or unexpected values can cause SQLite errors and inconsistent behavior. Ensure all values are bound, JSON validity is guaranteed on write, and schema checks stay centralized.
Finding key: ledger-json-extract-sql-input
