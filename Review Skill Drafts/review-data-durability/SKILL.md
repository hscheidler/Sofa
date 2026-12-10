---
name: review-data-durability
description: Review serialization, persistent formats, write ordering, and crash recovery for an existing or changed bounded data path.
---

# Review data formats and durability

Trace a specified data path from in-memory values through serialization,
persistence, reading, and recovery. State required durability and compatibility
guarantees; record unknowns.
For a change review, compare base and head formats and guarantees, including
existing data, readers, and recovery paths beyond the diff; distinguish
introduced or exposed defects from pre-existing or unverified issues.

1. Compare writers and readers for types, bounds, format versions, encoding,
   endianness, alignment, length validation, and handling of truncated,
   malformed, or incompatible data. Check storage-unit size limits.
2. Trace updates, flushes, and ordering across the log and data store where
   applicable. Check whether write-ahead and commit guarantees hold under
   partial writes, crashes, and restart.
3. Examine concurrent updates, corruption detection, recovery, and migration.
   Determine which states are detectable, recoverable, or require repair.
4. Compare the guarantees with tests and available runtime evidence, including
   boundary and failure cases. Do not infer persistence from an API call alone.

Prioritize by impact and likelihood; record `unknown` when the evidence is silent. Report each
finding with data or failure scenario, expected and observed behavior, precise
evidence, consequence, confidence, and a fix or next investigation. End with
formats and failure paths checked and evidence gaps. Do not corrupt live data
or edit the system without explicit authorization.
