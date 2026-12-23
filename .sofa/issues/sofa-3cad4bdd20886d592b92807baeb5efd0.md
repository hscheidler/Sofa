---
schema: 1
id: sofa-3cad4bdd20886d592b92807baeb5efd0
title: Report which usage bound failed in ledger settle, naming real input_tokens
  vs booked max_input
type: task
created: '2026-12-15T01:05:52Z'
author: sofa
source: null
external_ref: sofa:task:sofa-3cad4bdd20886d592b92807baeb5efd0
links:
- type: discovered-from
  target: sofa-4qlrvoyacfytirqh
- type: duplicates
  target: sofa-5b2abad89fcf723b14d4f962d2d72956
attachments: []
---

In diwan/__init__.py:521-533, settle() compares input_tokens > q['max_input'] but only reports 'unexpected identity or usage; output quarantined' / '...refused transition', so a real input overrun is indistinguishable from a route-identity mismatch. Split the mismatch reason: report which field failed (route identity, input bound, output bound) and, for the input bound, the provider's real input_tokens against the booked q['max_input'] with the unit stated. Record the numbers in the existing 'alarm'/'failed' event detail or a new 'usage-mismatch' event so the quarantine is diagnosable from ledger output. Keep the quarantine and the pool pause behavior identical. Cost: one reason build on a mismatch path only, no hot-path cost.
