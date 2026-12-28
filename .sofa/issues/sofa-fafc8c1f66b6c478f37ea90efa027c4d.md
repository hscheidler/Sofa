---
schema: 1
id: sofa-fafc8c1f66b6c478f37ea90efa027c4d
title: Add keyword-only collaborators seam to dispatch and validate_step
type: task
created: '2026-12-20T06:52:34Z'
author: sofa
source: null
external_ref: sofa:task:sofa-fafc8c1f66b6c478f37ea90efa027c4d
links:
- type: parent-child
  target: sofa-lnrevn3caygpa3on
- type: blocks
  target: sofa-yst2iqyymxcvl5y3
- type: blocks
  target: sofa-pvgo2xcbcpvybuzg
attachments: []
---

In src/sofa/runner.py add `collaborators=None` keyword-only to dispatch and `checked_output=None` (or collaborators) to validate_step. Build one local dict at dispatch entry: `{planning_input, bridge, CLASSIFIERS, worktree, referenced_branches, issue_detail_suppliers, _prior_model_session, tracker_for, step_context, checked_output, snapshot, park_failed}` read from current module attributes/imports, then read every ambient site from the dict: planning_input in ready-loop candidate and recheck, CLASSIFIERS gate, worktree, referenced_branches, issue_detail_suppliers, step_context in planning try, snapshot in route loop, bridge, validate closure passing checked_output into validate_step, park_failed in except. validate_step keeps `tree=None` default and its 4/5-arg call shapes, using injected checked_output when supplied else `from .planning import checked_output`. Defaults must resolve at entry so patches to sofa.runner.bridge / sofa.runner.planning_input and sofa.planning.step_context/checked_output and sofa.research.snapshot in tests/sofa/test_runner_tree_wiring.py:DispatchTreeGuard.dispatch_once still bite. No caller edit: src/sofa/decisions.py:789, src/sofa/project_planner.py:664, tests/sofa/test_gates.py:274, tests/sofa/planning_conformance.py keep positional order ledger/store/traces/gateway/bundle.
