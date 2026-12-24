---
schema: 1
id: sofa-qdgk5exry2smkibx
title: Separate bridge HTTP transport, SSE framing and request lifecycle state from
  the brain logic
type: chore
created: '2026-12-22T23:43:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:f07991b043ba5f36321c054e7dce39d8
links:
- type: duplicates
  target: sofa-z7z5av7dmzaciwet
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component gateway · file level
Location: src/sofa/gateway.py:bridge/Handler.do_POST
Observed: A reader following one request must jump between nested closures, a thread callback, a shared dict written by three different owners, and an undeclared instance attribute (self.response_started) to know when a turn is refused, charged, streamed or failed.
Expected: Transport handler and completion engine are separate units with declared inputs/outputs; per-request lifecycle state is an object (used/charged/error/response_started) owned by one place, and send paths (JSON envelope vs SSE frames) read as small focused helpers.
Evidence: Recorded observation: do_POST 'carries at least seven responsibilities: capability-path/turn-reuse refusal (self.path != path + "/chat/completions", state["used"]), body size and alias validation, message sanitisation that strips tools, streaming setup plus a background heartbeat thread, delegation to _completion, OpenAI/SSE envelope and usage-chunk framing (two separate response builders), and error capture into state["error"]'; bridge() takes 15 parameters and forwards 13 to _completion; `state = {'used': False, 'charged': False, 'error': None}` is mutated by Handler.do_POST (used/error), _completion (charged), and read in bridge's finally.
Suggested change: Move Handler/Server/heartbeat into a bridge transport module (or top-level classes) with an explicit bridge() request dataclass; split do_POST into _read_and_validate_request, _serve_stream and _serve_json helpers; replace state dict with a RequestState object passed to _completion.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_gateway_context tests.sofa.test_gateway_local_json; an AST/inspection check (e.g. `python -c "import ast,pathlib;t=ast.parse(pathlib.Path('src/sofa/gateway.py').read_text());print([n.name for n in ast.walk(t) if isinstance(n,ast.FunctionDef) and n.name=='do_POST'])"` plus a grep for `state[` and `response_started`) confirms Handler.do_POST no longer references a shared state dict or carries envelope+heartbeat+validation inline.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

bridge() defines a nested BaseHTTPRequestHandler subclass, a heartbeat thread closure, an HTTPServer subclass and cleanup, while do_POST additionally does turn-reuse refusal, body/alias validation, tool stripping, streaming setup, delegation to _completion, envelope construction and error capture — and shares a bare string-keyed `state` dict ({'used','charged','error'}) plus an undeclared `self.response_started` attribute across scopes. Extract the HTTP/SSE plumbing into a handler that consumes a small request object and a response event source, and replace the state dict with an explicit per-request object (or drop `state` by having _completion return what bridge needs). This makes the public behaviour (one turn, one charge, one error) visible instead of reconstructed from three writers.
Finding key: gateway-bridge-dopost-lifetime
