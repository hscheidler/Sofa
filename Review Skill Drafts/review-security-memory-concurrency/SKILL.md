---
name: review-security-memory-concurrency
description: Review memory safety, numeric bounds, races, and time-of-check/time-of-use vulnerabilities in an existing or changed bounded system.
---

# Review security of memory and concurrency

Identify attacker-influenced inputs, shared state, and privileged operations
in the specified area. Apply memory-specific checks where the language,
native interfaces, or dependencies make them relevant.
For a change review, compare base and head bounds, lifetimes, and concurrent
paths, including affected code beyond the diff. Distinguish introduced or
exposed vulnerabilities from pre-existing or unverified issues.

1. Trace lengths, indices, allocations, copies, and parsing. Check buffer
   overflows, out-of-bounds access, integer overflow and narrowing, and
   mismatches between buffer capacity and supplied lengths.
2. Trace ownership and lifetime across calls and threads. Check dangling
   references, use-after-free, double release, unsafe native interfaces, and
   assumptions about object or view lifetime.
3. Examine races and time-of-check/time-of-use gaps: can files, links,
   permissions, identities, or shared state change between validation and
   access? Check synchronization, atomic operations, and lock ordering.
4. Consider attacker-triggered resource exhaustion and unsafe failure paths.
   Inspect relevant bounds, concurrency, and sanitizer tests where available;
   distinguish missing evidence from a demonstrated vulnerability.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
finding with attacker scenario, expected and observed control, precise
evidence, consequence, confidence, and a fix or next investigation. End with
paths checked, applicable language assumptions, and evidence gaps. Do not
exploit live systems or edit code without explicit authorization.
