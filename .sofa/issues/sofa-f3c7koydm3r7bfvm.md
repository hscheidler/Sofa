---
schema: 1
id: sofa-f3c7koydm3r7bfvm
title: Document what report() reads from tables the ledger does not own
type: chore
created: '2026-12-24T06:24:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:b666f3ba28ef70ee7b3e126dbef2a274
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component ledger · component level
Location: src/diwan/__init__.py:report / Ledger.active_event / Ledger.admit / Ledger.settle
Observed: Cross-component table ownership is implicit; the ledger's report reader encodes other subsystems' schema with no documented boundary or degradation contract.
Expected: The ledger documents exactly which tables it owns and which it reads from other owners, including the degradation rule when a foreign table is absent (empty section, not raise), so schema changes have a written partner.
Evidence: Smell records: 'The ledger queries tables it never creates: active_event and admit read recovery_ops, and report() probes sqlite_master for deliveries, holds, recovery_ops and joins check_attempts and json_extract(pin,'$.delivery_key'). Ledger.create creates none of recovery_ops, deliveries, check_attempts'. Source shows admit does `UPDATE recovery_ops SET progress=? WHERE id=?` and settle the same; report builds sections from `SELECT item,base,head FROM deliveries WHERE state='accepted'` and `check_attempts (state='waste')`.
Suggested change: Add a 'Tables read but not created here' docstring section naming recovery_ops, deliveries, holds, check_attempts, raw_copies with their owner module, and state the absent-table rule that report() and admit() must follow.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a test that creates a ledger via Ledger.create and asserts report(path) succeeds and returns the documented empty sections for the foreign tables it probes; document the list in the module docstring.
Affected paths: src/diwan/__init__.py, src/sofa/backup.py, src/sofa/recovery.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

report() and Ledger.active_event/admit/settle read tables that Ledger.create never creates: recovery_ops, deliveries, holds, check_attempts, raw_copies (created by sofa.backup). report() probes sqlite_master for 'deliveries', 'holds', 'recovery_ops' and joins check_attempts and json_extract(pin,'$.delivery_key'). Nothing in the source states which component owns those tables, what a missing table means, or that admit() will emit UPDATE recovery_ops SET progress=? against a table that may not exist. A maintainer changing the recovery or delivery schema has no documented interface to keep working, and the ledger's own docstring claims the module is 'the metered step ledger'.
Finding key: ledger-borrowed-schema-undocumented
