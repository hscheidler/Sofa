---
schema: 1
id: sofa-rwytkzpzqnxtteaj
title: In a separate change, reject or normalize a non-string 'expires' in…
type: chore
created: '2026-12-16T18:09:22Z'
author: sofa
source: null
external_ref: sofa:review-finding:a1731a6d6e9833598e6db389f7923534bcc792830b39ae98423e0f427a29c180
links:
- type: discovered-from
  target: sofa-3a7fa06d80a234b5c1c9f800182359dc
attachments: []
---

Independently found by the review of sofa-3a7fa06d80a234b5c1c9f800182359dc (pull request #287) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py:462 at head 3ffaed14 (expires comparison inside memory_search; present unchanged at base ab8c54ba)
scenario: A hand-edited note in memory/ carries an unquoted YAML date (e.g. 'expires: 2025-01-01', which safe_load returns as datetime.date) or any value not comparable to the '%Y-%m-%dT%H:%M:%SZ' clock string, and a bulk caller runs memory_search() over that directory.
expected: Under the catch-and-report bulk-scan contract this change establishes, the bad note is named as a problem and the scan continues past it.
observed: 'front["expires"] < _now()' raises TypeError ('<' not supported between instances of datetime.date and str) outside the helper's catch list and outside its two structural rejections, so the scan aborts and every note sorted after it is unreachable - the same caller-visible failure the change fixes for read and parse defects.
evidence: Static trace of the head diff: the expires comparison appears as unchanged context, outside the four caught exception types and the non-dict/non-list-links checks, and no guard exercises it. Not executed.
suggested fix: In a separate change, reject or normalize a non-string 'expires' in _read_memory_note (or guard the comparison) so the note is reported as 'corrupt memory note <name>: ...' like the other defect classes; reproduction check for the filer: write a note with 'expires: 2025-01-01' unquoted and call memory_search(), observing the TypeError.
