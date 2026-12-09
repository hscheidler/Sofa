---
name: review-architecture
description: Review an existing or changed bounded architecture for responsibility placement, information hiding, coupling, and change impact.
---

# Review architecture and change

Review the specified area and its directly affected neighbors. Focus on design
decisions and their consequences. For a change review, compare base and head
and distinguish introduced or exposed problems from pre-existing issues.

1. Map responsibilities, dependencies, shared policies, and important
   boundaries. Establish relevant requirements and constraints; label unknowns.
2. Identify volatile decisions and whether interfaces hide them. Look for
   consumers depending on representation, ordering, implementation-specific
   errors, or incidental behavior.
3. Trace the proposed change, or for an existing-system review at least one
   plausible change, through affected components, consumers, tests, and
   configuration. Identify coordinated changes, dependency cycles,
   duplicated policies, and drift risks.
4. Assess whether the solution fits the problem, uses consistent established
   patterns where appropriate, and places responsibilities in suitable
   modules. Consider a simpler approach and whether abstractions, layers, and
   dependencies justify their costs. Explain tradeoffs; neither duplication
   nor a named smell alone proves that an abstraction is needed.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with scenario, expected and observed behavior, precise
evidence, consequence, confidence, and a fix or next investigation. End with
scope, changes traced, and unreviewed or unavailable evidence. Do not edit the
system unless explicitly requested.
