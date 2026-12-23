---
schema: 1
id: sofa-tq3ogt2rsqcrf7cd
title: Merge-check failure injection silently disables itself when /proc or the merge
  mount layout differs
type: chore
created: '2026-12-21T06:55:29Z'
author: sofa
source: null
external_ref: sofa:quality-review:e5a053c162092465313b054af889a8ca
links:
- type: duplicates
  target: sofa-voc5btisxq2fp2p4
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: tests/sofa/delivery_conformance.py:PROJECT (test/unit.cpp)
Observed: The failure trigger is a heuristic on external filesystem state; when it does not match, the test binary passes and the assertion that the merge check must fail is never exercised or reported.
Expected: Injection is driven by an explicit runner-provided signal (env var or a marker file the runner writes) so absence of the signal is a hard failure of the fixture, not a silent pass of the workflow.
Evidence: Fixture source: `std::ifstream mounts("/proc/self/mountinfo"); for (std::string line; std::getline(mounts,line);) if (line.find("/merge-") != std::string::npos && value() == 1) ok = false;` with the comment "Controlled fault injection: this value fails only in the runner's merge-check mount." Recorded observation: the case "makes the test outcome dependent on Linux `/proc` availability and the runner's exact merge-mount naming/layout."
Suggested change: Read the trigger from an environment variable set by the runner for the merge check, or write a sentinel file into the merge-check workspace, and have the fixture fail when the sentinel is expected but absent.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Run the conformance suite with the merge mount renamed (or /proc mountinfo hidden from the child) and observe that the merge-check failure case still reports pass; after the fix it must fail loudly.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The compiled conformance fixture proves the merge-check failure path by failing only when a line of `/proc/self/mountinfo` contains `/merge-`. If /proc is unavailable, the mountinfo read fails, or the runner's merge mount is named differently, the injected failure never fires and the scenario that is supposed to exercise the failing merge check quietly becomes a passing scenario — a misleading success at the exact place the suite claims to test error handling.
Finding key: merge-check-fault-injection-proc
