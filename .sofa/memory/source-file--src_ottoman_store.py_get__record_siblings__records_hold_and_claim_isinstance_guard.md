---
schema: 1
key: source-file--src_ottoman_store.py_get__record_siblings__records_hold_and_claim_isinstance_guard
created: '2026-12-17T12:02:02Z'
expires: null
status: active
source:
- sofa-1e213293e390433cc166df3070a46ab6
links: []
supersedes: []
---

{"created": "2026-12-17T12:02:02Z", "evidence": "Diff hunks for get(), claim() and the _records hold; no inventory case runs get() on a non-object state half.", "expected": "get() guards the parsed state like its siblings, raising IssueError('unreadable state: …') for a non-object half, so _record never sees a non-dict.", "id": "get-passes-non-object-state-to-record", "location": "src/ottoman/store.py get() → _record; siblings _records hold and claim() isinstance guard", "observed": "The new ValueError catch covers parse failures only; claim() gained an isinstance guard and _records replaces non-dicts with a hold, but get() has no such guard and _record's body is not supplied, so its tolerance is unestablished. Base get() had the same hole with unchanged reachability, so this is not caused by this change. New this round.", "path": "src/ottoman/store.py get() → _record; siblings _records hold and claim() isinstance guard", "revision": "b3cda375f23275beb2450f05008e44f0ff2690ce", "scenario": "A record whose state half holds valid JSON that is not an object (b'7'): get(iid) — via the API or reconcile's _park on a duplicate over such a pair — hands the non-dict state to _record.", "severity": "minor", "source": "sofa-1e213293e390433cc166df3070a46ab6"}
