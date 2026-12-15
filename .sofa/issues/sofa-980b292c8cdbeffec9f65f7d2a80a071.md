---
schema: 1
id: sofa-980b292c8cdbeffec9f65f7d2a80a071
title: Known-only severity ranking in review_result merge
type: task
created: '2026-12-14T13:52:59Z'
author: sofa
source: null
external_ref: sofa:task:sofa-980b292c8cdbeffec9f65f7d2a80a071
links:
- type: parent-child
  target: sofa-6764k5xc62aquuti
- type: validates
  target: sofa-a132bcf8187464fd5a898dda11606183
- type: validates
  target: sofa-9c032be6e910f29e97f3df36705f7cf7
- type: validates
  target: sofa-e9255bdd9967e52950d8b6ac18b4f2c2
- type: validates
  target: sofa-5deb7a0291ded1869a201a2146a7ce51
- type: validates
  target: sofa-6f93ef7cfa05b4e31440f0efe8d4f447
- type: validates
  target: sofa-e23b234154ed6fb223263a6c29ee799a
- type: validates
  target: sofa-d54d7af506ce61cb83a28e66ae8bd77c
- type: validates
  target: sofa-feeb18e3db4c412d074e017b2bf7948d
attachments: []
---

Add module helper in src/sofa/delivery.py: `SEVERITY_RANK = {trivial:0, minor:1, major:2, critical:3}` (no `unknown`) plus `sev_rank(s) -> int` returning rank or -1. Replace merge compare at src/sofa/delivery.py:252 (`SEVERITY.index(...) > SEVERITY.index(...)`) with `sev_rank(f["severity"]) > sev_rank(findings[key]["severity"])`. Leave `SEVERITY` tuple at :226 text and order untouched (membership validation at :249 depends on it). Add cases to tests/sofa/test_delivery.py: critical-then-unknown keeps `critical` plus critical report's scenario/evidence text; unknown-then-critical stores `critical`; major-then-minor keeps major; minor-then-major becomes major. Do NOT edit tests/sofa/test_review_result_severity_merge.py (protected). First check that protected module's report payload is well-formed: runner last_check shows both repro tests error with `diwan.Refused: missing required perspective`, not an assertion failure. If the module itself is malformed, stop and report — do not modify it.
