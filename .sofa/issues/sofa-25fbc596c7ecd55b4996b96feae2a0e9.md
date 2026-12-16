---
schema: 1
id: sofa-25fbc596c7ecd55b4996b96feae2a0e9
title: Name non-string expires in reconcile sweep and pin caller paths
type: task
created: '2026-12-16T19:53:13Z'
author: sofa
source: null
external_ref: sofa:task:sofa-25fbc596c7ecd55b4996b96feae2a0e9
links:
- type: parent-child
  target: sofa-rwytkzpzqnxtteaj
- type: validates
  target: sofa-e37a5dd317bed10d0d7ae4eeea4c3cf6
- type: validates
  target: sofa-6ffade3df9790a9ef2b6247bdffd7dc9
- type: validates
  target: sofa-90032cfe003a55c30a62cb05a232934f
- type: blocks
  target: sofa-7cf71189aed0b3a916da0c3075e9272c
attachments: []
---

In reconcile memory sweep (src/ottoman/store.py:525-548) call _expires_value(front); on IssueError append 'memory/<name> has a non-string expires value' (shape of the non-list links entry :540) and continue. Returns list[str] unchanged. Tests: tests/ottoman/test_store.py MemoryExpiresTests.test_reconcile_names_non_string_expires over bad.md (unquoted date) plus well-formed note: one problem names memory/bad.md, none names the good note (C2). tests/sofa/test_storage.py MemoryTests: new test writing unquoted-date note via Path write, assert Store.memory_keys() and Store.memory_linked() return results without raising (C5). Then run ruff, mypy, full unittest discover; all exit 0, no new diagnostic, placeholder-caused guard failures gone (C6).
