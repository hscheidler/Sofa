---
schema: 1
id: sofa-7lkhdivjdcpm4kwc
title: Promoter stores per-turn review state on self and reads it back through getattr
  fallbacks
type: chore
created: '2026-12-21T06:37:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:3ceec904c294de643486c0ac2aa7f81f
links:
- type: blocks
  target: sofa-mpr3bkxkgrzsb642
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: src/sofa/promote.py:Promoter.review, Promoter.probe_renamed, Promoter.file_followup
Observed: A one-turn fact is carried as instance state guarded by getattr defaults, so no caller can tell a fresh turn from a stale or absent one.
Expected: Review-turn data is passed explicitly (or stored in the review's durable record), so a missing value is a refusal rather than the empty/'unprobed' default and a second turn cannot observe the first turn's head.
Evidence: `self._review_head = head` and `self._review_probes` are assigned inside review, then read as `head = getattr(self, "_review_head", None)` in probe_base->probe_renamed and `head_revision = str(getattr(self, "_review_head", None) or "")` in file_followup; probes are read as `str((getattr(self, "_review_probes", None) or {}).get(key) or "unprobed")`.
Suggested change: Thread head and probes as parameters through perspectives/probe_base/probe_renamed/file_followup (or read them from the carry entry written by review), delete self._review_head and self._review_probes, and remove the getattr(..., None) fallbacks.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Run two review turns on one Promoter instance with different heads and assert file_followup/probe_renamed use the second head; also assert that calling probe_renamed/file_followup before review() raises rather than yielding 'unprobed'/''.
Affected paths: src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Promoter.review assigns self._review_head = head and self._review_probes once per review turn, but those fields are read far from the assignment: perspectives, probe_base->probe_renamed (head = getattr(self, '_review_head', None)) and file_followup (head_revision = str(getattr(self, '_review_head', None) or '')). The data is only valid while one review turn runs, so the getattr(..., None) fallbacks exist precisely because the field is absent outside it. Scenario: a second review turn (rework round) or any call to file_followup/probe_renamed outside review silently reuses the previous head or substitutes 'unprobed'/'' for probes, so review attribution and the filed follow-up's head_revision can describe the wrong revision. Expected: the head and probe map travel as explicit arguments into reanchor/probe/file_followup, or are persisted in the carry record that already checkpoints the turn.
Finding key: promoter-turn-state-on-self
