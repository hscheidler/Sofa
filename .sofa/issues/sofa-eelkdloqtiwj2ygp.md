---
schema: 1
id: sofa-eelkdloqtiwj2ygp
title: File as its own work item, not this PR (citations.py is invariant-protected
  by…
type: chore
created: '2026-12-15T18:32:41Z'
author: sofa
source: null
external_ref: sofa:review-finding:26c06f115f4a4761d3644bc5f2cf94896d6ecd268beac24898962e499b4ec1f1
links:
- type: discovered-from
  target: sofa-149376b75bc2f7eb9c27fd8a39b1671c
attachments: []
---

Independently found by the review of sofa-149376b75bc2f7eb9c27fd8a39b1671c (pull request #253) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/citations.py (resolve read-failure and unparseable-source paths) as composed by the new citation_gate in src/sofa/planning.py
scenario: During a gated define-done or plan-tasks check, a citation in the design or criteria names a path that exists at the base revision but the snapshot file cannot be read (permissions/IO) or its content is pathological to parse, and resolve must decide the citation's fate.
expected: Fail-closed per the gate's own stated intent (diff comment: a refused citation must not reach a gate as if it had been checked; a snapshot that cannot be checked should refuse, as a missing tree does).
observed: resolve degrades to skip on read failure and on unparseable source - pre-existing behavior pinned by tests.sofa.test_citation_resolution.ReadFailureCase.test_read_failure_degrades_to_skip and UnparseableSourceCase.test_pathological_source_is_a_skip_not_a_raise - returning no refusal, so citation_gate accepts and the unverified range or symbol claim passes the gate as if checked.
evidence: Diff docstring: 'resolve never raises: it answers "" for text that resolves and, otherwise, the refusal message' - a binary contract leaves skip only the accept side; both skip cases are pre-existing tests in the untouched module; criterion C9 confirms the gate (and thus resolve's production reachability) was absent at base, so this change is what turns the degradation path into a live acceptance path of the gate.
suggested fix: File as its own work item, not this PR (citations.py is invariant-protected by the task): give resolve a way to distinguish 'verified' from 'skipped' (sentinel return or strict mode) so citation_gate can fail closed when a check was skipped, or have the runner verify snapshot readability before arming the gate.
