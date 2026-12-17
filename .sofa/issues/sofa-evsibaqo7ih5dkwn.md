---
schema: 1
id: sofa-evsibaqo7ih5dkwn
title: 'Add ''# abandon before the store update: a park must not persist with the
  pull…'
type: chore
created: '2026-12-17T01:18:07Z'
author: sofa
source: null
external_ref: sofa:review-finding:3c4f1f78b9b2fa0f7420007731d19c97ddff90e37eee7a4627a15a3eb96b17f7
links:
- type: discovered-from
  target: sofa-b29d063f9034f923f065772ad7857eec
attachments: []
---

Independently found by the review of sofa-b29d063f9034f923f065772ad7857eec (pull request #313) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/implement.py Worker.project parked branch (hunk @@ -2367,6 +2373,7 @@), src/sofa/promote.py Promoter.project_validate parked branch (hunk @@ -1365,6 +1365,7 @@), and the pop line in abandon_pull_request
scenario: A maintainer tidies the park branches or abandon_pull_request: nothing at the added lines says that self.abandon_pull_request(task, m) must run before the later store update (a park must never persist with the pull request still open — pinned by guard c4), nor that impl.pop("pr_reconcile", None) must stay unconditional and ahead of the early returns (an already-abandoned parked task must still lose a stale marker), and the method docstring documents comment-before-close and marker-after-success but not the pop.
expected: Both ordering constraints visible where they can be broken: a one-line comment at each abandon call site and a clause about the pr_reconcile pop in the abandon_pull_request docstring.
observed: Each call site adds exactly one uncommented line; the constraints live only in the guard failure messages and the c4 criterion; the pop sits before if pr.get("abandoned"): return with no comment explaining why it must stay there.
evidence: The supplied diff hunks: the single added line self.abandon_pull_request(task, m) in each parked branch with no adjacent comment, and the diff-ordered pop preceding the abandoned early return; guards c4/c5 prove the behavior but the code text alone does not reveal the constraint.
suggested fix: Add '# abandon before the store update: a park must not persist with the pull request still open' at both call sites, and extend the abandon_pull_request docstring: 'Any stale impl.pr_reconcile marker is dropped here, unconditionally and before the early returns, so even an already-abandoned park clears it.'
