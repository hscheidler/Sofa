---
schema: 1
id: sofa-b1da9cbeccfdfb86dc3263e80bc5ecf9
title: Build and full suite green
type: task
created: '2026-12-15T01:39:55Z'
author: sofa
source: null
external_ref: sofa:task:sofa-b1da9cbeccfdfb86dc3263e80bc5ecf9
links:
- type: parent-child
  target: sofa-4qlrvoyacfytirqh
- type: validates
  target: sofa-1f37144c117aa6b126699b85aeb17711
- type: blocks
  target: sofa-390a1de79aaf2434f891b2afa41197f0
- type: blocks
  target: sofa-848a045f9a3382a827f76087bb6fe0c1
- type: blocks
  target: sofa-cc7f5c4a9fa09c447466b816bcfdc39d
- type: blocks
  target: sofa-d7da11af0d08728e92eec9730463221d
- type: blocks
  target: sofa-05d1863951d295581e8fb5a8b189a15b
- type: blocks
  target: sofa-g6t5amhoqdgdi2cg
attachments: []
---

Run python -m ruff check . ; python -m mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'. All exit 0, full suite green, no new diagnostic.
