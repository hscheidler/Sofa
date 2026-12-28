---
schema: 1
id: sofa-qwykctw7jveyh5jk
title: 'Process review: repeated referee loop for sofa-70327299c59557a13dfc85911e2e4238'
type: task
created: '2026-12-28T10:57:37Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-70327299c59557a13dfc85911e2e4238 — Report gateway config drift and the restart requirement instead of a silent stale cap
Resume cursor: protect-tests
Repeated question: guard_repair_stalled | protect-tests | the added guard test failed the checks: unit-tests: error: test_litellm_gateway_infer_attaches_provider_preferences (tests.sofa.test_gateway_optimizer.modelrequestoptimizertests.test_litellm_gateway_infer_attaches_provider_preferences) | keyerror: 'extra_body' | error: test_static_model_routes_per_project_setting_and_context_size (tests.sofa.test_gateway_optimizer.modelrequestoptimizertests.test_static_model_routes_per_project_setting_a
Last failure: the added guard test failed the checks: unit-tests: ERROR: test_litellm_gateway_infer_attaches_provider_preferences (tests.sofa.test_gateway_optimizer.ModelRequestOptimizerTests.test_litellm_gateway_infer_attaches_provider_preferences) | KeyError: 'extra_body' | ERROR: test_static_model_routes_per_project_setting_and_context_size (tests.sofa.test_gateway_optimizer.ModelRequestOptimizerTests.test_static_model_routes_per_project_setting_a

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
