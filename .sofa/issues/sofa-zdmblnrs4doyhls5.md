---
schema: 1
id: sofa-zdmblnrs4doyhls5
title: Test quality_scan argument parsing and failure exits
type: chore
created: '2026-12-23T10:49:14Z'
author: sofa
source: null
external_ref: sofa:quality-review:5f1685b9d8fe3b5337f6d7aebe4510a9
links:
- type: duplicates
  target: sofa-7mtbdda5ofwoqduh
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component quality · component level
Location: src/sofa/quality_scan.py:main
Observed: Mutually exclusive flags can be accepted ambiguously and invalid modes or extra arguments have unspecified tested behavior.
Expected: The CLI deterministically rejects conflicting flags, missing modes and unknown arguments, and tests pin exit codes and stderr messages for each valid and invalid invocation.
Evidence: `main` checks `if "--scan" in argv` before checking `if "--review" in argv`; the review mode is `argv[argv.index("--review") + 1]`; extra arguments are not rejected. The listed tests exercise scan/report flows but not these parsing branches.
Suggested change: Use argparse with mutually exclusive flags, validate the review mode and unknown arguments, and add unit tests for every valid and invalid invocation and exit code.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add tests calling `quality_scan.main` with `["--scan", "--review", "daily"]`, `["--review"]`, `["--review", "bogus"]`, extra arguments and unset `SOFA_PROJECT_ROOT`; run `python -m unittest tests.sofa.test_quality`.
Affected paths: src/sofa/quality_scan.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The scheduled quality entry point uses hand-rolled argument handling: `--scan` wins over `--review` regardless of order, `--review` takes the next token blindly, and unknown extra arguments are ignored when a known flag is present. There is no visible test coverage for ambiguous or invalid invocations, so the external CLI contract can regress unnoticed.
Finding key: quality-scan-cli-unverified-parsing
