---
schema: 1
id: sofa-3bm3y4vv4pjzwvv5
title: 'Separate item: widen the pinned usage-line contract in…'
type: chore
created: '2026-12-13T12:39:40Z'
author: sofa
source: null
external_ref: sofa:review-finding:22ad5a9c402a92c926954b7725b45761c42bfecdc0d6e6dc8f765c6f5c283c00
links:
- type: discovered-from
  target: sofa-c4ac06ed564bec1c620639480d712828
- type: blocks
  target: sofa-zlf6isqmssqpsh2b
attachments: []
---

Independently found by the review of sofa-c4ac06ed564bec1c620639480d712828 (pull request #96) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: tests/sofa/test_dashboard.py:test_sofa_dashboard_cli_help_contract (pre-existing pin) surfacing at src/sofa/project.py main() add_subparsers metavar '{init,import-chufu-todo,file,report,dashboard,launch,shutdown,status,gateway}' (unchanged by this diff)
scenario: An operator runs `sofa --help` or reads a usage line to learn which subcommands exist, after `list` was registered.
expected: Every registered subcommand, including the new `list`, appears in the usage metavar choice set.
observed: The metavar still ends at `gateway` without `list`. The implementer deviated from the plan touchpoint ('add list to metavar src/sofa/project.py:136-137') because the pre-existing dashboard CLI help contract pins the literal '{...,gateway}' prefix, which appending ',list}' would break, and that pinned guard is not the implementing agent's to edit. The change therefore did the only compliant thing; the pin itself cannot admit any new subcommand, which is what leaves the usage braces stale.
evidence: Diff of src/sofa/project.py: metavar byte-unchanged with an implementer comment citing tests/sofa/test_dashboard.py:test_sofa_dashboard_cli_help_contract; verify-done flags the deviation for review. C1 passes because it asserts `sofa list --help`, not the parent usage line; no done criterion covers the parent metavar. Discovery is preserved regardless: argparse still lists `list` in the parent help's subcommand section and in invalid-choice error text.
suggested fix: Separate item: widen the pinned usage-line contract in tests/sofa/test_dashboard.py to admit 'list', then append 'list' to the add_subparsers metavar in src/sofa/project.py. Never edit the pinned guard inside a feature PR. Does not hold this PR: cosmetic only, all executable criteria pass.
