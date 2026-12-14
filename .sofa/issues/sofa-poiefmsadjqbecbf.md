---
schema: 1
id: sofa-poiefmsadjqbecbf
title: Advertise and fetch the item sofa/task-* branch consistently in the research
  sandbox
type: chore
created: '2026-12-13T23:48:24Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Advertise and fetch the item's sofa/task-* branch consistently (research sandbox)

## Observed

The research/classification prompt tells the model that the item's branch is available, but the sandbox only
fetches branches named in the item's **text** that already exist as remote refs — so the model is sent after a
ref that is not there.

- `gateway.py:536` injects: *"When the item names its own sofa/task-* branch, that branch is available as
  origin/<branch>: diff it against the revision (git diff origin/<branch>) ..."* — unconditional.
- `runner.py:563` computes what is actually fetched:
  `refs = referenced_branches(checkout, data["title"] + "\n" + data["description"])` — **title and description
  only**, not `metadata`.
- `runner.py:560,578` put the whole `metadata` (including `impl.branch`) into the prompt, so the model reads the
  branch from metadata.
- `research.referenced_branches` (research.py:183) keeps only names that resolve as `refs/remotes/origin/<name>`,
  and `snapshot` (research.py:235) fetches only those.

Live case: `sofa-k5f3cecz7tnmlgzh` (a defect intake item) carries
`impl.branch = sofa/task-sofa-k5f3cecz7tnmlgzh`, which is absent on the forge. Its `internal-defect.classify`
step ran `git rev-parse origin/sofa/task-sofa-k5f3cecz7tnmlgzh`, hit a fatal, and opened a human gate asking
*"Does origin/sofa/task-... add mirror refusal at :524 and pair-order test? Checkout lacks both."* — a question the
checker answers (the ref is absent), not a person. A separate retrospective reports the same: *"Runner said diff
origin/task-* but no remote ref exists; metadata points to a worktree directory that is gone."*

## Expected

The branch the prompt says is available is the branch the sandbox actually fetched:
- the set of branches considered is the item **as given to the model** (text *and* `metadata`, i.e. the
  `impl.branch` the item carries), not text alone; and
- the prompt is truthful about availability — a branch that is not a fetched remote ref is described as
  possibly-absent, with an instruction to verify (`git rev-parse --verify origin/<branch>`).

## Gap

A pre-inference branch reference the model cannot satisfy costs a spurious human gate (and a re-ask), because the
prompt over-promises and the fetch ignores the branch the item carries.

## Acceptance

- `referenced_branches` (or its caller) considers the `impl.branch` the item carries, so a carried branch that
  exists on origin is fetched into the sandbox.
- The research prompt does not promise availability for a ref that may be absent; a test pins the wording or the
  fetch/announce agreement.
- A defect item whose `impl.branch` is not on origin no longer induces a "does origin/<branch> add X?" gate.
