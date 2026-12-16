---
schema: 1
id: sofa-zv5v5jjcaoxzdwhp
title: 'File as its own hardening item: in route_parallel_caps(), treat a non-list
  rows…'
type: chore
created: '2026-12-15T13:20:55Z'
author: sofa
source: null
external_ref: sofa:review-finding:e9f713a373aa0b36a908721a44212e10f2852b13429fc1e9ec8ffd1e96f136fc
links:
- type: discovered-from
  target: sofa-ad3cb255c1954347a75688c01c117e74
attachments: []
---

Independently found by the review of sofa-ad3cb255c1954347a75688c01c117e74 (pull request #208) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py:66-69 (gateway_rows return contract) interacting with the unguarded loop at src/sofa/project_config.py:87
scenario: Operator saves SHARED/config/gateway/strata.yaml with 'model_list:' left empty (null) or a non-iterable scalar; gateway_rows() returns None; route_parallel_caps()'s for-loop raises TypeError outside its read-try, so the caller's route.cap_unavailable degrade never runs.
expected: A catalog that yields no usable row sequence should degrade to {} like every other catalog-read failure, per the degradation contract this function documents.
observed: The try covers only the gateway_rows() call; a non-iterable return value escapes as TypeError from the loop. In that state the catalog has no deployments at all, so the gateway is already unusable and the tick fails with or without this function; the marginal harm is the missing route.cap_unavailable record and a less clear error.
evidence: Static reading of gateway_rows() at src/sofa/project_config.py:66-69 (returns load_yaml(...)['model_list'] verbatim) and of the loop at :87 outside the try at :83-86; no guard case feeds a non-list rows value (all four patch gateway_rows with a list or a raising side_effect). Likelihood rare (operator edit), impact indirect for this change because the broken catalog breaks the gateway independently; filed as its own hardening item: validate the rows container (isinstance list) or move the loop under the same try, plus one guard clause feeding gateway_rows -> None.
suggested fix: File as its own hardening item: in route_parallel_caps(), treat a non-list rows value as an unreadable catalog (return {}) and consider covering load_yaml's raw parse-error type once load_yaml's contract is confirmed; add a guard case patching gateway_rows to return None.
