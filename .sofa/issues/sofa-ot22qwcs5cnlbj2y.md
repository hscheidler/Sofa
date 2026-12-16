---
schema: 1
id: sofa-ot22qwcs5cnlbj2y
title: Add a case (existing guard file or new) asserting stamp_bytes(s) == s.encode()…
type: chore
created: '2026-12-14T16:13:14Z'
author: sofa
source: null
external_ref: sofa:review-finding:644396d1479c0b0d36087f4203c592fc9345c510c240a11b4d1b7e41ae5d27ef
links:
- type: discovered-from
  target: sofa-23682e9072aa6f06296eadf66e4e717c
- type: blocks
  target: sofa-lx2qb6xpuk4bwkbj
attachments: []
---

Independently found by the review of sofa-23682e9072aa6f06296eadf66e4e717c (pull request #148) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_planner.py - bindings() stamp computation (digest(stamp_bytes(encode([template, op, versions]))), stamp_bytes body near :40); uncovered link is stamp_bytes' body, at base entirely unpinned by tests
scenario: A future edit changes the stamp bytes while keeping the guarded AST shape: stamp_bytes returns a differently encoded or prefixed payload, or the digest call moves out of the return expression.
expected: A test or executed check establishes the stamp VALUE: bindings().stamp equals digest(encode([template, op, versions]).encode()) on real inputs, and stamp_bytes(s) equals s.encode(), so byte-identity is enforced by execution and not only by source shape.
observed: No test or executed check computes the stamp value. tests/sofa/test_bindings_stamp_guard.py is purely structural: it pins the digest argument chain ending in a List of exactly [template, op, versions], the digest call at return position 5, positions, and the two [:5] call-site unpacks. Its supplied mutation proofs cover list-input drift and position reorder; nothing exercises digest or stamp_bytes. Criterion C2's executable check (compare digest before/after on same inputs) was not run; byte-identity rests on reading stamp_bytes (= payload.encode()) plus the structural guard.
evidence: Read tests/sofa/test_bindings_stamp_guard.py in full: every assertion is AST-structural (digest_calls, arg chain, positions, call sites); no assertion calls digest or stamp_bytes; guard_proofs mutate only the encode list (C2) and return order (C6). Baseline 689 had no stamp test at all, so this change added the first stamp pinning and narrowed the gap without closing it - the residual gap exists on main and is not caused by this change.
suggested fix: Add a case (existing guard file or new) asserting stamp_bytes(s) == s.encode() for a sample string and, for a representative fixture or a directly constructed Bindings, that the returned stamp equals digest(encode([template, op, versions]).encode()). When touching the guard, loosen the argument-chain assertion to accept digest applied directly to encode([...]).encode() or via any single-argument-call chain ending in that List, so a benign inlining of stamp_bytes does not false-fail the guard.
