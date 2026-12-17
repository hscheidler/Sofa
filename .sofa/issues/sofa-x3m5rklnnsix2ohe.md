---
schema: 1
id: sofa-x3m5rklnnsix2ohe
title: 'Remains as filed: derive the value from the process profile at resolve time
  or…'
type: chore
created: '2026-12-15T10:09:18Z'
author: sofa
source: null
external_ref: sofa:review-finding:c2212e727b48555bb078c1c17f19785d9af3c36d2d6da2bbd3fb7908eb75bbb9
links:
- type: discovered-from
  target: sofa-939b655ea511de3c80b26cb67ae9ba66
- type: blocks
  target: sofa-k5wlv3wcw34xa76s
attachments: []
---

Independently found by the review of sofa-939b655ea511de3c80b26cb67ae9ba66 (pull request #166) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: config/models/models.yaml:37-39, :47-49 (duplicated from config/process/process.sofa.yaml scheduling.concurrency.per_provider and gateway limits)
scenario: A maintainer changes a concurrency limit in the process profile without touching the registry.
expected: One source of truth per concurrency limit, or a check pinning the registry value to the profile value it claims to match.
observed: Unchanged in head: the registry records its own limits with prose-only match-comments; no check verifies the match.
evidence: config/models/models.yaml:37-39 and :47-49 still carry the copied max_parallel_requests with match-comments; no guard compares them to config/process/process.sofa.yaml. No consumer reads the registry in this head, so the duplication stays inert; remains its own item for the retargeting task and must not hold this pull request.
suggested fix: Remains as filed: derive the value from the process profile at resolve time or pin the match with a guard case; own work item, not this PR.
