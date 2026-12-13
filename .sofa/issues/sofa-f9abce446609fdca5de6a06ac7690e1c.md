---
schema: 1
id: sofa-f9abce446609fdca5de6a06ac7690e1c
title: Memoize shortlist per-row vectors and norms in planning.shortlist
type: task
created: '2026-12-12T20:15:09Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f9abce446609fdca5de6a06ac7690e1c
links:
- type: parent-child
  target: sofa-m4k35r65l67oal7y
- type: validates
  target: sofa-b5fdff273834a90128ab261b6a8f1f29
- type: validates
  target: sofa-5c93ea916f157fc98a7d53309284785d
- type: validates
  target: sofa-5f97d5ce63ee1f1a35d8fc64e2150a2b
- type: validates
  target: sofa-0e89144c43a226dca7a52253d789ce16
- type: validates
  target: sofa-bc7b8ab2cc91dd5907bed448b5c8c763
- type: validates
  target: sofa-84f3082c0c97f3355bdc0b4ce5f5636e
attachments: []
---

Edit only src/sofa/planning.py:153-168. Keep docstring, signature (item, pool, *, limit=12, cap=1500), and return value byte-identical. Precompute: docs = {id: counts(r)} (already once per row), frequency Counter once, then row_vectors = {id: vector(counts)} and row_norms = {id: norm(v)} once per pool row; target vector and norm once. Score loop computes only sum(dot)/ (target_norm * row_norms[id]). No functools cache, no lru_cache, no module-level dict. Do not edit src/sofa/runner.py or tests/sofa/test_runner.py; test at tests/sofa/test_runner.py:626-639 is protected. Run: python3 -m unittest tests.sofa.test_runner.AccountingTests.test_dedupe_shows_the_model_only_the_closest_candidates; python -m ruff check .; python -m mypy sofa; python -m unittest discover -s tests -p 'test_*.py'.
