---
schema: 1
id: sofa-5ja4ozyob2icayvq
title: Reject conflicting or extra quality_scan CLI arguments
type: chore
created: '2026-12-23T10:25:43Z'
author: sofa
source: null
external_ref: sofa:quality-review:50522a0fa31894f60dcf2dafd817593f
links:
- type: duplicates
  target: sofa-7mtbdda5ofwoqduh
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component quality · component level
Location: src/sofa/quality_scan.py:main
Observed: `quality_scan.main(['--review','daily','--scan'])` runs `scan_project`; `quality_scan.main(['--scan','unexpected'])` runs a scan; `quality_scan.main(['--review','project','extra'])` runs project review. The invalid/ambiguous invocations do not return 2.
Expected: Ambiguous, conflicting, or unknown arguments are rejected with usage output and exit code 2 without starting any scan or review. The CLI enforces exactly one of `--scan` or `--review project|daily`.
Evidence: `main()` checks `if "--scan" in argv:` before `if "--review" in argv:`. The review mode is taken as `argv[index + 1] if index + 1 < len(argv) else ""`, and there is no check rejecting additional arguments or the combination of both flags. The usage string is only reached when no valid mode is selected.
Suggested change: Replace the hand-rolled argv scanning with an explicit parser (or equivalent validation) that accepts exactly `--scan` or `--review {project,daily}`, rejects both modes together and any extra tokens, and reuses one usage string.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add unit tests calling `quality_scan.main([...])` with conflicting and extra arguments and asserting return code 2 plus no scan/review invocation; the existing CLI tests in tests/sofa/test_quality.py cover only single-mode invocations.
Affected paths: src/sofa/quality_scan.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The subprocess entry point is documented as mutually exclusive `--scan | --review project|daily`, but main() uses membership checks and positional scanning instead of validating the whole argv. `--scan` silently wins when `--review` is also present, and unknown or extra tokens are ignored. A malformed scheduled command can therefore run the wrong scan mode instead of failing visibly.
Finding key: quality-scan-cli-ambiguous-args
