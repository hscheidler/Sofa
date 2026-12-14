---
schema: 1
id: sofa-jepavbh3xeqw4vg3
title: Make the longest-running steps resumable
type: chore
created: '2026-12-13T06:48:25Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-zijdagl5ephtzzuc
- type: blocks
  target: sofa-fqxp5r55czxkslv5
attachments: []
---

# Make the longest-running steps resumable

Measured per-run wall-clock from the step transcripts (median / p90 / max seconds):

    validate-and-merge.adversarial-review   428 / 985 / 2101   (n=233)
    internal-defect.classify                267 / 630 /  630   (n=7)
    implement.protect-tests                 251 / 518 /  626   (n=173)
    internal-defect.reproduce               220 / 375 /  405   (n=11)
    enhancement.classify                    178 / 492 /  617   (n=138)
    implement.verify-quality                132 / 225 /  280   (n=57)
    implement.verify-done                   117 / 236 /  369   (n=91)
    enhancement.design                       90 / 131 /  348   (n=80)
    internal-defect.bisect-blame             67 / 123 /  338   (n=35)
    internal-defect.diagnostic-coverage      58 / 213 /  353   (n=40)

Several of these exceed the 600s step timeout and are cut off. A step that is interrupted (a forced
shutdown, a gateway defer, a timeout) currently restarts from the beginning, so its whole cost is paid
again. The adversarial review is the worst case: it runs one metered turn per review perspective and
only comments and applies at the very end, so an interruption mid-pass throws away every perspective
already reviewed. Observed on one pull request: 100+ perspective turns across ~14 restarts and still no
comment posted (45-147 review runs per stuck PR, most of them forced-shutdown aborts).

Goal: make a long step resumable. Carry the sub-parts it already completed across an interruption, so a
restart re-runs only what is left and the step converges even under repeated interruption.

Design sketch:
  - Persist each completed sub-part on the work item's `impl` as it finishes, not only at the end.
  - Key the carried state by the input it was computed against (review head, revision, base) and discard
    it when that input changes (a rework, a new head), so a re-run never reuses stale evidence.
  - On restart, skip the sub-parts already carried and run only the remainder.
  - Carry only complete sub-parts; never persist a partial result as a final verdict.

Priority order (longest first):
  1. adversarial-review (promote.review): per-perspective reports keyed by head; post one comment when
     the full pass completes.
  2. protect-tests: per-guard progress.
  3. classify / enhancement.classify: research steps already carry inspection evidence via
     research_carry; extend the same idea to the decision turn.
  4. reproduce, verify-done, verify-quality, design, diagnostic-coverage.

Acceptance:
  - An interrupted adversarial-review resumes at the first unfinished perspective and posts exactly one
    comment when the pass completes.
  - An interrupted protect-tests resumes at its first unfinished guard.
  - A forced restart costs at most one sub-part, not the whole step.
