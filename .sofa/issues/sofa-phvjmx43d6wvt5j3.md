---
schema: 1
id: sofa-phvjmx43d6wvt5j3
title: 'File as its own work item (never part of this PR): extend the skip rules to…'
type: chore
created: '2026-12-13T10:31:20Z'
author: sofa
source: null
external_ref: sofa:review-finding:2fcce627f8076281840d091b2f8f45f42453f5968d29164d95c2190daf395142
links:
- type: discovered-from
  target: sofa-e44bdb85a372b83eb6fe58bbe6d55d55
attachments: []
---

Independently found by the review of sofa-e44bdb85a372b83eb6fe58bbe6d55d55 (pull request #89) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/delivery.py:109 (source_bodies strict .decode()); the same strict-decode pattern already exists pre-change at src/sofa/delivery.py:502-503 (sources)
scenario: A diff-touched src/ path whose pinned-revision blob is not valid UTF-8 (e.g. a latin-1 legacy asset under src/) enters the packet build; source_bodies fetches the blob and decodes it strictly.
expected: Per source_bodies' stated skip-rule design (absent path, non-text mode, over-limit body are all skipped so the packet still builds), an undecodable body should be skipped, not crash the build.
observed: subprocess.check_output(...).decode() raises UnicodeDecodeError, aborting Delivery._advance and the whole review packet; the review of that change cannot proceed until the offending file's encoding is repaired.
evidence: Strict utf-8 decode confirmed in code at src/sofa/delivery.py:109; the pre-existing sources() wiring at delivery.py:502-503 already decoded head blobs strictly, so the crash mode predates this change — this change extends the same established contract to base bodies rather than causing it; no test or skip rule covers encoding.
suggested fix: File as its own work item (never part of this PR): extend the skip rules to undecodable blob text — catch UnicodeDecodeError (or decode with errors='surrogateescape' and skip like the other skip rules) in source_bodies at src/sofa/delivery.py:109, apply the same rule to the sources() read at delivery.py:502-503, and add a guard case committing a non-UTF-8 blob under src/ asserting source_bodies skips it and the packet still builds.
