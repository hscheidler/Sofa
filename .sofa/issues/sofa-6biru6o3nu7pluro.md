---
schema: 1
id: sofa-6biru6o3nu7pluro
title: Secret-scan control exists on only one of two duplicated edit-admission paths
type: chore
created: '2026-12-21T06:59:04Z'
author: sofa
source: null
external_ref: sofa:quality-review:25ed87d8bf79ad23d24d8361604393b2
links:
- type: duplicates
  target: sofa-rfxyvlcsb6upreha
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/implement.py:_validate_edit_preimages (vs apply_edits)
Observed: One security control (secret detection) is present in one of two copies of the same admission rule, so the copies can disagree; the bypass is invisible because both paths look like the canonical edit validator and no test asserts that a secret-bearing edit is refused on both.
Expected: A single edit-admission primitive that every path calls, with preimage uniqueness, scope containment and secret scanning as mandatory ordered stages, so an edit either passes all of them or is refused by name before any blob is hashed or committed.
Evidence: Smell observation: "apply_edits and _validate_edit_preimages each independently implement the same edit semantics: new-file creation with old == "", overwrite refusal when content differs, occurrence counting (out[path].count(old), files[path].count(old)), and single-replacement, plus the SECRET check existing only in apply_edits." A separate observation records that commit_edits "guards preimage uniqueness, runs a secret regex, hashes blobs".
Suggested change: Delete _validate_edit_preimages as an independent implementation and make it (and every other caller) delegate to one validate_edits function that returns the normalized edit list or raises; keep the secret regex inside that single function and cover it with a negative test on both entry points.
Impact: high · Effort: m · Confidence: medium
Check/sensor: A test that feeds the same secret-bearing edit (e.g. an added line matching gh[pousr]_[A-Za-z0-9]{16,}) through both admission paths and asserts both raise the same refusal, plus `grep -c "SECRET" src/sofa/implement.py` showing the check occurs in one shared function rather than one branch.
Affected paths: src/sofa/implement.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Editing is implemented twice in implement.py with the same preimage/scope semantics but divergent controls: only apply_edits runs the secret regex. If any caller reaches the second implementation (used for preimage validation of the same edit shapes), the edit is admitted without the secret scan and later hashed and committed by commit_edits. A model reply that embeds a token is then committed into the project repository and can also reach review packets and evidence files that are read elsewhere.
Finding key: secret-scan-duplicate-path-gap
