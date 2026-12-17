---
schema: 1
id: sofa-a84e79bea54dac7b6304aeec4be1071e
title: Reject malformed closed_at at Store.update write boundary
type: task
created: '2026-12-15T12:51:12Z'
author: sofa
source: null
external_ref: sofa:task:sofa-a84e79bea54dac7b6304aeec4be1071e
links:
- type: parent-child
  target: sofa-p5tvhau25kfnl2fg
- type: validates
  target: sofa-d9c03d0f2c1059bab12ffbbf1b2c1a68
- type: validates
  target: sofa-e8ea9cf579f42f076bb1f55aac13c14c
- type: validates
  target: sofa-108aaa104f4a892c4b7d2b5b06da9f45
- type: validates
  target: sofa-02d6267a349dfab5fa5312060c8b0531
- type: validates
  target: sofa-2d879bfa471b47b6588da1c18f3ac176
- type: validates
  target: sofa-1dce9689d537620554227ed803c13e1b
- type: validates
  target: sofa-9146d7566a2520a7d6b4d7fc421b5a3c
- type: validates
  target: sofa-ea6ffc81fd465b254182704c041997a2
- type: validates
  target: sofa-9c45e9d0f7a1bc17f0cfbf18dfa12711
- type: validates
  target: sofa-ce633228d15daeb0d569dab5fce96f23
- type: validates
  target: sofa-ae158ede5c04ec2ff9b8a58d3589b782
attachments: []
---

Add closed_at write guard in Store.update set-path, src/sofa/storage.py:81-96. Before tracker.update, if set carries 'closed_at': accept only str parsable by datetime.fromisoformat(value.replace('Z','+00:00')) with tzinfo not None; else raise diwan.Refused naming field and repr(value). Reject None, non-str, naive, unparseable. No coercion. Import Refused from diwan at src/sofa/storage.py:9-12. Create tests/sofa/test_storage_closed_at_write_boundary.py with test_update_must_not_persist_unparseable_closed_at (C1, protected) plus Refused cases for 'not-a-timestamp', None, naive stamp (C2-C4) and verbatim round-trip of '2026-12-15T00:00:00Z' (C5), all through a real Store over a temp dir. Invariants after change: update() signature unchanged; close() untouched; _shape flat forwarding unchanged; valid aware stamps persisted verbatim; no edit to src/ottoman or reader guards in src/sofa/planning.py and src/sofa/runner.py. Full suite green on head.
