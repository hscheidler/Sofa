---
schema: 1
key: source-file--src_ottoman_store.py_reconcile_canonical_missing-state_arm_the_bare_if_self.history_iid_
created: '2026-12-17T12:02:01Z'
expires: null
status: active
source:
- sofa-1e213293e390433cc166df3070a46ab6
links: []
supersedes: []
---

{"created": "2026-12-17T12:02:01Z", "evidence": "Diff context lines at the missing-state arm (no +/- on the history call); _read_history's except tuple (OSError, ValueError, UnicodeDecodeError) documents what history() raises; the executing guard test_a_corrupt_history_is_named_and_the_sweep_reaches_the_tombstone proves history() raises on b\"\\xff\" via the _missing_pair path; the recorded suite contains no case for master-present/state-absent/corrupt-log.", "expected": "The corrupt log is named through _read_history (the one home for the naming rule) and the sweep continues: truthy events report the missing state, an absent log runs the create-and-adopt repair.", "id": "missing-state-history-raise-unguarded", "location": "src/ottoman/store.py reconcile() canonical missing-state arm — the bare if self.history(iid): before the _create_state/_adopt repair", "observed": "At head 2f7b54f the missing-state arm still reads history with a bare self.history(iid) — an unchanged context line in the diff, present at base b3cda375 — while the _read_history consolidation reached _missing_pair, the duplicate-id arm and the readable-pair arm only; no head-inventory case exercises this damage combination. New cause not in the previous round's set, so this newcomer is flagged as divergence per the round rule: it does not join the open set.", "path": "src/ottoman/store.py reconcile() canonical missing-state arm — the bare if self.history(iid)", "revision": "b3cda375f23275beb2450f05008e44f0ff2690ce", "scenario": "A master .md is present and canonical, its state half is missing, and its history log holds corrupt bytes; reconcile() reaches the missing-state arm and the bare self.history(iid) raises (UnicodeDecodeError or ValueError), aborting the sweep and discarding every problem collected before this pair.", "severity": "minor", "source": "sofa-1e213293e390433cc166df3070a46ab6"}
