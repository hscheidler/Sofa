---
schema: 1
id: sofa-jjgrdbhbtvr2pksh
title: 'File a separate cleanup item: extract a bundle helper in…'
type: chore
created: '2026-12-14T08:58:30Z'
author: sofa
source: null
external_ref: sofa:review-finding:5725b5777cc1581f42730e7d431b06a6685b65529bde5a8307eab52d6ba3c49f
links:
- type: discovered-from
  target: sofa-477f8de0d1ecf89b0882dc858a56b24e
- type: blocks
  target: sofa-fe5742kbwp4gplbl
attachments: []
---

Independently found by the review of sofa-477f8de0d1ecf89b0882dc858a56b24e (pull request #136) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: tests/sofa/test_runner.py - bundle construction in test classes (pre-existing pattern; new ScopeCheckVocabularyGuard at ~:1627-1693 adds three instances)
scenario: A maintainer reads ScopeCheckVocabularyGuard or adds another step's bundle case and must scan three near-identical 7-line bundle_for_step invocations (load_profile, _planning_settings(131072), resource-lambda pinned loader) to find the arguments that differ (process/step).
expected: The bundle setup shared by a class's cases is stated once (a local helper or setUp taking process/step), so each test body shows only what differs.
observed: Three copy-shaped invocations repeat the identical setup and differ only in process/step. The call shape follows the file's established convention (preceding ScopeCheckBundleGuard), so the pattern is already on main and this change adds consistent instances rather than causing the cost; extraction is separate work, not a requirement of this pull request.
evidence: Diff hunk @@ +1624,70: the three test methods each build the bundle inline with the same 7-line argument block.
suggested fix: File a separate cleanup item: extract a bundle helper in tests/sofa/test_runner.py (e.g. _bundle(process, step) wrapping the identical settings/versions/loader arguments) and rewrite the class's - then sibling classes' - calls to one line each. Not required for this pull request.
