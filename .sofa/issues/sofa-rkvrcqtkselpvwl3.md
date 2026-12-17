---
schema: 1
id: sofa-rkvrcqtkselpvwl3
title: 'file as its own work item (not this pull request): wrap the per-record body
  of…'
type: chore
created: '2026-12-15T08:45:11Z'
author: sofa
source: null
external_ref: sofa:review-finding:490b1e5052311b4d30e4caeedde647c1ec27ef5e67d8f2bd80aa2dea8d0531ac
links:
- type: discovered-from
  target: sofa-2de210c854b5807dc7b2c687cfcab1cf
- type: duplicates
  target: sofa-bd2tlm5okf3al2sp
attachments: []
---

Independently found by the review of sofa-2de210c854b5807dc7b2c687cfcab1cf (pull request #152) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py reconcile(): unguarded `_split_master(path.read_text(...))`, `json.loads(state_path.read_text(...))` in the main loop, and the new write calls _create_state/_adopt/_park
scenario: a store with one malformed master file or one corrupt state JSON is reconciled; reconcile raises instead of returning a problems list
expected: the drift-reporting pass degrades per record: a malformed file becomes a problem entry such as `unreadable master: <name>` and the remaining records are still examined and reported
observed: reconcile() scans with no per-record isolation: a malformed master (IssueError from _split_master, per the pinned refusal) or corrupt state JSON aborts the whole pass; this change additionally makes reconcile a writing pass (state creation, adoption, parking), so a write OSError from the new _fsync_dir tail in _atomic_write_bytes also aborts mid-scan with earlier records already adopted or parked and the problems list discarded
evidence: diff: `_split_master(path.read_text(encoding="utf-8"))` and `json.loads(self._state_path(iid).read_text(...))` are context lines (unchanged); test_an_unterminated_front_matter_is_refused pins get() raising IssueError on truncated front matter, and the diff does not touch _split_master, so the refusal predates the change; new per-record work (_create_state, _adopt, _park/_park_state via _atomic_write with fsync) is all added by this change and raises through the same loop
suggested fix: file as its own work item (not this pull request): wrap the per-record body of both reconcile loops in try/except (OSError, ValueError, IssueError), append a `reconcile could not examine <path>: <reason>` problem, and continue the pass
