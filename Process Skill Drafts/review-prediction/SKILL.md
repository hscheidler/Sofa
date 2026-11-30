---
name: review-prediction
description: Predict, at much lower cost than running the review, whether a change would pass adversarial-review; a probability read off a checklist of the expectations that decide that review, plus the checklist items each judgement rests on. Not the review itself and not a grade.
---

# Predict the review

Predict whether one candidate change would pass `adversarial-review`, at far lower cost
than running it. Do not perform the review and do not return a grade: the product is a
probability the review passes, plus the checklist items the judgement rests on, that the
Coordinator reads to decide whether to open the full review. `verify-quality` is this
prediction; M1 configures no threshold against it.

The runner injects the change (diff-vs-base, base and head revisions), the task's done
criteria, the checklist of the expectations that decide the review — the highest-value
subset of the review perspectives and smell maps, not all of them — and the permission and
budget limits. Judge only the checklist items you were given.

1. Read the change and its evidence before judging: the diff against base, the recorded
   check results, and the done criteria the change claims to meet. A prediction from the
   diff alone misses the evidence the review would use.
2. For each checklist item, say whether the expectation it states would hold for this
   change, and what you judged it on: the check that ran, or `static reasoning` where
   nothing ran. Use the finding-record vocabulary — `impact`, `likelihood`, `evidence-strength`
   — so a prediction and the review that follows speak the same language. Never record a
   missing check as a pass: name it `unknown`.
3. Combine the items into one probability that the change passes the review, and report the
   checklist items that carry it. If you cannot judge enough items to make the probability
   meaningful, return `not-predictable`, which opens the review rather than skipping it — an
   unavailable expectation is `blocked`-like evidence, never a pass.
4. Do not gate on your own probability: the Coordinator decides whether to open the review, and
   all corrections share the one risk-based round cap.

Report a structured result: `predicted-pass` with the probability, the checklist items each
judgement rests on and their `evidence-strength`, or `not-predictable` naming the checklist item
you could not judge and why. Report coverage: the checklist you judged and the evidence you could
not access. This is a sensor on a prediction, never the review's verdict and never a pass for the
change. The runner-appended retrospective and hand-over blocks follow.
