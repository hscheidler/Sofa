---
schema: 1
id: sofa-35qvdp5g6jhstv53
title: Record a review-filed item revision anchor as the reviewed pull request, not
  the repo HEAD
type: chore
created: '2026-12-13T19:17:35Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-es7nr4pzlnu5fqd4
attachments: []
---

# Record a review-filed item's revision anchor as the reviewed pull request, not the repo HEAD

When a review files a `pre-existing-unrelated` finding as separate work (`Promoter.file_followup`,
src/sofa/promote.py:257-294), it records `metadata.sofa.source.revision = self.git(self.repo, "rev-parse",
"HEAD^{commit}")` — the **project checkout's HEAD** at filing time, which is not the revision the finding was
observed at. By the time a planning step classifies the item, that recorded revision predates the cited code, so
the read-only research snapshot cannot see it and the classifier opens a "supply the missing classification
evidence" gate no model can answer.

Observed (three items in one session, all from reviews of merged PRs):
- `sofa-3rtec36mp36fqzgp` — source.revision `e76264a4`; cites `tests/sofa/test_project_config_pair_guard.py`,
  which does **not** exist at `e76264a4` (`git cat-file -e e76264a4:tests/...` fails) but does exist on main
  (added by `00639fb`, PR #99). The classifier reported the file "absent in checkout".
- `sofa-ignyxymwnsxatktf` — classifier reported `test_profile.py:650 ModelInventoryUrlGuardTests` absent; it is
  present on main.
- `sofa-2xsdg4orugader5w` — classifier reported the dashboard `_NETWORK` regex deleted; it is present, and PR
  #101 merged.

Retro evidence: *"recorded PR base commit in item evidence, not repo HEAD"* · *"TMPDIR pre-created and a
checkout of the item revision after #101"*.

Fix: record the reviewed revision as the item's anchor (the pull request's base commit) instead of the project
checkout's HEAD, so the classifier's snapshot contains every file the finding's `location` names. This pairs
with the companion rule that a `pre-existing-unrelated` finding must exist at the base revision — a finding
whose location is only on the pull request head is introduced code and stays in the pull request, not filed.

Acceptance:
- A review-filed item's recorded revision is the reviewed base commit, not the project checkout's HEAD at
  filing time.
- The research snapshot at that recorded revision contains every file the finding's `location` names.
- The classification evidence gate no longer fires because a cited file is "absent in checkout".
