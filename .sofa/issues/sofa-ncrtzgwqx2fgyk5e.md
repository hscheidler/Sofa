---
schema: 1
id: sofa-ncrtzgwqx2fgyk5e
title: Delivery is constructed from four positional collaborators plus four keyword
  collaborators with an unnamed boolean gate
type: chore
created: '2026-12-21T06:43:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:a0ac8a40a66a6f048e71631a6aed1c09
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:Delivery.__init__
Observed: Construction sites must know argument order and every collaborator's informal method set; a partially-implemented double silently changes production behaviour rather than failing at construction.
Expected: A constructor that names each collaborator and fails fast when one lacks the declared surface, with the skip gate and output cap as named policy values.
Evidence: Signature: `(state, ledger, store, bundles, *, gateway, traces, transport, select_route, allow_crc_skip=False, approval_paths=(), approval_lines=None, output_cap=4096)`; the CRC-skip flag is an unnamed boolean and `output_cap=4096` an inline literal later mixed with `route["max_output_tokens"]` via min(). promote.Promoter.record_observation probes the store instead of requiring it: `if not (hasattr(self.store, "memory_put") and hasattr(self.store, "memory_keys")): return self.file_followup(...)`.
Suggested change: Make all collaborators keyword-only, declare the store/ledger/gateway protocols Delivery and Promoter require and validate them in __init__, and replace allow_crc_skip/output_cap literals with named policy constants or a small DeliveryPolicy value.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: New test constructing Delivery with a store double missing one declared method and asserting a named refusal at construction (not a silent fallback), plus a signature check that every collaborator is keyword-only; python -m unittest tests.sofa.test_delivery_pin_actor tests.sofa.test_delivery.
Affected paths: src/sofa/delivery.py, src/sofa/promote.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Delivery.__init__ takes state, ledger, store, bundles positionally and gateway, traces, transport, select_route, allow_crc_skip, approval_paths, approval_lines, output_cap as keywords, so callers depend on positional order and on duck-typed collaborators whose required surface is undeclared. Elsewhere the same store is capability-probed (hasattr memory_put/memory_keys) instead of being an interface. Expected: named/keyword-only collaborators behind declared protocols (or small constructor objects), with the CRC-skip gate and output cap named rather than inline defaults.
Finding key: delivery-constructor-surface
