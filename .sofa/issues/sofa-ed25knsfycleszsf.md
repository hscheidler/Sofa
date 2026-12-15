---
schema: 1
id: sofa-ed25knsfycleszsf
title: 'File as its own work item: in find_followup, record the store.list() failure…'
type: chore
created: '2026-12-14T02:43:09Z'
author: sofa
source: null
external_ref: sofa:review-finding:540991dbca7e41a4331b60c201272d3067b6c8ba4da7bc291ea9fbb693652afa
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: duplicates
  target: sofa-pcuxytl6fn4kfsvo
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py find_followup, try/except around store.list() (unchanged context lines of the head diff; the same swallow is present at base f09bf8b5)
scenario: A re-review calls file_followup while the store transiently fails list(): the probe swallows the exception and returns None, the already-filed follow-up is invisible, and file_followup creates a second item for the same finding, with no record that the dedup probe could not run.
expected: A store failure during the dedup probe is distinguishable from 'not filed': at minimum the failure is recorded (diagnostic or log) before returning None, so duplicate creation on a failed probe is traceable and the caller can decide whether to proceed.
observed: 'except Exception: return None' converts any store.list() failure into 'no follow-up filed'; file_followup then proceeds to create; nothing records the swallowed failure.
evidence: Unchanged context lines in the head diff (try / rows = self.store.list() / except Exception / return None); identical code at base; store implementation not supplied, so list()-fails-while-create-succeeds is unmeasured.
suggested fix: File as its own work item: in find_followup, record the store.list() failure before returning None and document that a failed probe degrades to 'may file a duplicate'. Check to run first: inspect the store implementation for whether list() can fail while create() succeeds, and whether duplicate creates on failed probes are detectable downstream.
