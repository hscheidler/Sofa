---
name: review-privacy
description: Review privacy risks in an existing or changed bounded system by tracing personal data through its lifecycle and examining expected uses and controls.
---

# Review privacy

Review the specified data processing and its actual and expected effects on
people. Privacy includes legitimate processing, not just unauthorized access.
For a change review, compare base and head data uses and lifecycle controls,
including affected downstream systems beyond the diff. Distinguish introduced
or exposed privacy risks from pre-existing or unverified issues.

1. Identify personal or linkable data, affected people, purposes, and sources.
   Trace collection, generation, use, sharing, storage, logs, backups,
   retention, and deletion, including third-party recipients.
2. Compare data collected and uses with documented purposes and applicable
   requirements. Check minimization, unexpected secondary uses, excessive
   retention, sensitive data in telemetry, and inference or re-identification
   risks where relevant.
3. Examine notice, choices, access, correction, deletion, and other controls
   where applicable. Check whether they actually work across copies and
   downstream systems; identify limitations and inaccessible evidence.
4. Assess potential consequences for affected people and whether protections
   and defaults match the context. Do not assume consent is always required
   or claim legal compliance without established requirements and evidence.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
finding with data and processing scenario, expected and observed behavior,
precise evidence, possible consequence, confidence, and a fix or next
investigation. Do not reproduce personal data. End with lifecycle stages
checked and evidence gaps. Do not access live personal data or edit the
system without explicit authorization.
