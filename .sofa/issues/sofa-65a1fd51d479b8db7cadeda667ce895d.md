---
schema: 1
id: sofa-65a1fd51d479b8db7cadeda667ce895d
title: Run regression guards and full build rule on final head
type: task
created: '2026-12-14T11:57:06Z'
author: sofa
source: null
external_ref: sofa:task:sofa-65a1fd51d479b8db7cadeda667ce895d
links:
- type: parent-child
  target: sofa-uh6rkjyzgdpjawaa
- type: validates
  target: sofa-263f7ad3b1ecaf73711b806c0606e4b0
- type: validates
  target: sofa-7862f8d5aaa8ff7630ffc3cf7168fdb6
- type: blocks
  target: sofa-541da4d1d292a5eb0e978e368d10b5f8
- type: blocks
  target: sofa-nwtp2r3ku2x35r5n
attachments: []
---

Run existing suites tests.sofa.test_delivery_sources, test_implement_sources, test_implement, test_delivery, test_promote, test_runner (C8) and build rule (C9): python -m ruff check .; python -m mypy src/sofa src/ottoman src/diwan; PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'. Fix only defects this change caused; no disable of a check. Zero exit, no new diagnostic.
