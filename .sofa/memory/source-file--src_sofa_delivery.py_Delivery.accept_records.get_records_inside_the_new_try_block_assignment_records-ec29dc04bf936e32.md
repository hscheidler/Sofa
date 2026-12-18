---
schema: 1
key: source-file--src_sofa_delivery.py_Delivery.accept_records.get_records_inside_the_new_try_block_assignment_records-ec29dc04bf936e32
created: '2026-12-18T01:39:43Z'
expires: null
status: active
source:
- sofa-7e903cd9ce21e65da1075271696b44bb
links: []
supersedes: []
---

{"created": "2026-12-18T01:39:43Z", "evidence": "Supplied diff: the records assignment is an unchanged context line and the base call records.get('records') appears in the removed need line; the gate's own non-dict-record defence (response 26bef2f9) covers record values, not the container.", "expected": "A named refusal for the corrupted container — the defensive standard this same change applies one level down to non-dict record values.", "id": "accept-records-container-unguarded", "location": "src/sofa/delivery.py, Delivery.accept, records.get('records') inside the new try block (assignment `records = d.get('criterion_records') or {}` unchanged from base)", "observed": "records.get('records') raises AttributeError on the non-dict container; the AttributeError escapes `except Refused` and crashes accept with no named reason. The identical unguarded .get exists in the base need chain, so the crash window predates this change; only the new comments claim corrupted mappings refuse by name.", "path": "src/sofa/delivery.py, Delivery.accept, records.get('records') inside the new try block (assignment `records = d.get('criterion_records') or {}` unchanged from base)", "revision": "d5609de3ca714202127f32430040c0d5f4623e87", "scenario": "The durable d['criterion_records'] is corrupted into a truthy non-dict (list or string) and accept evaluates the candidate.", "severity": "minor", "source": "sofa-7e903cd9ce21e65da1075271696b44bb"}
