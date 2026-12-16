---
schema: 1
id: sofa-ds4pffaghqs23d3h
title: Add a guard case that builds the crash-mid-repair shape (decision superseded,…
type: chore
created: '2026-12-16T15:05:27Z'
author: sofa
source: null
external_ref: sofa:review-finding:45a172429ca8158d6dc6c9c32c2eddd1179cb89bfba4a5a83012a42698df798a
links:
- type: discovered-from
  target: sofa-ca3aeca83227b1655c6df5fdc20da9ae
- type: blocks
  target: sofa-z2ly5j77ouycfx2l
attachments: []
---

Independently found by the review of sofa-ca3aeca83227b1655c6df5fdc20da9ae (pull request #275) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py, tick replay branch `elif d.get("state") != "waiting": results.append(decide(...))` - present and unchanged at base eeb6eee
scenario: A crash between the writes of a tick repair leaves a partial unwind (terminal decision state written, native gate still open, sofa:waiting label present); recovery depends on the next tick replaying the terminal state through decide to close the gate and drop the label.
expected: The replay path is pinned by a guard case, so the crash-recovery convergence the new tick repairs rely on is established evidence rather than a code comment.
observed: No collected case pins decide replaying a terminal state against an open gate: the closest inventory entry, test_terminal_decision_with_open_gate_is_repaired_on_close, pins Store.close, not decide, and no new case or mutation proof covers the replay branch.
evidence: Static read of head tick; the full test-inventory listing at revision 604a636c; the branch preimage in the diff's base lines shows the replay branch shipped at base. Static reasoning; not executed.
suggested fix: Add a guard case that builds the crash-mid-repair shape (decision superseded, gate open, label present) and asserts the next tick's replay closes the gate and removes the label, pinning the convergence path. Pre-existing branch; file separately, not part of this pull request.
