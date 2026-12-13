---
schema: 1
id: sofa-9fe03bf518bcd2cab7ee5431cea6cc28
title: 'Channel adapters: CLI and stdlib web'
type: task
created: '2026-12-12T18:54:33Z'
author: sofa
source: null
external_ref: sofa:task:sofa-9fe03bf518bcd2cab7ee5431cea6cc28
links:
- type: parent-child
  target: sofa-xh34uzyjkjjo2isn
- type: validates
  target: sofa-5cae932fabf4bf57739abd6278259cf8
- type: blocks
  target: sofa-8e6e8b76b64e31f5df494cad387b945b
- type: blocks
  target: sofa-y2owzqeq55oaabd3
attachments: []
---

Add `src/sofa/inbox.py` with `Channel` protocol `render(rows)` / `answer(gate, action, answer, actor)`. Add `sofa inbox [--project PATH]... [--operator NAME]` and `sofa inbox answer ...` to `src/sofa/decisions.py:298-313`, printed with `encode` (`src/sofa/decisions.py:318`). Add one stdlib `http.server` page rendering the same rows, POST calling the same `answer`, following `src/sofa/gateway.py:321` handler pattern; no channel-local state. Chat adapter slots behind the protocol only; invent no transport. CLI and web render must produce identical rows and decisive fields for one store.
