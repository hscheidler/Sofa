---
schema: 1
id: sofa-i2vdj32sxgmb2fos
title: First check src/sofa/storage.py whether the write path guarantees ISO-8601…
type: chore
created: '2026-12-14T04:27:02Z'
author: sofa
source: null
external_ref: sofa:review-finding:28c49323dfd033ad16424a846aade5071ccbbcfbe76ff90933e9f5262ca142a4
links:
- type: discovered-from
  target: sofa-590839329aba838d02504f2dbd4b497a
attachments: []
---

Independently found by the review of sofa-590839329aba838d02504f2dbd4b497a (pull request #121) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/planning.py:227-231 (step_context dedupe stale-closed predicate; identical expression at base f09bf8b planning.py dedupe branch)
scenario: A closed store row whose closed_at string is malformed (not ISO-8601 or lacking the Z/offset the code replaces) exists for the item's source path while a dedupe step builds its pool
expected: step_context skips the row as stale (or records a diagnostic) and the dedupe step completes
observed: datetime.fromisoformat(closed_at.replace('Z','+00:00')) raises ValueError and the step_context call fails, so the dedupe step fails for every item on that path until the row is repaired. Behavior is identical at base (same expression behind the same status check), so this change did not cause or newly expose it — it only fixed the missing-closed_at case, which base crashed on with KeyError and head now treats as stale
evidence: Diff hunk: base predicate '(r["status"] != "closed" or datetime.fromisoformat(r["closed_at"].replace("Z", "+00:00")) >= since)' vs head 'r["status"] == "closed" and (not closed_at or datetime.fromisoformat(closed_at.replace("Z", "+00:00")) < since)'; no try/except around the parse; the supplied tests only exercise well-formed closed_at ('2000-01-01T00:00:00Z', '2099-01-01T00:00:00Z')
suggested fix: First check src/sofa/storage.py whether the write path guarantees ISO-8601 closed_at for closed rows; if it does, close this as never-reachable. If not, wrap the parse in try/except ValueError and treat the row as stale (optionally logging a diagnostic) in the dedupe predicate
