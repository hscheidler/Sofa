---
schema: 1
id: sofa-h76tcd3uaq23fte3
title: 'Filed as its own item: define recovery for a tree directory with no git link
  —…'
type: chore
created: '2026-12-14T14:04:08Z'
author: sofa
source: null
external_ref: sofa:review-finding:1d2ebfdf24e449a4398cd921b3cbad8682911a66f5e64b9f5e1e5ecabd7f1e67
links:
- type: discovered-from
  target: sofa-e796460b9adb1da65eb9f47211cc2bc2
- type: blocks
  target: sofa-ucdxhd3cwalromkx
attachments: []
---

Independently found by the review of sofa-e796460b9adb1da65eb9f47211cc2bc2 (pull request #80) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py ensure_worktree/relink_worktree (stranding case: tree directory exists, worktree_ok false, no .git link file)
scenario: A task worktree directory exists but carries no .git link file (deleted, or the path is a file): worktree_ok is false, relink_worktree refuses with 'worktree has no git link', and the recreate branch never runs because tree.exists() is true — no coded path recovers the task.
expected: A broken worktree is either re-linked (admin dir missing, .git file intact — the case this change fixes and tests) or safely recreated (directory unusable), leaving the task actionable either way.
observed: Head covers only the external-prune shape; every other broken-tree shape strands with a refusal. This predates the change: at base, ensure_worktree skipped creation for an existing tree and the first git call failed ('not a git repository'), so the strand exists on main; head only improves the message and adds the pruned-admin recovery.
evidence: Head diff ensure_worktree/relink_worktree; WorktreeRelinkTests covers only the pruned-admin-dir case; the base ensure_worktree had no worktree_ok gate.
suggested fix: Filed as its own item: define recovery for a tree directory with no git link — move the directory aside and recreate the worktree, recording that uncommitted edits could not be preserved, or keep the refusal and add the manual cleanup step to the runbook; never auto-delete silently.
