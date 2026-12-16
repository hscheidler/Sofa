---
schema: 1
id: sofa-83d3bfedf2194c212c72ab3c8d8fc84e
title: Record the proven head in every guard proof record
type: task
created: '2026-12-16T01:18:02Z'
author: sofa
source: null
external_ref: sofa:task:sofa-83d3bfedf2194c212c72ab3c8d8fc84e
links:
- type: discovered-from
  target: sofa-6l2hmw5eg7nrp7vo
- type: validates
  target: sofa-64f724acd90f9a4cf12216a10d45e0e6
- type: validates
  target: sofa-eefde15211ac11b0208ee7332201112b
attachments: []
---

Carry the proven revision in each guard proof record. Today prove_guard returns dict(criterion, case, path, proof, detail) with no head (src/sofa/implement.py:897-940), even though prove_guards already computes tree_head() for the carry key (src/sofa/implement.py:844-847, 849-866). Add the head to every pass/weak/fail record at the point prove_guards appends it, and pass the same records unchanged through impl['guard_proofs'] (src/sofa/implement.py:1259) and the review context (src/sofa/promote.py:147). Do not add a git call to the rejected stale-old path: keep the all-rejected pass git-inert as tests/sofa/test_implement.py:236-256 pins. Done criterion: a fault-shaped test constructs a pass proof and asserts the recorded head equals the tree HEAD, and the stale-rejected case still records no head and touches no git state.
