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
attachments: []
---

Edit only src/sofa/planning.py:153-168. Keep docstring, signature (item, pool, *, limit=12, cap=1500), and return value byte-identical. Precompute: docs = {id: counts(r)} (already once per row), frequency Counter once, then row_vectors = {id: vector(counts)} and row_norms = {id: norm(v)} once per pool row; target vector and norm once. Score loop computes only sum(dot)/ (target_norm * row_norms[id]). No functools cache, no lru_cache, no module-level dict. Do not edit src/sofa/runner.py or tests/sofa/test_runner.py; test at tests/sofa/test_runner.py:626-639 is protected. Run: python3 -m unittest tests.sofa.test_runner.AccountingTests.test_dedupe_shows_the_model_only_the_closest_candidates; python -m ruff check .; python -m mypy sofa; python -m unittest discover -s tests -p 'test_*.py'.
