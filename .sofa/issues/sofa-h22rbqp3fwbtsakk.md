---
schema: 1
id: sofa-h22rbqp3fwbtsakk
title: Normalize restated review findings and detect already-addressed responses
type: chore
created: '2026-12-17T07:55:21Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Retrospective evidence (last 24h): ~19% of retrospectives mention duplicate/restated findings or review loops. Examples: one defect is restated under three different finding signatures and forces three resolutions; dedupe-by-cause leaves distinct cause tokens for one defect while responses answer only some; a rework finding asks for a guard already present in head.

Change: strengthen review-finding identity normalization and already-addressed detection. Canonicalize causes/signatures across restatements (same location/defect wording), detect when the demanded behavior/guard is already present at head, and collapse repeated restatements to one open finding while preserving an explicit trail of reviewed responses. Keep the existing convergence/no-worse-open-findings policy intact.

Acceptance: restated findings for one defect produce one actionable signature/id; a finding already satisfied at head is marked addressed/deduped rather than driving another rework; existing review convergence and verdict tests stay green; new tests cover three-signature restatement and already-present guard detection.
