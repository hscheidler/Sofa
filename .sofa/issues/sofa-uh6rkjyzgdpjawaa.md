---
schema: 1
id: sofa-uh6rkjyzgdpjawaa
title: Line-number the diff and include the unchanged context steps cite against
type: chore
created: '2026-12-13T23:11:37Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-5yh5gpy3oboj3slo
attachments: []
---

# Line-number the diff and include the unchanged context steps cite against

## Observed

protect-tests, verify-done and adversarial-review receive a diff whose hunks carry **no new-file line numbers**,
and which **stops at hunk boundaries**. Criteria and findings cite `file:line`, so a step that must cite or match
a line counts it by hand, and a step judging a call site or helper contract can only see the changed lines and
must infer the rest. Verbatim asks from tonight's retrospectives (2026-12-13, 21:45-23:10):

- "pre-numbered source lines (or the verification record's cite map surfaced in the input), so citations cost no
  manual counting."
- "Hunk headers carrying new-file line numbers, or a numbered listing of the new files, so citations cost no
  counting and the verifier's citations could be matched without recounting."
- "pre-numbered sources or hunk headers with target line numbers, so citations cost no counting."
- "The diff plus ~40 lines of surrounding context (prove_guard's apply step and advance's call) in the input, so
  base-vs-head tracing would not stop at hunk boundaries."
- "The two unchanged call-site snippets (prove_guard body after the precheck and advance()'s prove_guards
  invocation) included with the diff - that would have closed the only inference in the review."
- "The caller region of src/sofa/implement.py (or a pointer to it) included alongside the diff; one lookup would
  have upgraded F1 from static-reasoning to confirmed-by-check."
- "criteria line numbers predate the diff and shifted ~100 lines, forcing hunk-header relocation"; "criteria that
  cite post-change line numbers or stable anchors instead of base-revision line numbers."

Across tonight's 135 step retrospectives this is the single most repeated `wanted` item (~15 instances).

## Expected

- The diff a step receives carries **new-file line numbers** (hunk headers with target line numbers, or a
  numbered listing), so a `file:line` citation or match is a lookup, not arithmetic.
- The bundle includes a **bounded slice of unchanged context around each hunk** (or the named call sites), so a
  helper contract or call-site question is answered from the text instead of inferred.

## Gap

Manual line counting and inference at hunk boundaries cost a rework round each: reviewers file `evidence-needed`
findings, and implementers re-derive seam contracts the runner already had on disk.

Distinct from the open `sofa-k4nhlqzykaayiquv` (which attaches the **body of a cited file**) and the delivered
"Attach base-revision bodies to review packets" (`sofa-cba2f84e94dbc4cd2747a331605e4936`): this is about the
**presentation of the diff** - head-side line numbering and unchanged surrounding context.

## Acceptance

- A review/verify step input contains new-file line numbers for the changed lines and a bounded unchanged context
  slice around the hunks; a test pins the numbering and the context window.
- A whole-diff-with-line-numbers fixture shows a `file:line` citation matches without recounting.
