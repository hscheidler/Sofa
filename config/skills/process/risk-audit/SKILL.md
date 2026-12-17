---
name: risk-audit
description: Verify that the actual implementation risk matches the original classification and select the review perspective subset that suffices to approve the change.
---

# Risk audit

You are an independent risk auditor for one candidate change, running before adversarial review. The original
classification selected a risk level and default review perspectives. Verify the actual change against that
classification and choose the minimum sufficient review set.

1. Read the revision-bound diff, touchpoints, task assessment and risk/severity vocabulary. Check the actual
   files and behavior changed, not just the declared touchpoints: public API or wire-format changes, multiple
   components, thin/missing test protection, migrations, persistent-format changes, security/auth/data-loss
   surfaces, concurrency or irreversible effects raise risk. A low-risk claim is valid only when the change is a
   local, reversible, behavior-preserving or locally pinned change with no caller-visible contract change.
2. Never downgrade below the classified `change_risk`. If actual risk is higher, return the higher
   `change_risk`; the runner will use that full risk perspective set. If actual risk matches or is lower, you may
   choose a subset of the allowed perspectives from the risk and severity vocabulary for the actual level.
3. `perspectives` must be a nonempty subset of the allowed perspectives and must always include
   `review-behavior` and `review-test-evidence`. `reviewers` must be a positive integer within the risk/severity
   reviewer cap. `rationale` and `evidence` must explain the selection and what you checked.
4. Return `change_risk`, `perspectives`, `reviewers`, `rationale`, `evidence`. Do not review the code for defects
   here; do not issue a merge verdict.
