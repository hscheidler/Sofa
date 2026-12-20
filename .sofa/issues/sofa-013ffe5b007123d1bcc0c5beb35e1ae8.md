---
schema: 1
id: sofa-013ffe5b007123d1bcc0c5beb35e1ae8
title: Extract step-log path and tail policy from read_issue suppliers
type: task
created: '2026-12-20T05:17:17Z'
author: sofa
source: null
external_ref: sofa:task:sofa-013ffe5b007123d1bcc0c5beb35e1ae8
links:
- type: parent-child
  target: sofa-d6yzecbteo3xdngq
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component runner · component level
Location: src/sofa/runner.py:issue_detail_suppliers.step_log_tail
Observed: A read-only model tool supplier owns path-security policy and has deep nesting; the same policy cannot be tested or reused independently.
Expected: A StepLogReader component (or store/log port) owning root containment, symlink/regular-file checks, tail limits, and error mapping; runner supplies only ownership/run identity.
Evidence: The closure checks `path.is_symlink()`, `path.is_file()`, `path.resolve().is_relative_to(Path(root).resolve())`, reads `SOFA_STEP_LOG_DIR`, and applies `READ_STEP_LOG_TAIL`/`READ_STEP_LOG_CAP` while nested under ownership, ledger, and JSON parsing branches.
Suggested change: Extract a StepLogReader with read_tail(run_id, step_log) and inject it into issue_detail_suppliers.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add unit tests for StepLogReader root escape, symlink, missing file, and tail truncation; run `python -m unittest tests.sofa.test_runner`.
Affected paths: src/sofa/runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

issue_detail_suppliers.step_log_tail implements filesystem safety policy (symlink refusal, root containment, SOFA_STEP_LOG_DIR, tail caps) inside a nested tool closure, coupling orchestration to host path layout.
Finding key: runner-step-log-policy

Pinned intake evidence: {"expected":"A StepLogReader component (or store/log port) owning root containment, symlink/regular-file checks, tail limits, and error mapping; runner supplies only ownership/run identity.","location":"src/sofa/runner.py:issue_detail_suppliers.step_log_tail","observed":"A read-only model tool supplier owns path-security policy and has deep nesting; the same policy cannot be tested or reused independently.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"issue_detail_suppliers.step_log_tail implements filesystem safety policy (symlink refusal, root containment, SOFA_STEP_LOG_DIR, tail caps) inside a nested tool closure, coupling orchestration to host path layout.","sensor":"Add unit tests for StepLogReader root escape, symlink, missing file, and tail truncation; run `python -m unittest tests.sofa.test_runner`."}
