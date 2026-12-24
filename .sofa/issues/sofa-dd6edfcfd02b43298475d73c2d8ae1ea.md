---
schema: 1
id: sofa-dd6edfcfd02b43298475d73c2d8ae1ea
title: Validate local_base before persisting it as a gateway api_base
type: task
created: '2026-12-23T17:19:39Z'
author: sofa
source: null
external_ref: sofa:task:sofa-dd6edfcfd02b43298475d73c2d8ae1ea
links:
- type: parent-child
  target: sofa-iuzf7yb4simsfhaw
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component gateway · component level
Location: src/sofa/gateway_admin.py:build_config
Observed: No validation of local_base before writing api_base; userinfo, query, and fragment are accepted.
Expected: Gateway config contains only clean base URLs with no embedded credentials; invalid bases are refused before config rendering or persistence.
Evidence: tests/sofa/test_gateway_admin.py:test_build_config_rebases_a_local_route_onto_local_base passes local_base='http://localhost:9090/v1' and asserts params['api_base'] == local_base; another test uses local_base='http://host.docker.internal:8080/v1'. src/sofa/gateway.py:local_origin explicitly rejects u.username or u.password or u.query or u.fragment, but build_config uses no equivalent validation.
Suggested change: Add a local_base validator that enforces an allowed http/https base with explicit host and port and rejects userinfo, query, and fragment; call it in build_config before rebasing local routes.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add a test to tests/sofa/test_gateway_admin.py calling gw.build_config({'local_base': 'http://user:pass@host:8080/v1?x=1'}) and assert Refused; also assert a clean non-loopback Docker base such as http://host.docker.internal:8080/v1 remains accepted if that deployment is supported. Run python -m unittest tests.sofa.test_gateway_admin.
Affected paths: src/sofa/gateway_admin.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

gateway_admin.build_config copies a caller-supplied local_base into local route litellm_params.api_base without applying URL validation such as that in gateway.local_origin, which rejects userinfo, query, and fragment. A URL with embedded credentials or query/fragment can be written into the shared gateway config and sent upstream. Validate the base and reject embedded credentials and query/fragment before rendering.
Finding key: gateway-local-base-validation

Pinned intake evidence: {"expected":"Gateway config contains only clean base URLs with no embedded credentials; invalid bases are refused before config rendering or persistence.","location":"src/sofa/gateway_admin.py:build_config","observed":"No validation of local_base before writing api_base; userinfo, query, and fragment are accepted.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"gateway_admin.build_config copies a caller-supplied local_base into local route litellm_params.api_base without applying URL validation such as that in gateway.local_origin, which rejects userinfo, query, and fragment. A URL with embedded credentials or query/fragment can be written into the shared gateway config and sent upstream. Validate the base and reject embedded credentials and query/fragment before rendering.","sensor":"Add a test to tests/sofa/test_gateway_admin.py calling gw.build_config({'local_base': 'http://user:pass@host:8080/v1?x=1'}) and assert Refused; also assert a clean non-loopback Docker base such as http://host.docker.internal:8080/v1 remains accepted if that deployment is supported. Run python -m unittest tests.sofa.test_gateway_admin."}
