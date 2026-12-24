---
schema: 1
id: sofa-wnvza3pggxfygwyw
title: quality_scan CLI docs advertise exclusive modes but parser silently prioritizes
  --scan
type: chore
created: '2026-12-23T10:46:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:5c32e2fa14cda0493cea6a8edebef038
links:
- type: duplicates
  target: sofa-7mtbdda5ofwoqduh
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component quality · component level
Location: src/sofa/quality_scan.py:main
Observed: Documented syntax implies mutually exclusive modes, while the implementation accepts ambiguous combinations and silently selects the scan path.
Expected: Either reject conflicting/unknown arguments and document the CLI contract, or explicitly document precedence and exit codes so callers cannot mis-schedule a review as a scan.
Evidence: The module docstring and stderr usage say `usage: quality_scan.py --scan | --review project|daily`. `main()` tests `if "--scan" in argv:` before `if "--review" in argv:`, uses `argv.index("--review")` without rejecting duplicates, and ignores extra tokens. Exit codes are 0, 1 and 2 but are not documented.
Suggested change: Use strict argument validation (for example argparse or explicit mode checking) and document mode exclusivity, accepted arguments and exit codes; or update the usage/docs if precedence is intentional.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Unit test calling quality_scan.main(["--scan","--review","daily"]) with scan_project mocked; current behavior runs scan instead of returning usage error. Also inspect exit-code returns in quality_scan.py.
Affected paths: src/sofa/quality_scan.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The usage string presents `--scan` and `--review` as a choice, but the hand-rolled parser accepts both and always runs `--scan` when present, regardless of argument order, while ignoring unknown extra arguments. Operators and scheduled-worker callers get a different mode than the documented interface implies, with no documented exit codes or precedence rules.
Finding key: quality-scan-cli-contract
