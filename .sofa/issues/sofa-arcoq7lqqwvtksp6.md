---
schema: 1
id: sofa-arcoq7lqqwvtksp6
title: 'File its own work item, not part of this pull request: extend reconcile()
  to…'
type: chore
created: '2026-12-13T11:40:26Z'
author: sofa
source: null
external_ref: sofa:review-finding:48b69dc841ca18a132b2e7ce1373a3eba19b2bfa3212cbc8beb3efbe6d0535c7
links:
- type: discovered-from
  target: sofa-666403d64b43e6c993e2b6f5c66c2230
attachments: []
---

Independently found by the review of sofa-666403d64b43e6c993e2b6f5c66c2230 (pull request #91) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py reconcile() (~:391-404) consumer gap for hashes recorded by _write (:141-152)
scenario: A foreign writer replaces master or state between the two atomic writes of one _write call, or a crash lands in that window; the state's recorded master_sha256 then mismatches the actual master bytes on disk and nothing compares them.
expected: Per the _write design comment, the recorded hashes let a mismatch be seen by reconcile: reconcile would compare the recorded master_sha256 (and optionally the newest history state_sha256) against actual file bytes and report mismatches as problems.
observed: At head, reconcile() only checks state-file existence (elif not self._state_path(iid).is_file(): problems.append(f"missing state for {iid}")) and returns the problems list; it never reads or compares any hash. The recording half of the design is complete and correct in this change (state JSON carries master_sha256; history lines carry master_sha256 plus state_sha256, verified by test_writes_record_content_hashes and its guard proof).
evidence: Diff vs base c7e2e3e8d889 shows reconcile() untouched (guard mutation context shows the sole missing-state branch and 'return problems'); _write records the hashes at src/ottoman/store.py:141-152; suite 572/572 and ruff/mypy exit 0 at head 75fea972c03b; the verification handover records the same gap as later work outside this task's criteria.
suggested fix: File its own work item, not part of this pull request: extend reconcile() to compare each state file's recorded master_sha256 against the actual master bytes (and optionally the newest history state_sha256 against the state bytes), appending a mismatch problem per issue; exempt legacy records that carry no recorded hash.
