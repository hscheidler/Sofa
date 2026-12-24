---
schema: 1
id: sofa-6zviskxtkalxb4cq
title: Module docstring is a stale milestone tag that documents none of runner.py's
  actual entry points or contracts
type: chore
created: '2026-12-20T04:27:06Z'
author: sofa
source: null
external_ref: sofa:quality-review:019d3717226ad97a90c06f3dbfe59f1c
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component runner · component level
Location: src/sofa/runner.py:1
Observed: Module documentation is a milestone tag; no purpose, entry-point inventory, side effects, ownership rules or error contract are documented for a 1050-line coordinator.
Expected: The module docstring names the entry points and the contract of each (inputs, side effects, raised errors, who owns ledger/store rows), points to where the step-bundle and dispatch contracts are defined, and either drops the stale "no credential defaults" claim or states the settings-driven defaults accurately. Ideally the file is also split by responsibility so each piece can be documented in one place.
Evidence: Line 1 is `"""M1.2 one-step coordinator. No live provider, store or credential defaults."""`, followed by FIELDS/REPORT_CONTRACT, answer_schema, result, validate_step, publish, issue_detail_suppliers, tracker_for, _prior_model_session, dispatch, worktree. `reserve_classes` reads `settings.get("budget_classes")` and invents defaults; `bundle_for_step` indexes settings["budget_classes"], settings["strata_model"], settings["copilot_variants"], settings["gate_timeout"], settings["step_timeout"], settings["host_limits"]. `dispatch` calls `ledger.pause(...)`, `ledger.admit`, `ledger.cancel`, `ledger.defer_local_attempt`; `publish` calls `store.project_step` and `ledger.published`.
Suggested change: Replace the one-line docstring with a short contract section: entry points (freeze/bundle_for_step -> dispatch -> publish; result/validate_step for the corrective loop; worktree for git state; issue_detail_suppliers/tracker_for for read-only tools), the ledger/store/git side effects each performs, the exception types callers must handle, and a pointer to the documented bundle key set. Record the settings keys the module requires.
Impact: high · Effort: m · Confidence: high
Check/sensor: grep -n '"""M1.2' src/sofa/runner.py should return nothing; a doc check asserting every module-level public function in src/sofa/runner.py has a docstring naming its raised exception types (`python - <<'PY'` over ast, or `python -m unittest tests.sofa.test_runner -v` once a doc test exists).
Affected paths: src/sofa/runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

src/sofa/runner.py opens with a one-line docstring written for an early milestone ("M1.2 one-step coordinator. No live provider, store or credential defaults.") while the file in scope is a 1050-line coordinator owning bundle freezing, answer-schema generation, git worktree lifecycle, dispatch/admission, publishing, read-only tool suppliers, session resume and prompt assembly. Nothing tells a maintainer which functions are the public seams (freeze/bundle_for_step, dispatch, publish, validate_step, result, worktree), what they mutate (bare repo + worktrees under `state`, ledger rows via admit/cancel/pause/published, store projection through `store.project_step`), or which error types callers must handle (ValueError, diwan.Refused, diwan.HardLimit, gateway.BudgetExceeded/NotDispatched). The "no credential defaults" claim is also stale: behaviour is driven by settings keys the module now requires or defaults (budget_classes in reserve_classes, gate_timeout/recent_closed_window/step_timeout/host_limits in bundle_for_step). Consequence: a new maintainer cannot tell a public entry point from an internal helper, and the module reads as an undifferentiated 1000-line blob with no documented contract.
Finding key: runner-module-docstring-stale
