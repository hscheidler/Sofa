---
schema: 1
id: sofa-3ad56g6frheiodjr
title: Include full cited source bodies in model step packets
type: chore
created: '2026-12-17T07:55:06Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-k4nhlqzykaayiquv
attachments: []
---

Retrospective evidence (last 24h, 2222 structured retrospectives): missing context/execution is the most common missing input; roughly 35% mention missing files or absent source, and ~37% mention no shell/no repo access. Reviewers and verifiers repeatedly receive only diff hunks and must trust recorded proofs or infer unseen bodies (recent examples: missing model_pools.py signatures, missing delivery_conformance body, missing test_launch_reconcile body, missing config/process/process.sofa.yaml).

Change: in the model packets for implement, protect-tests, verify-done, verify-quality, adversarial-review, risk-audit, referee and merge-conflict, include the full current source body for cited/touched files (bounded size with an explicit omitted-file list) or clearly label files as diff-only. Keep existing citation-gap reporting truthful.

Acceptance: a cited existing file is either included in full or explicitly named as omitted/diff-only; packet stays bounded; existing context tests remain green; review/verify prompts no longer require guessing absent file bodies.
