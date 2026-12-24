---
schema: 1
id: sofa-n72w3rg2u2etod7s
title: Use argparse and avoid import-time sys.path mutation in quality_scan.py
type: chore
created: '2026-12-23T10:30:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:af3a1c8946d76e3e40d80a6bd846ac7b
links:
- type: duplicates
  target: sofa-7mtbdda5ofwoqduh
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality_scan.py:main
Observed: Argument order can change mode precedence, unknown flags are ignored, and module import has a side effect on sys.path.
Expected: Argparse enforces a mutually exclusive --scan/--review group with a required valid mode and rejects unknown arguments; sys.path adjustment, if needed, is confined to the script entrypoint or replaced by normal packaging.
Evidence: Visible source lines: `if '--scan' in argv:` before `if '--review' in argv:`; `index = argv.index('--review'); mode = argv[index + 1] if index + 1 < len(argv) else ''`; usage string repeated verbatim in invalid-mode and no-command branches; module-level `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`.
Suggested change: Replace manual argv parsing with argparse; move the sys.path insertion under the `if __name__ == '__main__':` block or remove it via package/launcher setup.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add subprocess/unit tests invoking quality_scan.main with `['--review','project','--scan']`, missing review mode, unknown flags; run `python -m unittest tests.sofa.test_quality`.
Affected paths: src/sofa/quality_scan.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

quality_scan.py hand-parses argv: `--scan` in argv wins over `--review` regardless of order, `argv.index('--review')` takes the following token as the mode, and extra/unknown arguments are ignored when a known flag is present. The module also executes `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))` on import, mutating process-global interpreter state and hard-coding the checkout depth. Ambiguous CLI invocations can be accepted silently and importing the entry-point module changes global import resolution.
Finding key: quality-scan-cli-argparse
