---
schema: 1
key: source-file--src_ottoman_store.py_reconcile_the_master-present_arm_that_chooses_between_missing_state_for_iid_and-271be18a79a3acd3
created: '2026-12-17T12:52:08Z'
expires: null
status: active
source:
- sofa-1e213293e390433cc166df3070a46ab6
links: []
supersedes: []
---

{"created": "2026-12-17T12:52:08Z", "evidence": "Base→head diff hunk @@ -512,24 +588,33: the 'if self.history(iid):' / 'missing state for {iid}' context pair sits unguarded directly above the newly guarded repair; corrupt-history guard cases cover only the pair arm and the missing-pair arm; recorded suite green 1317/1317, so the gap is silent.", "expected": "Every history read in the sweep is routed through the guarded _read_history so one damaged log appends its problem and the sweep continues.", "id": "missing-state-arm-history-read-unguarded", "location": "src/ottoman/store.py reconcile() — the master-present arm that chooses between 'missing state for {iid}' and the _create_state repair reads self.history(iid) directly (context pair in the base→head diff; the identical unguarded call exists at base b3cda375f23275beb2450f05008e44f0ff2690ce)", "observed": "The read is bare. _read_history's docstring enumerates only the duplicate-id arm and the readable-pair arm as guarded, and no inventory case drives corrupt-log + missing-state (the corrupt-history guards cover the readable-pair arm and the missing-pair arm only). This change hardened the neighboring repair writes and those two arms and left this read exactly as at base, so the defect is pre-existing and not caused by this change.", "path": "src/ottoman/store.py reconcile() — the master-present arm that chooses between 'missing state for {iid}' and the _create_state repair reads self.history(iid) directly (context pair in the base→head diff; the identical unguarded call exists at base b3cda375f23275beb2450f05008e44f0ff2690ce)", "revision": "b3cda375f23275beb2450f05008e44f0ff2690ce", "scenario": "A store holds an intact master, a deleted state half and a corrupted history log for the same id: reconcile reaches that arm, self.history(iid) raises a json or encoding error out of the sweep, and every problem collected so far is lost to the launch seam's catch-all.", "severity": "minor", "source": "sofa-1e213293e390433cc166df3070a46ab6"}
