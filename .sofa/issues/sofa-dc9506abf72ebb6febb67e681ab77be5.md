---
schema: 1
id: sofa-dc9506abf72ebb6febb67e681ab77be5
title: Ledger.settle decodes untrusted run pin via json.loads without guard and raises
  raw exceptions
type: task
created: '2026-12-24T21:53:21Z'
author: sofa
source: null
external_ref: sofa:task:sofa-dc9506abf72ebb6febb67e681ab77be5
links:
- type: parent-child
  target: sofa-pukvp4juahhb46mr
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component ledger · function level
Location: src/diwan/__init__.py:Ledger.settle
Observed: Raw JSON exceptions and unvalidated dict fields are consumed directly in request lifecycle paths.
Expected: A bounded failure on corrupt pin data and a typed accessor for pin fields.
Evidence: Smell observation: `json.loads(db.execute("SELECT pin FROM runs WHERE id=?", (q["run"],)).fetchone()[0])` walks Ledger -> transaction connection -> cursor -> row -> JSON text -> dict; similar decoding sites appear in begin_request, admit, defer_local_attempt, retire_local_attempt.
Suggested change: Centralize pin decoding in a Ledger accessor returning a typed object/validated dict, treating malformed JSON and missing fields as a refusal, and reuse it at all 7 sites.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: tests/diwan/test_ledger_prior_runs.py; add a ledger test inserting malformed pin into runs and asserting Refused rather than ValueError.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Settle fetches a run's pin from the DB and json.loads it directly, so malformed or corrupt pin text propagates ValueError instead of a controlled refusal. It also uses PIN data to decide rates without validating limits.
Finding key: ledger-pin-json-decode-unguarded

Pinned intake evidence: {"expected":"A bounded failure on corrupt pin data and a typed accessor for pin fields.","location":"src/diwan/__init__.py:Ledger.settle","observed":"Raw JSON exceptions and unvalidated dict fields are consumed directly in request lifecycle paths.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"Settle fetches a run's pin from the DB and json.loads it directly, so malformed or corrupt pin text propagates ValueError instead of a controlled refusal. It also uses PIN data to decide rates without validating limits.","sensor":"tests/diwan/test_ledger_prior_runs.py; add a ledger test inserting malformed pin into runs and asserting Refused rather than ValueError."}
