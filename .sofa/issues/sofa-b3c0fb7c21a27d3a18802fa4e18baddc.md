---
schema: 1
id: sofa-b3c0fb7c21a27d3a18802fa4e18baddc
title: Send the OpenRouter bearer key through a no-redirect/no-proxy opener
type: task
created: '2026-12-23T17:06:03Z'
author: sofa
source: null
external_ref: sofa:task:sofa-b3c0fb7c21a27d3a18802fa4e18baddc
links:
- type: parent-child
  target: sofa-3fdsalwgivv7vsel
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component gateway · function level
Location: src/sofa/provider_budget.py:remaining
Observed: Credential-bearing request is issued through the default redirect- and proxy-following opener, with no post-redirect host/scheme validation.
Expected: Use the same no-proxy/no-redirect transport as local_json or a redirect handler that rejects cross-origin redirects and strips Authorization on host change; require the final URL to remain https://openrouter.ai/api/v1/key.
Evidence: `request = urllib.request.Request(KEY_URL, headers={"Authorization": "Bearer " + api_key})` followed by `urllib.request.urlopen(request, timeout=timeout)`. By contrast, gateway.local_json uses `build_opener(ProxyHandler({}), _NoRedirect())` for every outbound call.
Suggested change: Construct the request through build_opener(ProxyHandler({}), _NoRedirect()) or an equivalent redirect-rejecting opener, and validate the final scheme/host before reading the response.
Impact: high · Effort: s · Confidence: high
Check/sensor: Add a unit test that patches the opener to return a 302 to another host and asserts the caller refuses and never sends Authorization to the redirect target; compare with tests/sofa/test_gateway_local_json.py's transport assertions.
Affected paths: src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

provider_budget.remaining sends Authorization: Bearer <provider key> using urllib.request.urlopen with default handlers. Unlike gateway.local_json, this honors proxy environment variables and follows redirects; Python's redirect handler carries request headers to the redirected URL, so a redirect or hostile proxy can forward the provider credential to another origin.
Finding key: provider-budget-credential-redirect

Pinned intake evidence: {"expected":"Use the same no-proxy/no-redirect transport as local_json or a redirect handler that rejects cross-origin redirects and strips Authorization on host change; require the final URL to remain https://openrouter.ai/api/v1/key.","location":"src/sofa/provider_budget.py:remaining","observed":"Credential-bearing request is issued through the default redirect- and proxy-following opener, with no post-redirect host/scheme validation.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"provider_budget.remaining sends Authorization: Bearer <provider key> using urllib.request.urlopen with default handlers. Unlike gateway.local_json, this honors proxy environment variables and follows redirects; Python's redirect handler carries request headers to the redirected URL, so a redirect or hostile proxy can forward the provider credential to another origin.","sensor":"Add a unit test that patches the opener to return a 302 to another host and asserts the caller refuses and never sends Authorization to the redirect target; compare with tests/sofa/test_gateway_local_json.py's transport assertions."}
