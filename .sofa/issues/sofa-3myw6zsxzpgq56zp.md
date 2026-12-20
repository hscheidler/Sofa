---
schema: 1
id: sofa-3myw6zsxzpgq56zp
title: 'File as its own work item, never part of this pull request: wrap the…'
type: chore
created: '2026-12-15T09:51:43Z'
author: sofa
source: null
external_ref: sofa:review-finding:03d2be2be47b7c3d83248d142354cd77648bff7da6bfa24a95b336fff3f586c0
links:
- type: discovered-from
  target: sofa-1e213293e390433cc166df3070a46ab6
attachments: []
---

Independently found by the review of sofa-1e213293e390433cc166df3070a46ab6 (pull request #156) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py reconcile() first loop, top of body: `front, _ = _split_master(path.read_text(encoding="utf-8"))` — context line, identical in base b3cda375 and head 97d5e95c
scenario: A foreign or hand-copied master file (the machinery's own target scenario, 'or was copied in') is invalid UTF-8 (or holds front matter _split_master rejects — source not supplied, verify when filing): operator runs reconcile; read_text raises UnicodeDecodeError at the first offending master and the drift report collected so far is lost.
expected: Per the defect class this change closes for state bytes: a malformed input file is named ('unreadable master: <name>' or similar) and the scan continues instead of aborting mid-report.
observed: Present on base and head alike: the top-of-loop master read/parse is unguarded in both revisions, so reconcile raises instead of returning problems; this change neither caused nor worsened it (the line is unchanged context) and the task's must-holds scope the guarantee to state bytes.
evidence: Diff context lines around the rewritten reconcile hunk (unchanged); static reasoning on read_text(encoding='utf-8') semantics (UnicodeDecodeError ⊂ ValueError); the same abort class the change's own guard removes for state files.
suggested fix: File as its own work item, never part of this pull request: wrap the top-of-loop master read/parse in the same guard pattern (try read_text + _split_master, except (ValueError, OSError) → append 'unreadable master: <name>' and continue), and confirm _split_master's raise set from its source before rating.
