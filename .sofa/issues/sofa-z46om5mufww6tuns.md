---
schema: 1
id: sofa-z46om5mufww6tuns
title: A review finding that the new path was never exercised is graded minor and
  accepted
type: chore
created: '2026-12-14T19:31:48Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-eo34relusnss52vi
attachments: []
---

# A review finding that the new path was never exercised is graded minor and accepted

## Observed

The `sofa list` command shipped broken (`AttributeError: 'Namespace' object has no attribute 'project'` and
`sofa list .` = argparse error). It was introduced by the defect item `sofa-d1bab6d1cc03bbf32d3f1809176d8d6e`
("Make the usage metavar truthful for every registered subcommand"), whose prompt told the model to "add a
minimal `list` subparser ... no arguments beyond what the listing needs" - but `main()` reads `args.project` for
every project-scoped action, so a list subparser with no arguments cannot work.

The system had the signal and discarded it:

- The task's only criteria were `C1` (`unittest tests.sofa.test_project_usage_metavar...`) and `C5`
  (`sofa --help | grep ...`), i.e. the usage *text*. No criterion executed the command, so `verify-done` (which
  runs exactly the declared criteria) passed by construction.
- The adversarial review returned **LGTM on all 8 perspectives, decision `accept`, 0 open findings**, but left
  four `minor` findings on `src/sofa/project.py:294-300` (the `list` dispatch body), including "First real use of
  `sofa list`: every executed check in this round exer[cises the metavar, not the command]".

So a review finding whose content is *"this change was never exercised by any check"* is graded minor and
accepted.

## Expected

- A finding that the change's own coverage gap means it was never executed is **blocking**: nobody verified the
  new code path, which is precisely the top tenet ("verification without consequences is pointless").
- A change to a caller-visible surface carries a criterion that **executes that surface** - "the usage line names
  every subcommand" must be paired with "every named subcommand still runs".

## Acceptance

- `promote.decide`/severity policy treats a coverage-gap finding (no executed check reaches the new path) as
  non-minor so it forces rework, not accept.
- `define-done`/`plan-tasks` for a change that adds/edits a CLI subcommand includes an executable criterion that
  runs it. Guard: a fixture task that adds a subcommand without such a criterion is refused or flagged.
