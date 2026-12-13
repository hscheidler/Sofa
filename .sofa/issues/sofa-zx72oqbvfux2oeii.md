---
schema: 1
id: sofa-zx72oqbvfux2oeii
title: 'protect-tests: make guard-case registration and the permitted-file rule explicit'
type: chore
created: '2026-12-12T21:27:41Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Observed

protect-tests repeatedly loses a round to guard-case registration and to the permitted-file rule. Verbatim
retrospectives from the last 16 hours:

- "guard cases must be registered or edit-added, but pre-implementation discovery cannot import the guard
  module; rule conflicts with documented red/absent state."
- "Guard validation rejects cases inside import-failing modules even when the same edits add them; rule
  undocumented, cost one failed round."
- "Registration rule invisible until error text; fixed by lazy import."
- "Permitted-files rule blocks guard edit. Forced new-file workaround."
- "Rule 7 forbids editing assertions, yet the red baseline came from the prior revision's own guard; correction
  needed explicit justification."
- "wanted: validator preview: apply edits + run discovery before submit" and "inventory refresh before
  validation, or validator accepting cases from the attempt diff".

Expected

The registration rule is stated where it is enforced, and a rejection names its cause (an import failure versus a
missing case name) so the fix is mechanical. The permitted-file set is supplied up front — protect-tests may
create its own guard file, implement may not edit it — so a guard is added deliberately, not via a new-file
workaround. A red baseline that comes from the guard the protection step itself added is recognised as the
intended pre-implementation red state, never a Rule-7 assertion-edit violation.

Gap

Each of these costs a full protect-tests round and is a documentation/validation gap, not a model failure: the
rule is real but invisible (inferred from an error), and the permitted-files set reaches the implementer only
after a rejected round.
