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
- type: blocks
  target: sofa-66a86d81c19b04d8066428fff87c7499
- type: blocks
  target: sofa-ywi6kargcbbbs2ok
attachments: []
---

In src/sofa/project.py main: call instance.require_live(repo, allow_unserved) before file (189-203), import-chufu-todo (224-231), and init store reuse (224); skip guard when init creates a new store (created True, 39-47). Add --allow-unserved flag to file and import-chufu-todo parsers (134-175); warning on stderr, write proceeds, exit 0. Report branch stays unguarded (201-215). Error text: absent names repo and host and says run sofa launch in serving checkout; foreign names marker host, no cross-machine path claim; stale names removed PID and that no instance serves repo; live-elsewhere names PID. Default refuse, exit 1, store unchanged. Add acceptance tests to protected tests/sofa/test_instance_guard.py for C1-C6, C9; keep test_project_file.py:16-49 patch-only serving green, test_runner.py:484 serving patch green, test_report.py no-marker report green. Run ruff, mypy, full unfiltered suite.
