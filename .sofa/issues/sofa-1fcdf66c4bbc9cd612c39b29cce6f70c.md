---
schema: 1
id: sofa-1fcdf66c4bbc9cd612c39b29cce6f70c
title: Harden Tracker._records master parse against damaged master files
type: chore
created: '2026-12-18T07:46:17Z'
author: sofa
source: null
external_ref: sofa:file-memory:sofa-1fcdf66c4bbc9cd612c39b29cce6f70c
links: []
attachments: []
---

Affected: src/ottoman/store.py Tracker._records. Observed at revision 7ac6815: `front, body = _split_master(path.read_text(encoding="utf-8"))` bare; state half guarded, master half not. Any list/ready/claim/reap/snapshot walk raises on one bad master. Expected: name or hold damaged master, keep walk running, same posture as reconcile and state-half hold. Observation ids: list-walk-aborts-on-damaged-master-half, read-sweep-malformed-master-abort. Add one listing-over-damaged-master case.
