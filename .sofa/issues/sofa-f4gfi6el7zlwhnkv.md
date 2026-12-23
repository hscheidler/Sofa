---
schema: 1
id: sofa-f4gfi6el7zlwhnkv
title: Replace hand-rolled argv parsing in quality_scan.py with a strict documented
  CLI
type: chore
created: '2026-12-23T10:38:24Z'
author: sofa
source: null
external_ref: sofa:quality-review:069c004ddb8b6749b8602c2c2af9b1b2
links:
- type: duplicates
  target: sofa-wf7lw2p2ddzestav
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality_scan.py:main
Observed: `--review project --scan` runs the scan; `--review --scan` reads `--scan` as the mode; unknown flags are accepted silently; an unexpected exception (e.g. KeyError from a malformed snapshot) exits with a traceback rather than exit code 1.
Expected: A single declared CLI contract: mutually exclusive --scan/--review choices, unknown arguments rejected with exit 2 and one usage constant, and a documented exit-code mapping for all failure classes the subprocess caller can observe.
Evidence: `if "--scan" in argv:` is checked before `if "--review" in argv:`; `index = argv.index("--review"); mode = argv[index + 1] if index + 1 < len(argv) else ""`; `print("usage: quality_scan.py --scan | --review project|daily", file=sys.stderr)` appears both in the invalid-mode branch and the no-command branch; `except (QualityError, OSError, ValueError) as exc:` is the only catch; module import executes `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))`.
Suggested change: Use argparse with a required, mutually exclusive --scan/--review {project,daily}, factor the usage string into one constant, and widen the top-level exception handling to convert any unexpected error into a clear stderr message plus exit 1 while keeping the entry-point import side effect documented.
Impact: medium · Effort: s · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality -v, plus new cases: main(["--review","project","--scan"]) -> 2, main(["--scan","--bogus"]) -> 2, and a forced unexpected exception -> 1.
Affected paths: src/sofa/quality_scan.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

quality_scan.py parses arguments by membership/index tests: `--scan` wins over `--review` regardless of order, `--review` takes the next token as the mode, and unknown or extra arguments are ignored when a known flag is present. The usage line is duplicated verbatim, and only QualityError/OSError/ValueError are converted to the documented exit codes, so other failures escape as tracebacks instead of the 0/1/2 contract the subprocess caller relies on.
Finding key: quality-scan-cli-ambiguous-argv
