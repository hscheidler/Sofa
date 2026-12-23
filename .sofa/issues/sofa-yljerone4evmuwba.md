---
schema: 1
id: sofa-yljerone4evmuwba
title: Capacity probe is re-run per admission and re-walked against every bundle's
  host_limits
type: chore
created: '2026-12-21T06:57:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:7553b9c4a1bd77a4083d9de210e5fdb6
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: src/sofa/delivery.py:Delivery.capacity
Observed: The probe is an external host inspection whose result is discarded after one comparison; frequency is not derivable from the supplied slice, so the cost per task is unknown but plausibly one probe per transition.
Expected: One probe per admission round (or a cached probe with TTL) shared across bundles; per-bundle comparison becomes a cheap pure check over cached values.
Evidence: Recorded observation: `capacity()` runs `CAPACITY_PROBE` and re-compares cpu/memory/disk against `bundle["host_limits"]`; the class holds no cached probe field and no memoization is visible in the module (unlike `implement._profile`, which is `@lru_cache`d).
Suggested change: Compute the probe once in `_advance`/`claim` (or memoize on the instance with a timestamped value) and pass the reading into `capacity(reading)`; keep `capacity()` limited to the limit comparison.
Impact: low · Effort: s · Confidence: low
Check/sensor: Patch `sofa.sandbox.CAPACITY_PROBE` with a counting stub and drive `worker.claim()` + the conformance advance chain; assert one probe per admission round rather than per call. Record the measured count before changing anything.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`Delivery.capacity()` executes the host capacity probe and re-compares cpu/memory/disk against each bundle's `host_limits`; nothing caches the probe, so if admission consults it once per claim/advance the workflow forks a host inspection several times per task although machine capacity changes on a minutes scale. Measure the call frequency first (`claim`/`advance` call sites), then cache the probe per process with a short TTL and keep only the pure limit comparison per bundle.
Finding key: capacity-probe-cache
