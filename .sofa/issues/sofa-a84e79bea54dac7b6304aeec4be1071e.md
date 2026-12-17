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
attachments: []
---

Add closed_at write guard in Store.update set-path, src/sofa/storage.py:81-96. Before tracker.update, if set carries 'closed_at': accept only str parsable by datetime.fromisoformat(value.replace('Z','+00:00')) with tzinfo not None; else raise diwan.Refused naming field and repr(value). Reject None, non-str, naive, unparseable. No coercion. Import Refused from diwan at src/sofa/storage.py:9-12. Create tests/sofa/test_storage_closed_at_write_boundary.py with test_update_must_not_persist_unparseable_closed_at (C1, protected) plus Refused cases for 'not-a-timestamp', None, naive stamp (C2-C4) and verbatim round-trip of '2026-12-15T00:00:00Z' (C5), all through a real Store over a temp dir. Invariants after change: update() signature unchanged; close() untouched; _shape flat forwarding unchanged; valid aware stamps persisted verbatim; no edit to src/ottoman or reader guards in src/sofa/planning.py and src/sofa/runner.py. Full suite green on head.
