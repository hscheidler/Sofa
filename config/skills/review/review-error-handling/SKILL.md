---
name: review-error-handling
description: Review error propagation, failure handling, cleanup, and recoverability in an existing or changed bounded code path.
---

# Review error handling and recovery

Trace a specified operation and its callers and dependencies through success
and failure. Focus on the outcome after an error, not logging alone.
For a change review, compare base and head failure paths, including affected
callers and cleanup beyond the diff; distinguish introduced or exposed defects
from pre-existing or unverified issues.

1. Identify failure sources, error contracts, expected caller actions, and
   recovery requirements. Trace representative invalid input, dependency
   failure, timeout, cancellation, and partial completion.
2. Check that errors propagate with enough context and distinguish failure
   from valid empty or default results. Look for swallowed errors, misleading
   success, unsafe retries, and logging without handling or propagation.
3. Examine cleanup, state consistency, and resource release when failures
   occur. Check whether recovery, compensation, or repair is possible and
   whether user-visible outcomes accurately reflect partial work.
4. Check assertions and exceptional paths against their intended purpose,
   including behavior when assertions are disabled. Compare error paths with
   tests and available operational evidence.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
finding with failure scenario, expected and observed behavior, precise
evidence, consequence, confidence, and a fix or next investigation. End with
failure paths checked and evidence gaps. Do not inject failures into live
systems or edit code without explicit authorization.
