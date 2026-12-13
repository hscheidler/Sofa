---
schema: 1
id: sofa-ignyxymwnsxatktf
title: File a work item to add a case that mocks local_json to return ({'data':…
type: chore
created: '2026-12-13T10:27:58Z'
author: sofa
source: null
external_ref: sofa:review-finding:80e4789c1a76be16303cbd1ad505312f255b0f61f5b81d6d3f4602fd62942893
links:
- type: discovered-from
  target: sofa-294c5310b0bd3341bac4121534b61abc
- type: blocks
  target: sofa-7pg7gyz2z5i3jarg
attachments: []
---

Independently found by the review of sofa-294c5310b0bd3341bac4121534b61abc (pull request #90) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py:272-274 (rows shape check); tests/sofa/test_profile.py:650 (ModelInventoryUrlGuardTests scope)
scenario: The model server answers 200 with a body whose 'data' is not a list, or a body that is not an object, so model_inventory must raise ValueError('model server returned no data inventory').
expected: A direct test pins the no-inventory error contract: mocked local_json returning e.g. ({'data': 'oops'}, None) yields exactly that ValueError from real model_inventory.
observed: No case exercises real model_inventory's rows handling — init cases mock model_inventory whole (tests/sofa/test_profile.py:53) and the new guard class covers only the guard message and the happy-path fetch/URL/dict. This coverage gap exists on main independently of the extraction; the change does not touch the rows-handling lines.
evidence: Head tests read: ModelInventoryUrlGuardTests holds exactly two cases (bad-base message, good-path URL+dict); executed suite 571/571 shows no other direct model_inventory case.
suggested fix: File a work item to add a case that mocks local_json to return ({'data': 'oops'}, None) and asserts ValueError with 'model server returned no data inventory'.
