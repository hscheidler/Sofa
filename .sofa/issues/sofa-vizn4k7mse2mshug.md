---
schema: 1
id: sofa-vizn4k7mse2mshug
title: read _read (:121-127) and _record (:136-137) in full and determine what a…
type: chore
created: '2026-12-16T00:20:29Z'
author: sofa
source: null
external_ref: sofa:review-finding:5af44b8072c4dd3649d47a5ef1c5fca2a8523b5b6601dc74485ecc161788e1e0
links:
- type: discovered-from
  target: sofa-2de210c854b5807dc7b2c687cfcab1cf
attachments: []
---

Independently found by the review of sofa-2de210c854b5807dc7b2c687cfcab1cf (pull request #152) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/ottoman/store.py _park get(iid) catch tuple (IssueError, OSError, ValueError) versus _park_state handler list (OSError, ValueError, TypeError)
scenario: a corrupt or foreign-written state file holds a parseable JSON document that is not an object (e.g. an array or scalar); json.loads succeeds, _read returns it unchanged (its quoted tail has no mapping validation), and the first mapping operation on it in the get()/_record path raises TypeError or AttributeError, which the widened catch in _park does not absorb, so reconcile still aborts instead of parking - at base the same document aborted reconcile through the narrower except, so this change did not introduce or newly expose it, it only narrowed the gap
expected: every malformed-state mode _park_state was written to absorb routes to the park fallback in _park as well, so the surviving half always carries the label and reconcile always reports instead of raising
observed: asymmetry confirmed in the head catch tuples: _park_state absorbs (OSError, ValueError, TypeError) but _park's widened catch omits TypeError, and AttributeError is in neither; whether a non-object state document actually raises TypeError through get(iid) is not established - _record (:136-137) and the body of _read (:121-127) beyond the quoted tail were not available to read
evidence: previous-round code citation quoting _park_state's handler list (OSError, ValueError, TypeError) beside _park's head catch (IssueError, OSError, ValueError) in the supplied diff; c3 guard record quoting _read's tail `state = json.loads(state_path.read_text(encoding="utf-8"))` / `return front, state, body` with no validation visible; no executed check exercised a non-object state document through _park
suggested fix: read _read (:121-127) and _record (:136-137) in full and determine what a parseable non-object state document raises through get(iid); if it is TypeError (matching _park_state's absorb set), extend _park's catch to (IssueError, OSError, ValueError, TypeError) or have _read raise IssueError for a non-mapping state document so the existing park fallback covers it; file the check and any fix as a separate item
