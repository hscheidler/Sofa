---
schema: 1
id: sofa-rxvstx26aiyerqeg
title: separate-defects escalates "open X and inspect" to the human gate
type: chore
created: '2026-12-14T11:53:11Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# separate-defects escalates "open X and inspect" to the human gate

## Observed

`internal-intake.separate-defects` is a classifier step (research tools available: `src/sofa/research.py`
CLASSIFIERS). Three times this period it opened a human gate whose question is a code inspection it could do
itself, instead of doing it and recording the decision:

- `sofa-pfsqe7pdfghz6x7o`: "Fetch sofa/task branch for sofa-b404d1d… (or a20ad68a) and diff against aecacf4,
  then inspect prove_guards at src/sofa/implement.py:684-708…"
- `sofa-zgc4tvzorx2lp5sc`: "Open src/sofa/implement.py:756-775 and :909-911, then read the stored
  impl.test_inventory of task sofa-9b3a28c… and count entries starting unittest.loader._FailedTest."
- `sofa-sqsy2kyhtnogbmmo`: "Open src/sofa/implement.py:756-776 and src/sofa/implement.py:1193-1204, then decide
  whether the item is stale before any fix."

Each one blocks a review-filed follow-up on a task an operator has to transcribe an inspection for, then the
step resumes with that answer. The operator did the counts the step asked for by hand
(test_inventory: 163 entries, 54 `_FailedTest`, via the store).

## Expected

The router performs the inspection it names — it has the tools — and records the routing decision. It should
escalate only a genuine scope question a person must settle (e.g. whether a filed follow-up belongs to the
current pull request's scope, which the skill text says is the decision), never "go read these lines".

## Acceptance

A separate-defects run whose inputs already let it inspect the cited code routes the item without a human gate;
a test drives a fixture where the mentioned lines are present and asserts `separate-defects` returns a routing
decision rather than `clarification-needed`.
