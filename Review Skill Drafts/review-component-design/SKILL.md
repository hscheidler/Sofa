---
name: review-component-design
description: Review the design and contracts of an existing or changed bounded class or component and its immediate collaborators.
---

# Review component design

Review the specified class or component, its public interface, and relevant
callers and implementations. Focus on cohesion and collaboration.
For a change review, compare base and head and trace affected collaborators
beyond the diff; distinguish introduced or exposed problems from pre-existing
or unverified issues.

1. State its purpose, responsibilities, guarantees, and invariants from
   available evidence. Identify unrelated responsibilities, unclear
   ownership, and functions or classes whose complexity obscures their purpose.
2. Inspect its interface and dependencies: unnecessary knowledge of internal
   state, hidden lookups, global state, dependency cycles, and duplicated
   rules. Trace representative callers rather than judging declarations alone.
3. Compare similar operations and implementations for consistent naming,
   patterns, behavior, and error semantics. Check whether implementations
   satisfy the interface's actual contract, including substitution assumptions.
4. Trace the proposed change, or for an existing-system review a plausible
   requirement change, through this component, its callers, collaborators,
   tests, and configuration. Explain concrete consequences; size or a named
   design smell alone is not a finding.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
material finding with scenario, expected and observed behavior, precise
evidence, consequence, confidence, and a fix or next investigation. End with
scope, callers and change scenario checked, and evidence gaps. Do not edit the
system unless explicitly requested.
