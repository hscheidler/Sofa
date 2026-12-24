---
schema: 1
id: sofa-wf7lw2p2ddzestav
title: Use one validated CLI parser for quality_scan instead of substring flag checks
type: chore
created: '2026-12-23T10:43:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:ad574c1cecb4b6b729b1f67ca29928a9
links:
- type: duplicates
  target: sofa-7mtbdda5ofwoqduh
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component quality · component level
Location: src/sofa/quality_scan.py:main
Observed: `quality_scan.py --review project --scan` runs a scan; `quality_scan.py --review daily --json` silently ignores `--json`; conflicts and missing values are not consistently rejected.
Expected: A shared argparse/command contract for scan/review with mutually exclusive flags, rejected unknown arguments, and a discoverable `--help`.
Evidence: `if "--scan" in argv:` precedes `if "--review" in argv:`; `index = argv.index("--review"); mode = argv[index + 1] if ... else ""`; there is no help handling and unknown tokens are ignored; the usage string is duplicated in two branches. `tests/sofa/test_quality.py:QualityCliTests` exercises the on-demand CLI's JSON/report surface instead.
Suggested change: Replace manual parsing with argparse (or delegate to the on-demand quality CLI), make `--scan` and `--review` a required mutually exclusive group, validate review mode choices, and centralize usage text.
Impact: medium · Effort: s · Confidence: high
Check/sensor: CLI test invoking `quality_scan.py --review project --scan` expects usage error/exit 2; current code performs a scan.
Affected paths: src/sofa/quality_scan.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The scheduled entry point hand-rolls flag parsing: `--scan` wins over `--review`, `--review` blindly consumes the next token, and unknown arguments are ignored. Consumers launching or documenting the CLI can silently run the wrong operation, and its flag surface diverges from the on-demand quality CLI.
Finding key: quality-scan-cli-validated-flags
