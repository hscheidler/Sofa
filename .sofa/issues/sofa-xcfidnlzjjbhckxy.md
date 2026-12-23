---
schema: 1
id: sofa-xcfidnlzjjbhckxy
title: Model reply fields are coerced by convention instead of rejected at the boundary
type: chore
created: '2026-12-21T06:59:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:2bdde4b237b7583891f30c6f6d750755
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/delivery.py:optional_edits / parse_scope_expansion
Observed: Validation of the untrusted step output is split between a permissive normalizer and per-caller ad-hoc checks; a reply carrying `edits` as a bare string, or as objects missing path/old/new, is accepted at one site and refused (differently) at another.
Expected: Every step reply passes one boundary validator that raises Refused naming the offending field, step and shape; `edits` and `scope_expansion` are either an array of fully typed objects or the reply is rejected, with the same message from every caller.
Evidence: Smell observation: "Both helpers accept three shapes for one model field — None, a string whose lowered form is in `_NOT_NEEDED`, or a list — and return a list only by convention. Every caller must remember the normalisation; a caller passing the raw reply value to `seq(...)` (as done with `seq(out[\"guards\"], ...)`) gets different error behaviour than through `optional_edits`."
Suggested change: Make optional_edits/parse_scope_expansion strict per step: return a validated list or raise Refused with the field name, and call canonicalize_step_output/validate_model_output once at the advance boundary so no downstream site has to re-normalize.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: A table of malformed replies (`{"edits": "none"}`, `{"edits": {"path": "a", "old": "", "new": "x"}}`, `{"edits": [{"path": "a"}]}`) driven through validate/advance for the steps that read edits, asserting the identical Refused message for each rather than success at one site and failure at another.
Affected paths: src/sofa/delivery.py, src/sofa/implement.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Two reply fields, `edits` and `scope_expansion`, accept three different shapes (None, a sentinel string such as 'not needed', or a list) and are normalized only by convention. Callers that pass the raw reply value to the generic sequence helper get different error behaviour than callers that go through the normalizer, so the same malformed reply can be rejected on one step and silently coerced on another. The parsed shape then decides which files the commit path touches, which is exactly where a loosely typed reply is most damaging.
Finding key: reply-field-shape-coercion
