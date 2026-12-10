---
name: review-security-input-handling
description: Trace untrusted data through an existing or changed bounded system to identify injection and unsafe interpretation risks.
---

# Review security of untrusted data

Identify trust boundaries and attacker-controlled sources in the specified
area. Trace representative paths into security-sensitive sinks.
For a change review, compare base and head sources, validation, and sinks,
including newly reachable paths beyond the diff. Distinguish introduced or
exposed vulnerabilities from pre-existing or unverified issues.

1. Include inputs from users, APIs, files, uploads, logs, configuration,
   databases, and external services where an attacker could influence them.
   Trace transformations, validation, and each relevant boundary.
2. Inspect sinks for SQL and other query injection, command or shell
   injection, unsafe evaluation or deserialization, path traversal, and
   server-side request forgery where applicable. Check parameterization,
   allowlists, and safe APIs in their actual usage.
3. Inspect rendering and other outputs for context-appropriate encoding and
   XSS; a generic sanitization step is not proof of safety in every context.
   Check malformed, oversized, and adversarial inputs and resource limits.
4. Compare controls with negative tests and configuration. Identify bypasses,
   missing validation, and assumptions that a source is trusted merely
   because it is internal.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
finding with source, data path, sink, missing or ineffective control, precise
evidence, consequence, confidence, and a fix or next investigation. End with
sources and sinks checked and evidence gaps. Do not exploit live systems or
edit code without explicit authorization.
