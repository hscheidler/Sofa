---
schema: 1
id: sofa-ayecarzy3dmf5g2e
title: File a work item to extend the good-path guard case with an assertion on the…
type: chore
created: '2026-12-13T10:27:56Z'
author: sofa
source: null
external_ref: sofa:review-finding:4940c665cec58b563e8ead0a901f51ac6f72aec58c1363d5761b7826dfa65c6f
links:
- type: discovered-from
  target: sofa-294c5310b0bd3341bac4121534b61abc
attachments: []
---

Independently found by the review of sofa-294c5310b0bd3341bac4121534b61abc (pull request #90) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py:271 (model_inventory local_json call); tests/sofa/test_profile.py:688-694 (ModelInventoryUrlGuardTests.test_good_base_fetches_the_rstripped_v1_models_url)
scenario: A future edit to model_inventory changes what local_json receives besides the URL — e.g. drops `headers or {}`, swaps the None timeout or the 10 — while URL construction stays correct.
expected: A direct test of model_inventory fails when the local_json argument wiring (headers, None, 10) changes, pinning the full call contract the extraction is supposed to preserve.
observed: The new good-path case asserts only fetch.call_args[0][0] (the URL); positional args 1-3 are unasserted, and no other case calls real model_inventory (init cases mock it whole at tests/sofa/test_profile.py:53). The gap predates this change; the diff itself shows the wiring byte-identical to base, so nothing in this PR regresses it.
evidence: Head test source read: single assertion on call_args[0][0]; executed suite 571/571 green confirms no other direct case covers the wiring; the C7 mutation proof targets the message text only.
suggested fix: File a work item to extend the good-path guard case with an assertion on the remaining local_json args, e.g. call model_inventory(base, headers={'Authorization':'x'}) and assertEqual(fetch.call_args[0][1:], ({'Authorization':'x'}, None, 10)).
