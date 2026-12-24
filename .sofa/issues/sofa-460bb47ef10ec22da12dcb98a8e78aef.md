---
schema: 1
id: sofa-460bb47ef10ec22da12dcb98a8e78aef
title: Replace hand-rolled CLI parsing and repeated usage string in quality_scan
type: task
created: '2026-12-23T20:00:52Z'
author: sofa
source: null
external_ref: sofa:task:sofa-460bb47ef10ec22da12dcb98a8e78aef
links:
- type: parent-child
  target: sofa-7mtbdda5ofwoqduh
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component quality · file level
Location: src/sofa/quality_scan.py:main
Observed: The documented mutually exclusive CLI can be accepted ambiguously, usage text is duplicated, and importing the module mutates global interpreter state.
Expected: A single declarative argument definition with mutually exclusive --scan and --review {project,daily}, one usage message and explicit handling of unknown arguments.
Evidence: The string `"usage: quality_scan.py --scan | --review project|daily"` is printed verbatim in both the invalid-review-mode branch and the no-command branch. Parsing uses `"--scan" in argv`, so --scan wins over --review regardless of order; `argv.index("--review")` takes the following token as mode; extra or unknown arguments are ignored when a known flag is present. Module import also executes `sys.path.insert(0, ...)`.
Suggested change: Use argparse.ArgumentParser with a mutually exclusive group and one usage string, and isolate sys.path bootstrap in an entry-point helper.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python src/sofa/quality_scan.py --scan --review daily` should be rejected; add CLI tests for conflict, missing mode and unknown arguments.
Affected paths: src/sofa/quality_scan.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

quality_scan.py manually parses conflicting flags and repeats the usage text verbatim. The accepted CLI behavior is order-dependent and ambiguous, which makes the entry point harder to understand and test.
Finding key: quality-scan-cli-parse

Pinned intake evidence: {"expected":"A single declarative argument definition with mutually exclusive --scan and --review {project,daily}, one usage message and explicit handling of unknown arguments.","location":"src/sofa/quality_scan.py:main","observed":"The documented mutually exclusive CLI can be accepted ambiguously, usage text is duplicated, and importing the module mutates global interpreter state.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"quality_scan.py manually parses conflicting flags and repeats the usage text verbatim. The accepted CLI behavior is order-dependent and ambiguous, which makes the entry point harder to understand and test.","sensor":"`python src/sofa/quality_scan.py --scan --review daily` should be rejected; add CLI tests for conflict, missing mode and unknown arguments."}
