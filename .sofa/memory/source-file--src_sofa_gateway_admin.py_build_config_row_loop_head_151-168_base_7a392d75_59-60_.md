---
schema: 1
key: source-file--src_sofa_gateway_admin.py_build_config_row_loop_head_151-168_base_7a392d75_59-60_
created: '2026-12-17T10:14:28Z'
expires: null
status: active
source:
- sofa-40ea2d13d5ac5827a0c20bd578bbc5d6
links: []
supersedes: []
---

{"created": "2026-12-17T10:14:28Z", "evidence": "Diff read line by line: head keeps the unguarded params['model'].startswith subscript exactly as base's row['litellm_params']['model'].startswith; installed_catalog's normalization and model_name fallback never rescue a model-less row, so the crash surface is unchanged; no reproduction executed — traced statically", "expected": "The render fails closed with an error naming the registry file and the offending row identity", "id": "gateway-render-keyerror-on-malformed-registry-row", "location": "src/sofa/gateway_admin.py build_config row loop (head ~151-168; base 7a392d75 ~59-60)", "observed": "build_config subscripts params['model'] unguarded and the render aborts with KeyError('model'); the traceback points at gateway_admin.py, not at config/gateway/strata.yaml or the row index; identical on base 7a392d75 and head, so not caused or made more reachable by this change", "path": "src/sofa/gateway_admin.py build_config row loop (head ~151-168; base 7a392d75 ~59-60)", "revision": "7a392d7597f4e3aeb0492f103d3285d85ecd5591", "scenario": "Operator edits the installed shared registry config/gateway/strata.yaml so a model_list row lacks litellm_params.model, then renders the gateway admin config", "severity": "minor", "source": "sofa-40ea2d13d5ac5827a0c20bd578bbc5d6"}
