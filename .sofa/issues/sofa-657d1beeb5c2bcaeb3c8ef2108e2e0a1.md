---
schema: 1
id: sofa-657d1beeb5c2bcaeb3c8ef2108e2e0a1
title: 'Acceptance: C1'
type: chore
created: '2026-12-13T14:37:25Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-657d1beeb5c2bcaeb3c8ef2108e2e0a1
links: []
attachments: []
---

{"artifact":"tests/sofa/test_runner.py (new test, not yet written); sensor for src/sofa/runner.py:156 and config/skills/process/scope-check/SKILL.md","check":"New test in tests/sofa/test_runner.py builds bundle_for_step(process='enhancement', step='scope-check') and asserts prompt contains heading 'Scope-check' (new skill) and contains none of 'Project vocabulary:', 'Classify severity', 'Classify risk', 'Estimate implementation cost', 'Derive priority'","expected":"New scope-check prompt text present; every classification heading absent","id":"C1","kind":"executable"}
