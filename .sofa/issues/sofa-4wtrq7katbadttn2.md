---
schema: 1
id: sofa-4wtrq7katbadttn2
title: Abandon or flag a pull request when its task is permanently parked
type: chore
created: '2026-12-14T05:34:44Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Abandon or flag a pull request when its task is permanently parked

## Observed

A task that gives up leaves its pull request open forever. `sofa report` / the forge show **17 open PRs**, and
the **10 older than a day** are all blocked, none in flight:

| PR | age | why it's open |
|---|---|---|
| #64 | 2d | parked: correction limit 4 (check-build failed) |
| #77 | 1d | parked: merge conflict `src/sofa/report.py` |
| #80 | 1d | parked: merge conflict `tests/sofa/test_implement.py` |
| #87 | 1d | **human gate** (review non-convergence, `sofa-e6768c5d`) |
| #92 | 1d | parked: correction limit 4 (check-build failed) |
| #95 | 1d | parked: correction limit 2 (guarded test outside scope) |
| #96 | 1d | parked: correction limit 4 (review rejected) |
| #103 | 1d | **human gate** (review, `sofa-bac9a95`) |
| #104 | 1d | parked: correction limit 4 (check-build failed) |
| #111 | 1d | **human gate** (review, `sofa-b404d1d`) |

(The fresh ones — #114/#122/#126/#127 — are in-flight reviews; #116/#119/#120 are gated/parked today.)

## Expected

Backlog-visible state should match live state:
- when a task **parks permanently** (correction limit exhausted, an unresolvable merge conflict, an operator
  denial) its pull request is **abandoned** — comment the park reason on the PR and close it (or mark it a draft
  and label it stale) — so open PRs are work still moving; and
- the report surfaces parked-PR staleness (how many open PRs belong to parked items, oldest first).

## Gap

Parking frees the task's queue slot but nothing reconciles its PR: the forge accumulates dead PRs, and the count
("17 open, some > a day old") no longer tells the operator what is actually progressing. A re-queue would reopen
the work, so the reset must be reversible (the branch and the park reason are retained).

## Acceptance

- Parking a task with an open PR comments the reason and closes/drafts the PR (reversible on re-queue); a test
  pins it.
- `sofa report` (or the dashboard) shows open PRs by state: in review / gated / parked-abandoned.
