---
schema: 1
key: source-file--src_sofa_decisions.py_tick_else-branch_expiry_leg_base_decisions.py
created: '2026-12-17T07:10:47Z'
expires: null
status: active
source:
- sofa-ca3aeca83227b1655c6df5fdc20da9ae
links: []
supersedes: []
---

{"created": "2026-12-17T07:10:47Z", "evidence": "Head inventory at c5f157894285ae946f189253f97fffa28d293f41 lists every collected case and none exercises tick expiry success; the test diff deletes nothing, so base carried the same gap and this change neither created nor removed it.", "expected": "A dedicated guard case reddens if the reshuffled ladder breaks or drops the expiry outcome.", "id": "tick-overdue-expiry-leg-unguarded", "location": "src/sofa/decisions.py tick else-branch expiry leg (base decisions.py:107-115, preserved verbatim in head)", "observed": "No case in the supplied 918-case head inventory names the overdue-expiry outcome of tick or of decide's 'expired' answer; the C7 mutation proves only the deadline check's guard condition, not the expiry result, so the leg survives on static reading of the diff alone.", "path": "src/sofa/decisions.py tick else-branch expiry leg (base decisions.py", "revision": "eeb6eee6332c0cd75dbc92d6787dee06108ee572", "scenario": "A waiter genuinely waiting at next_step human-gate whose decision deadline elapses: without escalate_to, tick must record the expired decision through decide('expired','sofa-deadline'), close the native gate and drop sofa:waiting; with escalate_to it must record the escalation instead.", "severity": "minor", "source": "sofa-ca3aeca83227b1655c6df5fdc20da9ae"}
