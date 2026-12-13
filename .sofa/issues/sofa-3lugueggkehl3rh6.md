---
schema: 1
id: sofa-3lugueggkehl3rh6
title: Verify a pre-existing-unrelated review finding exists at the base revision
  before filing it
type: chore
created: '2026-12-13T15:50:01Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Do not file a review follow-up for code that does not exist at the base revision

During a review, a finding the reviewer marks `pre-existing-unrelated` is filed as its own intake item
(`Promoter.file_followup`, src/sofa/promote.py:257-294) so it is not fixed in this pull request. Nothing verifies
that the finding's cited `location` actually exists at the pull request's **base** revision, so a model that
mis-attributes the pull request's *own new* code as pre-existing creates an item about code that is not in the
tree.

Observed: `sofa-uzrkkg2chqtxn7h4` ("expose a single documented project accessor on Store") and
`sofa-nk2gmhtqflw5ee2l` ("extract the approve/deny consequence text") were both filed from the review of PR #64
("Inbox aggregation, ordering and cross-project"). Their locations (`decisions.py` `inbox_all` /
`_inbox_choices`) do not exist on `main`: `git grep --all` finds no such symbol, the inbox commits are not
ancestors of `HEAD`, and PR #64 is still **open and unmerged**. The finding targets PR #64's own new code, so it
belongs in that PR's review, not separate intake. Both items were closed as superseded this session.

Fix: before filing a `pre-existing-unrelated` follow-up, verify the finding's cited location against the base
revision (the file exists there and the cited code is present, e.g. a symbol/line probe). A finding whose
location is absent at base is treated as **introduced** (in scope) — it stays in the pull request's rework
instead of becoming a separate item against code that is not on main. Name the base revision and the probe in the
review log so the decision is auditable.

Acceptance:
- A finding whose cited location does not exist at the base revision is not filed as a separate intake item.
- A genuinely pre-existing finding (location present at base) is still filed, unchanged.
- The review records the base revision and the probe result for each finding.

Note: verify against the base revision, not the pull request head — the head legitimately contains the change's
own new code, which is exactly the case that must stay in scope.
