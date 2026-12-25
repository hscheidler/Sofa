---
schema: 1
id: sofa-21df567b53d85a8d8d10dc5bc4bbf86b
title: Install registry, delete strata.yaml, retarget guards
type: task
created: '2026-12-14T19:31:47Z'
author: sofa
source: null
external_ref: sofa:task:sofa-21df567b53d85a8d8d10dc5bc4bbf86b
links:
- type: parent-child
  target: sofa-lhmaqs54yto533sa
- type: blocks
  target: sofa-c854cb5975f9c4c7272d4fc4ec0717e7
- type: blocks
  target: sofa-40ea2d13d5ac5827a0c20bd578bbc5d6
- type: blocks
  target: sofa-0354d6a4a4ef693f293f8d673be1fb71
- type: blocks
  target: sofa-5hnoj5htpyxt2xev
- type: blocks
  target: sofa-3khpwsvic24wwh6p
- type: blocks
  target: sofa-n3ky623tqknfv4t3
- type: blocks
  target: sofa-lz5x4widu25jpmnd
- type: blocks
  target: sofa-4lgq4jxa4xtm35qg
- type: blocks
  target: sofa-2cou2iaxvocs2yus
attachments: []
---

`src/install/install.py:112`: drop `put(config/gateway/strata.yaml)`, add `put(config/models/models.yaml)`.
Delete `config/gateway/strata.yaml`.
`tests/sofa/test_model_timing.py:22-27`: `catalog_aliases()` enumerates registry ids; keep integer `context_tokens` assertion and non-empty guard `:61-63`.
`tests/sofa/test_report_protection.py:87`: expects registry path, not `('gateway','strata.yaml')`.
`tests/install/test_install.py:68,119`: pin registry path instead of catalog path.
Invariant: no source or test reads `config/gateway`.
