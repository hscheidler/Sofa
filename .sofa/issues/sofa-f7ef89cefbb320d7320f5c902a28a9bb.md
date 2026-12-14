---
schema: 1
id: sofa-f7ef89cefbb320d7320f5c902a28a9bb
title: Guard mutating operator commands against non-live checkout
type: task
created: '2026-12-13T09:39:34Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f7ef89cefbb320d7320f5c902a28a9bb
links:
- type: parent-child
  target: sofa-epq2wvcu5yjrrpjl
- type: validates
  target: sofa-a6f255dbdea1f21d1ff2ee54827e1572
- type: validates
  target: sofa-604f8c7d2653eef6542ebc2761bdf737
- type: validates
  target: sofa-f0c985ce3d60d71caa3388e2e1dad7b8
- type: validates
  target: sofa-2550db931ac8bca340f4da24afed3749
- type: validates
  target: sofa-3bdfa0040ad269898ab0f03ab69f5814
- type: validates
  target: sofa-dea00280b26e97d28ab6f75f3b546c9c
- type: validates
  target: sofa-635c412947049a13efda6aefd0b5317d
- type: validates
  target: sofa-7c7755c725b69bffa29fb91d00162567
- type: validates
  target: sofa-534d02d0b4223a66fc0e98d724ce3e7d
- type: validates
  target: sofa-8715ce56bcdcaac24f08cc2bd7a8bd64
- type: validates
  target: sofa-69e8175ea44263007dc91d770a13aded
- type: validates
  target: sofa-1228d3ca86d8ad4ab5aed4a87c8ee8c2
- type: blocks
  target: sofa-66a86d81c19b04d8066428fff87c7499
- type: blocks
  target: sofa-ywi6kargcbbbs2ok
attachments: []
---

In src/sofa/project.py main: call instance.require_live(repo, allow_unserved) before file (189-203), import-chufu-todo (224-231), and init store reuse (224); skip guard when init creates a new store (created True, 39-47). Add --allow-unserved flag to file and import-chufu-todo parsers (134-175); warning on stderr, write proceeds, exit 0. Report branch stays unguarded (201-215). Error text: absent names repo and host and says run sofa launch in serving checkout; foreign names marker host, no cross-machine path claim; stale names removed PID and that no instance serves repo; live-elsewhere names PID. Default refuse, exit 1, store unchanged. Add acceptance tests to protected tests/sofa/test_instance_guard.py for C1-C6, C9; keep test_project_file.py:16-49 patch-only serving green, test_runner.py:484 serving patch green, test_report.py no-marker report green. Run ruff, mypy, full unfiltered suite.
