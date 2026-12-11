---
name: review-build-supply-chain
description: Review security of an existing or changed build and artifact supply chain, including trust boundaries, credentials, integrity, and provenance.
---

# Review build supply chain

Trace the specified path from source and dependencies through build, artifact
publication, and consumption. State the relevant threat model.
For a change review, compare base and head dependencies, permissions, and
artifact controls, including affected pipeline paths beyond the diff.
Distinguish introduced or exposed vulnerabilities from pre-existing or
unverified issues.

1. Map repositories, dependencies, build workers, caches, identities,
   credentials, artifact stores, and trust boundaries. Identify untrusted
   inputs and who can change each critical part.
2. Check least privilege and separation between untrusted execution and
   publishing credentials, signing keys, trusted caches, and release actions.
   Examine dependency update and vulnerability response mechanisms.
3. Trace artifact identity and integrity: source and build inputs, signing
   where applicable, provenance generation and verification, and the link
   between the verified artifact and what is deployed.
4. Identify missing evidence or controls in relation to plausible threats.
   Do not infer a formal security or SLSA level from a single mechanism.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with threat scenario, expected and observed control, precise
evidence, consequence, confidence, and a fix or next investigation. End with
boundaries checked and evidence gaps. Do not access secrets, exploit live
systems, or modify pipeline state without explicit authorization.
