---
schema: 1
id: sofa-imtcwf5n2acfol7x
title: 'File a small item: read src/ottoman/store.py reconcile and name its complete…'
type: chore
created: '2026-12-15T13:23:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:f89f32fb7b3c5cc4046a45e0614609e7c5ef38ccb8b9545efc15d57dad89ffb1
links:
- type: discovered-from
  target: sofa-27536c6b9bd4e9aac83395775b0a582e
- type: duplicates
  target: sofa-3myw6zsxzpgq56zp
attachments: []
---

Independently found by the review of sofa-27536c6b9bd4e9aac83395775b0a582e (pull request #202) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py reconcile (unchanged pre-existing code; newly reachable from launch via src/sofa/controller.py hunk @@ -1393)
scenario: A master file in .sofa/issues is content-damaged rather than unreadable (truncated or hand-mangled front matter, invalid encoding); the operator runs launch; reconcile encounters it.
expected: For the launch wiring's report-and-continue contract to hold for every damage class, reconcile's raise surface must be limited to StoreError/OSError, or the launch guard must be widened to match reconcile's real raise types.
observed: The launch guard catches (StoreError, OSError) and is pinned for StoreError. Whether reconcile normalizes malformed-content read/parse failures into StoreError, or can leak a raw exception class (e.g. UnicodeDecodeError, a YAML parse error) that would escape the guard and abort launch, is not establishable from the material supplied to this reviewer: the reconcile implementation was not provided, only its return contract. This is a hypothesis about pre-existing store code, not a demonstrated defect of this diff; on the tested class the promise holds.
evidence: Diff hunk @@ -1393 (except tuple limited to StoreError, OSError); comment claiming 'a damaged or unreadable file raises instead' with the raise reported; test exercises only the StoreError class; src/ottoman/store.py source absent from the review inputs, so the raise-type contract cannot be confirmed or refuted here.
suggested fix: File a small item: read src/ottoman/store.py reconcile and name its complete raise surface on damaged persistent content; if any non-StoreError/OSError class can escape (raw parse/decode errors), either normalize it to StoreError in the store or widen the launch guard to the real contract, and pin the damaged-content case with a master file carrying malformed front matter. This item is pre-existing store behavior and must not hold this pull request.
