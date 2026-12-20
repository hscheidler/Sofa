---
schema: 1
id: sofa-ecoucr4vma7avl7l
title: Raise Refused from the bundle boundary for missing settings and unknown steps
type: chore
created: '2026-12-20T04:23:52Z'
author: sofa
source: null
external_ref: sofa:quality-review:54cbb6a2a710e21c0957a454a0ee9cd5
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component runner · component level
Location: src/sofa/runner.py:bundle_for_step
Observed: An operator settings file missing strata_model raises KeyError; an unknown step raises ValueError from graph.index; a missing skill or band raises ValueError from unpacking. These are not domain refusals and carry no named field.
Expected: The public freeze/bundle boundary validates required settings and step lookup and raises Refused with the missing key or step named, or documents the precondition and exposes a validation function callers can run first.
Evidence: bundle_for_step indexes settings['budget_classes'][band['budget_class']], settings['strata_model'], settings['copilot_variants'], settings['host_limits'], settings['step_timeout'], settings['gate_timeout'], settings['recent_closed_window'] and settings['diagnostic_task_limit']; it does p['steps'][step], graph.index(step), skill, = [path ...], band, = (b ...). Only the unsupported-process path raises Refused.
Suggested change: Add a small _require_settings(settings, keys) and step lookup guard at the top of bundle_for_step, converting missing keys, unknown steps, missing skills and missing bands into Refused with a named field.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add tests: freeze(settings_without_strata_model, ...) raises Refused; freeze(..., step='not-a-step') raises Refused. Run python -m unittest tests.sofa.test_runner.
Affected paths: src/sofa/runner.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

freeze/bundle_for_step promise Refused for rejected profiles and unsupported processes, but missing operator settings, unknown steps, missing skills and missing estimate bands escape as raw KeyError, ValueError or StopIteration. Callers that catch Refused will crash on a malformed operator profile.
Finding key: bundle-config-errors
