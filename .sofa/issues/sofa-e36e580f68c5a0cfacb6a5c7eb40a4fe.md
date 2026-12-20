---
schema: 1
id: sofa-e36e580f68c5a0cfacb6a5c7eb40a4fe
title: Guard Tracker._records master read and add damaged-master listing cases
type: task
created: '2026-12-18T08:21:06Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e36e580f68c5a0cfacb6a5c7eb40a4fe
links:
- type: parent-child
  target: sofa-1fcdf66c4bbc9cd612c39b29cce6f70c
attachments: []
---

In src/ottoman/store.py Tracker._records wrap the master read `_split_master(path.read_text(encoding="utf-8"))` in try/except (ValueError, OSError, yaml.YAMLError) as Tracker.reconcile already does. On damage: stem = Path(path).stem; if self._state_path(stem).is_file() then yield self._record({"id": stem}, {"id": stem, "labels": [PARK]}, "") (same hold posture as the existing state-half branch); else continue. Do not catch beyond read+split: the state-half try/except and the _record() yield stay outside the new guard so a readable master still reaches the state half. Mirror the state-half comment wording. Leave _split_master, reconcile, get, _read, _write, MASTER_KEYS, src/sofa/storage.py untouched; write nothing to disk; damaged bytes stay byte-identical. Add cases to tests/ottoman/test_reconcile_damage_callers.py DamageCallerSurvivalTest: (a) list over one damaged master with state half present -> exactly that id, PARK in labels, no rev/status/lease, bytes unchanged; (b) invalid UTF-8, missing front matter, malformed YAML each listed-with-hold or skipped without raising, healthy ids present, a damaged master with no state half skipped (no phantom id); (c) list/snapshot/reap/claim over one damaged master plus one healthy issue -> no raise, claim takes healthy id, snapshot includes held state path, damaged bytes byte-identical, held id history unchanged. Invariant: healthy output shape {**front, **state, "body": body} unchanged; PARK hold carries only id plus PARK and empty body so ready/claim sweeps skip it. Criterion c1 is protected: implement to it, do not edit or weaken it.
