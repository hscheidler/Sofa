---
name: review-security-access-control
description: Review authentication, authorization, session handling, and isolation across an existing or changed bounded system area.
---

# Review security access control

Identify actors, assets, trust boundaries, and expected permissions for the
specified area. Trace real access paths, including alternate entry points.
For a change review, compare base and head access paths and controls, including
affected operations beyond the diff. Distinguish introduced or exposed
vulnerabilities from pre-existing or unverified issues.

1. Follow authentication and session or token validation through issuance,
   use, expiration, revocation, and failure. Check identity propagation
   across services and background jobs where applicable.
2. Trace authorization for functions and individual resources, including
   tenant isolation, ownership changes, administrative operations, and direct
   object references. Check both unauthorized and authenticated-but-wrong-user
   scenarios.
3. Examine privilege escalation, bypasses, unsafe defaults, and inconsistent
   checks between UI, API, jobs, imports, and other paths. Check whether
   access fails safely when identity or policy dependencies fail.
4. Check whether authorization remains valid at the point of use when state,
   ownership, permissions, or sessions can change concurrently. Inspect
   relevant negative tests and record missing evidence.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
finding with attacker scenario, expected and observed control, precise
evidence, consequence, confidence, and a fix or next investigation. Do not
include secrets. End with paths and identities checked and evidence gaps. Do
not exploit live systems or edit code without explicit authorization.
