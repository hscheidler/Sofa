---
schema: 1
key: source-file--src_ottoman_store.py_get_the_ValueError-only_guard_around__read_forwarding_the_parsed_state_to__record
created: '2026-12-17T12:02:02Z'
expires: null
status: active
source:
- sofa-1e213293e390433cc166df3070a46ab6
links: []
supersedes: []
---

{"created": "2026-12-17T12:02:02Z", "evidence": "Diff of get() (ValueError-only except), claim()'s new not-isinstance arm, and _state_or_problem's docstring stating the AttributeError rationale, all in the supplied diff; head test inventory searched for get-on-non-object cases and found none.", "expected": "The non-object damage class is treated like its sibling classes at every reader: get() names it (IssueError 'unreadable state: <file>') the way claim() skips it and reconcile() names it, or the guard lives once in _record; and at least one executing check pins get()'s behavior on that class.", "id": "get-nonobject-damage-unguarded", "location": "src/ottoman/store.py get() — the ValueError-only guard around _read, forwarding the parsed state to _record", "observed": "get() — a method this diff modified — catches ValueError around _read and returns _record(front, state, body) with no isinstance guard and no pin; per _state_or_problem's own docstring, consuming code calls .get on the parsed value, so _record is expected to raise a bare AttributeError that neither get() nor _park's (IssueError, ValueError, OSError) catch class intercepts. The head inventory contains no case calling tracker.get on a non-object state. This behavior is identical on base (base get had no guard at all and the change strictly improved it for parse and encoding errors), so the hole is pre-existing: the change narrowed two of the three readers and left the third untouched, which is filed as its own work item and does not hold this pull request.", "path": "src/ottoman/store.py get() — the ValueError-only guard around _read, forwarding the parsed state to _record", "revision": "b3cda375f23275beb2450f05008e44f0ff2690ce", "scenario": "A state half holds valid JSON that is not an object (b'7', b'[1]', a bare string). tracker.get(iid) — the public single-record reader — and _park's fallback both read it: claim() skips the class (its new not-isinstance arm) and reconcile() names it (_state_or_problem raises ValueError 'state is not an object' into 'unreadable state: <file>'), but get() only catches ValueError from _read, which does not raise for valid non-object JSON, and forwards the value to _record unguarded.", "severity": "minor", "source": "sofa-1e213293e390433cc166df3070a46ab6"}
