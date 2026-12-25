---
schema: 1
id: sofa-h5t6ggiqqvxgsp5y
title: delivery conformance fixture docs omit required working directory, toolchain,
  and process prerequisites
type: chore
created: '2026-12-25T06:35:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:aa8ae0d4d9a769c26749de9fdf784eed
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: tests/sofa/delivery_conformance.py:module docstring and test_real_claim_checks_review_rework_and_idempotent_merge
Observed: Maintainers are not told how to run the suite, what external tools and OS facilities it needs, or that it has CWD-relative inputs and CWD side effects.
Expected: Module/test documentation lists prerequisites and working-directory assumptions, and fixture lookup resolves relative to the test/module rather than relying on the invocation CWD where feasible.
Evidence: Module docstring only says: "An offline, compiled fixture with real native task claims, manual gates, receipts, Git and local checks." The test body calls `json.loads(Path("fixture.json").read_text())`, uses `tempfile.TemporaryDirectory(prefix="sofa-m14-", dir="/var/tmp")`, builds a CMake C++ PROJECT via shell scripts, uses `git`, `os.fork`/SIGSTOP with `_STOP_TIMEOUT_SECONDS = 30.0`, and writes `delivery-evidence.json`/`review-evidence.json` in CWD.
Suggested change: Document fixture prerequisites in the module docstring (CMake, git, POSIX process control, /var/tmp or configurable temp dir, CWD), and load `fixture.json` via a repo-relative helper instead of bare `Path("fixture.json")`.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `python -m unittest tests.sofa.delivery_conformance.CompiledDelivery.test_real_claim_checks_review_rework_and_idempotent_merge` from a non-repository-root cwd currently fails at `fixture.json`; after the change the documented setup and relative fixture lookup should make the requirement explicit and testable.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

The conformance module is presented as an offline compiled fixture, but its body requires a CWD-relative `fixture.json`, `/var/tmp`, CMake/git, POSIX fork/signals, and timed child-stop behavior. None of these setup or known limitations are documented, so the fixture fails obscurely outside the expected environment.
Finding key: conformance-test-prereqs
