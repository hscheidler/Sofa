---
schema: 1
id: sofa-rfxyvlcsb6upreha
title: Two edit-application paths share the preimage contract, but only one refuses
  secrets
type: chore
created: '2026-12-21T07:02:11Z'
author: sofa
source: null
external_ref: sofa:quality-review:0fc8a9f36256073afc91315963d73f21
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/implement.py:_validate_edit_preimages
Observed: A single edit contract has two implementations with different refusals; the credential scan is attached to one of them, so secret material can reach the repository through the other, and path-safety fixes must be applied to four separate predicates.
Expected: One edit primitive that validates preimages, refuses unsafe paths and refuses secret material, used by every writer (implement edits, guard mutations, conflict resolution, delivery.commit_edits), so no path into the repository can skip the gate.
Evidence: Recorded high-confidence duplication: apply_edits refuses overwrite via need(out[path] == new, ...) while _validate_edit_preimages raises ValueError("edit would overwrite existing file: " + path); both count with files[path].count(old) and replace with .replace(old, new, 1); "plus the SECRET check existing only in apply_edits" (duplicated-code observation). delivery.commit_edits runs its own secret regex (gh[pousr]_[A-Za-z0-9]{16,}, [0-9a-f]{64}) as a third, independent variant.
Suggested change: Extract a single apply_edits primitive (preimage validation + safe_path + SECRET scan) and have _validate_edit_preimages, guard mutation handling and commit_edits delegate to it; delete the duplicate path-safety predicates in favour of safe_path.
Impact: high · Effort: m · Confidence: medium
Check/sensor: A parameterised test that drives a `gh[pousr]_[A-Za-z0-9]{16,}` blob and a '-----BEGIN ... PRIVATE KEY-----' blob through each edit entry point and asserts Refused, plus equivalent cases for '../x' and '.git/config' (python -m unittest tests.sofa.test_delivery -v and the implement edit tests).
Affected paths: src/sofa/implement.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

apply_edits and _validate_edit_preimages each implement the same edit semantics (empty `old` creates a file, refusal to overwrite a differing file, occurrence counting, single replacement) and the secret refusal exists only in apply_edits. Any caller or refactor that routes an edit through the preimage validator commits a credential-bearing blob into the worktree and the git history without a refusal. The same duplication affects path safety, which is re-expressed in safe_path, citation_paths, mutation_occurs and _validate_noop_block, so a hardening applied in one place is not inherited by the others.
Finding key: edit-paths-secret-scan-gap
