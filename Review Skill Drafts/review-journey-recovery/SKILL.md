---
name: review-journey-recovery
description: Review an existing or changed user journey for partial completion, repeated actions, recovery, user-visible outcomes, and diagnosis.
---

# Review user journey recovery

Trace one specified user command through persistence, external effects,
response, background work, and recovery. Focus on what happens when it does
not complete cleanly.
For a change review, compare base and head failure and recovery paths across
relevant boundaries beyond the diff. Distinguish introduced or exposed
defects from pre-existing or unverified issues.

1. Map transaction boundaries, side effects, and the points at which success
   is reported. Identify what the user and operator can observe.
2. Trace failures before and after each important commit or external effect,
   including database success followed by external failure and the reverse.
   Check for lost work, inconsistent state, compensation, and repair paths.
3. Examine repeated submissions, refreshes, retries, concurrent actions, and
   interrupted execution. Check duplicate and conflicting outcomes.
4. Verify that pending, partial, failed, and recoverable outcomes are
   understandable to users. Check cross-component diagnostics and relevant
   failure and recovery tests without assuming logs prove correctness.

Prioritize by user impact and likelihood; record `unknown` when the evidence is silent. Report
each material finding with failure sequence, expected and observed behavior,
precise evidence, consequence, confidence, and a fix or next investigation.
End with paths checked and evidence gaps. Do not trigger live failures or edit
the system unless explicitly authorized.
