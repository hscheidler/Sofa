---
name: review-build-reproducibility
description: Review an existing or changed build and test pipeline for controlled inputs, repeatability, environment consistency, and effective quality gates.
---

# Review build reproducibility

Trace the specified source-to-build-and-test path, including developer and CI
environments. Focus on whether results are repeatable and checks are effective.
For a change review, compare base and head build inputs, configurations, and
quality gates, including affected paths beyond the diff. Distinguish new or
exposed failures and weakened checks from pre-existing or unverified issues.

1. Identify documented commands, source version, toolchains, dependencies,
   generated files, environment inputs, and produced artifacts. Record
   unpinned or unavailable inputs and relevant constraints.
2. Inspect whether a clean environment can obtain the intended result, and
   where developer, CI, and production configurations differ. Run a safe
   clean build only if authorized and feasible; otherwise mark it unverified.
3. Trace build, test, static-analysis, and sanitizer failures and warnings
   to pipeline outcomes, where applicable. Check relevant build configurations
   and look for skipped, bypassed, non-blocking, or misleading quality gates.
4. Assess repeatability and diagnostics against the project's actual needs,
   including whether inputs and failures can be identified later.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with scenario, expected and observed behavior, precise
evidence, consequence, confidence, and a fix or next investigation. End with
environments and gates checked, commands actually run, and evidence gaps. Do
not install dependencies or alter shared state without authorization.
