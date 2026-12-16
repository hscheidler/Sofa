---
schema: 1
id: sofa-a3bps4wepukbyewg
title: 'Filed as its own work item, not this PR: wrap the loop-head master read in…'
type: chore
created: '2026-12-15T09:51:58Z'
author: sofa
source: null
external_ref: sofa:review-finding:eefba4b87391c22b51c717aeda4f30dafab9a14b741542b8c4246ec4db82e1a7
links:
- type: discovered-from
  target: sofa-1e213293e390433cc166df3070a46ab6
- type: duplicates
  target: sofa-3myw6zsxzpgq56zp
attachments: []
---

Independently found by the review of sofa-1e213293e390433cc166df3070a46ab6 (pull request #156) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py, reconcile() loop head — `front, _ = _split_master(path.read_text(encoding="utf-8"))` — unchanged context line in diff hunk @@ -411,21 +454,183 @@, present at base b3cda375f23275beb2450f05008e44f0ff2690ce
scenario: An issues/<id>.md master file holds bytes that are invalid UTF-8 (partial non-atomic write ending mid-multibyte character, or binary garbage); operator runs reconcile and the loop-head read_text(encoding='utf-8') raises UnicodeDecodeError before any id is extracted, aborting the whole scan including the state-file guard this change added.
expected: Consistent with the guarantee this change establishes for state files, a corrupt master would be named ('unreadable master: <name>' or similar) and the scan would continue, so one corrupt file cannot hide the drift report for every later pair.
observed: The loop head reads and splits every master with no guard; invalid UTF-8 (ValueError family) or an OSError on read propagates out of reconcile and the report collected so far is lost. This line is byte-identical at base and head — the change did not cause it and did not make it more reachable, and the new docstring/oracle scope the guarantee to issues/<id>.state.json, so it is not a defect of this change; it is the same abort-on-corrupt-file class on the master half, left for its own work item.
evidence: Diff context lines (unchanged) around the reconcile loop head; the change's own comment 'the exposure this scan exists to close' describing the state-file guard, with no equivalent guard above it; base-vs-head: the line appears only as context, no hunk touches it.
suggested fix: Filed as its own work item, not this PR: wrap the loop-head master read in try/except (ValueError, OSError), append f"unreadable master: {path.name}" and continue, mirroring the state-file guard this change added; pin with an oracle case writing invalid UTF-8 bytes to a master .md and asserting the scan still returns the other pairs' entries.
