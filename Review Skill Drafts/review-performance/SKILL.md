---
name: review-performance
description: Review performance of an existing or changed bounded code path against its workload and measurable constraints.
---

# Review performance

Review a specified workload and execution path. Establish latency, throughput,
memory, or cost targets and available measurements; record unknowns.
For a change review, compare base and head for affected workloads and paths
beyond the diff; distinguish measured regressions, plausible risks, and
pre-existing or unverified problems.

1. Trace the hot or potentially expensive path and identify input sizes,
   algorithmic complexity, I/O, contention, and repeated work. Distinguish
   theoretical risks from observed bottlenecks.
2. Check avoidable allocations, copies, conversions, and repeated queries or
   computations. Consider batching, reuse, caching, or moving invariant work
   outside loops only where semantics and resource costs permit.
3. Examine lock contention and unnecessary work, blocking, or I/O while
   holding locks. Consider bounds and behavior under realistic concurrency
   and peak load.
4. Compare evidence with stated targets using profiles, benchmarks, or
   production metrics where available. Recommend a measurement when a
   bottleneck is plausible but unverified; do not assume an optimization helps.

Prioritize by measured or plausible impact and likelihood; record `unknown`
when the evidence is silent. Report each material finding with workload, evidence, consequence,
confidence, tradeoffs, and a fix or measurement. End with paths and workload
assumptions checked and evidence gaps. Do not load-test live systems or edit
code without explicit authorization.
