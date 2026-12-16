---
schema: 1
id: sofa-d137da9cd6ed4c589d9330c04cbf5cdd
title: Add cross-file concurrency guard test
type: task
created: '2026-12-15T12:40:57Z'
author: sofa
source: null
external_ref: sofa:task:sofa-d137da9cd6ed4c589d9330c04cbf5cdd
links:
- type: parent-child
  target: sofa-x3m5rklnnsix2ohe
- type: validates
  target: sofa-410b908d0c1671695743ca0c349a1122
- type: validates
  target: sofa-ea3dfd3824cf1b9bd2d48da71d6dbe01
- type: validates
  target: sofa-2ce5baaf350b4d56813b565c98483913
- type: validates
  target: sofa-97da1d1e73bea7f1e8ad645861e5a9e8
attachments: []
---

New file tests/sofa/test_concurrency_limit_single_source.py. Import installed_catalog (src/sofa/gateway_admin.py:41) and load_yaml (src/sofa/profile.py:24). Read config/process/process.sofa.yaml via path, take scheduling.concurrency.per_provider. For each provider key present as a catalog model_name, assert catalog litellm_params.max_parallel_requests is positive int and profile value is positive int and <= catalog cap; assert strata 4 <= 8 and copilot 1 positive int. Failure message names profile key, profile value, catalog cap. Test must fail when per_provider.strata set to 9 (non-tautological). Copy fixture style from tests/sofa/test_gateway_price_headroom.py:21-40. No production code change.
