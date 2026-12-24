---
schema: 1
id: sofa-q6jlkjxwq546kigf
title: 'Process review: repeated referee loop for sofa-44b49baa51f5847998aca57e696bbd61'
type: task
created: '2026-12-24T22:20:11Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-44b49baa51f5847998aca57e696bbd61 — Do not let CredentialsExpired take the fallback-permitting NotDispatched path
Resume cursor: protect-tests
Repeated question: guard_repair_stalled | protect-tests | the added guard test failed the checks: unit-tests: error: test_credentials_expired_refuses_once_and_pauses_for_operator_repair (tests.sofa.test_gateway_context.gatewaycontextcontracttests.test_credentials_expired_refuses_once_and_pauses_for_operator_repair) | sofa.gateway.credentialsexpired: deployment authorization refused | typeerror: 'list' object is not callable
Last failure: the added guard test failed the checks: unit-tests: ERROR: test_credentials_expired_refuses_once_and_pauses_for_operator_repair (tests.sofa.test_gateway_context.GatewayContextContractTests.test_credentials_expired_refuses_once_and_pauses_for_operator_repair) | sofa.gateway.CredentialsExpired: deployment authorization refused | TypeError: 'list' object is not callable

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
