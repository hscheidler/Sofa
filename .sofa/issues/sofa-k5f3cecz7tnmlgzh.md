---
schema: 1
id: sofa-k5f3cecz7tnmlgzh
title: 'File as its own work item: hoist the ledger/operator-binding pair precondition…'
type: chore
created: '2026-12-13T12:36:09Z'
author: sofa
source: null
external_ref: sofa:review-finding:956ebe54bf8a28df30a1af4d0c5631065d561d3760348bb0dc0e10e1eff87e14
links:
- type: discovered-from
  target: sofa-8934a248302a346d737a656dfd5b4eea
- type: blocks
  target: sofa-clnt5s3qzd7izhmk
attachments: []
---

Independently found by the review of sofa-8934a248302a346d737a656dfd5b4eea (pull request #99) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/project_config.py, initialize_config — prompt loop ahead of the ledger block, refusals at :517 and :524; tests/sofa/test_project_config_pair_guard.py
scenario: Operator runs sofa init against an already-mismatched state (binding without ledger on main; ledger without binding additionally after this change). The CLI walks them through the entire model/base/owner/timeout/budget/confirm interview, then raises the refusal and discards every answer.
expected: Pair-state preconditions (ledger presence vs operator.json presence) are checked before operator input is collected, so a refused init costs one command instead of a full answered interview.
observed: Prompts run first: the sibling-refusal sensor records carried defaults in seen_prompts before the prior ValueError fires, and the answered soft/hard values feed Ledger.create, so prompts necessarily precede both refusal sites. The new mirror refusal inherits the same ordering; the diff changes no ordering (c8) but extends the prompt-then-refuse experience to one more state.
evidence: tests/sofa/test_project_config_pair_guard.py test_existing_refusal_text_and_carried_pair_are_pinned asserts seen_prompts defaults on a refusal path (executed green in the 595/595 suite); diff hunk shows the answered pair consumed inside the if-body at :515-516; prior refusal text pinned by guard proof c4.
suggested fix: File as its own work item: hoist the ledger/operator-binding pair precondition checks above the interactive prompt loop in initialize_config (e.g. verify pair consistency right after reading the existing operator.json) so refusals short-circuit before answers are collected; keep both refusal texts exactly as pinned and keep the refusal before any write_json.
