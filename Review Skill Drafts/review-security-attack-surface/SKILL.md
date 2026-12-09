---
name: review-security-attack-surface
description: Map and review the attack surface and security controls of an existing or changed bounded system area.
---

# Review security attack surface

Review the specified area, deployment configuration, and relevant neighbors.
Map the attack surface and investigate its highest-risk paths; this skill alone
is not a complete security review.
For a change review, compare base and head exposure and controls, including
newly reachable existing paths beyond the diff. Distinguish introduced or
exposed vulnerabilities from pre-existing or unverified issues.

1. Identify assets, attacker goals and capabilities, identities, entry
   points, exposed services, trust boundaries, and reachable data flows.
   Include administrative, background, indirect, and alternate paths.
2. Examine exposure and configuration: network access, permissions, safe
   defaults, debug features, secrets in code and configuration, dependency
   risks, and security-relevant deployment differences.
3. Trace critical protections, including cryptographic choices, key and
   credential handling, secure transport, failure behavior, and security
   monitoring. Use applicable requirements; do not assume a control exists
   just because a library is present.
4. Choose concrete abuse scenarios and trace attacker-controlled sources to
   assets and controls. Identify paths requiring the access-control,
   input-handling, or memory/concurrency security skills.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
finding with attacker scenario, expected and observed control, precise
evidence, consequence, confidence, and a fix or next investigation. Do not
reproduce secrets in the report. End with attack surfaces checked, excluded
paths, and evidence gaps. Do not exploit live systems or edit code without
explicit authorization.
