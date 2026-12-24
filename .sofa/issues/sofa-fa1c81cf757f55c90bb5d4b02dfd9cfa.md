---
schema: 1
id: sofa-fa1c81cf757f55c90bb5d4b02dfd9cfa
title: Make the no-redirect credential control a public, tested contract
type: task
created: '2026-12-23T17:01:53Z'
author: sofa
source: null
external_ref: sofa:task:sofa-fa1c81cf757f55c90bb5d4b02dfd9cfa
links:
- type: parent-child
  target: sofa-uoat5ymsf5tzvqe5
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component gateway · component level
Location: src/sofa/gateway.py:local_json
Observed: The no-redirect security control depends on a private cross-package symbol and lacks a redirect regression test.
Expected: The no-redirect handler is a public or local implementation, and a test proves local_json refuses redirects without forwarding Authorization.
Evidence: src/sofa/gateway.py imports from ottoman import _NoRedirect and builds build_opener(ProxyHandler({}), _NoRedirect()).open(request, timeout=timeout). tests/sofa/test_gateway_local_json.py covers empty, non-JSON, and HTTPError cases but has no redirect case and no assertion that Authorization is not forwarded.
Suggested change: Expose ottoman.NoRedirect as a public API or define a small local no-redirect handler in gateway.py, and add a redirect regression test for every credential-bearing local_json path.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a test to tests/sofa/test_gateway_local_json.py using a local server returning 302 to a second server; assert local_json raises HTTPError or Refused and the second server receives no Authorization header. Also assert the module no longer imports _NoRedirect. Run python -m unittest tests.sofa.test_gateway_local_json.
Affected paths: src/sofa/gateway.py, src/ottoman/__init__.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

gateway.local_json prevents redirects on credential-bearing calls by importing _NoRedirect from the sibling ottoman package, a private symbol. A security control on Authorization-bearing traffic should not depend on another package's private name, and there is no regression test asserting that a 302 is refused. Expose a public no-redirect handler or implement one locally and test redirect behavior.
Finding key: gateway-no-redirect-private

Pinned intake evidence: {"expected":"The no-redirect handler is a public or local implementation, and a test proves local_json refuses redirects without forwarding Authorization.","location":"src/sofa/gateway.py:local_json","observed":"The no-redirect security control depends on a private cross-package symbol and lacks a redirect regression test.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"gateway.local_json prevents redirects on credential-bearing calls by importing _NoRedirect from the sibling ottoman package, a private symbol. A security control on Authorization-bearing traffic should not depend on another package's private name, and there is no regression test asserting that a 302 is refused. Expose a public no-redirect handler or implement one locally and test redirect behavior.","sensor":"Add a test to tests/sofa/test_gateway_local_json.py using a local server returning 302 to a second server; assert local_json raises HTTPError or Refused and the second server receives no Authorization header. Also assert the module no longer imports _NoRedirect. Run python -m unittest tests.sofa.test_gateway_local_json."}
