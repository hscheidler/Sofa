---
schema: 1
id: sofa-xinrwos4rj77w4xv
title: 'Record the check, not a guess: read src/sofa/project_config.py prompt()/limit()…'
type: chore
created: '2026-12-12T20:12:04Z'
author: sofa
source: null
external_ref: sofa:review-finding:cf3be736eb4902a02eb09e42e1c53b9d43c514fc620f3f73433c10ecfbab3816
links:
- type: discovered-from
  target: sofa-0143e3f9f68f46400d2d224407bc513d
attachments: []
---

Independently found by the review of sofa-0143e3f9f68f46400d2d224407bc513d (pull request #62) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_profile.py::ProfileTests.test_init_rerun_accepts_carried_limit_defaults (accept_defaults returns str(default) for soft/hard, not the empty form); src/sofa/project_config.py prompt()/limit() resolution of empty soft/hard answers (pre-existing, untouched by this diff)
scenario: Operator reruns sofa init on an existing binding with the same base and model and presses enter on the soft/hard prompts to accept the carried defaults - the empty-answer scenario the c3-rerun-carries-limits criterion wording describes.
expected: Empty answers resolve to the carried 20/25 and the rerun reuses them without error, demonstrated by executable evidence.
observed: Still-open evidence gap, not caused by this change: the only executable rerun case supplies the carried values as literal prompt answers (accept_defaults returns str(default)), so the literal empty-answer path is never exercised by any supplied case; no base case exercised it either. The test's kill of its targeted mutation (carried={}) is executed and stands. If the real prompt passes an empty string through instead of substituting the shown default, a real enter-press rerun hits float('') -> ValueError in limit() while the suite stays green - the same failure path the executed c3 guard proof used. Most likely state is a missing executable pin, not a live defect.
evidence: tests/sofa/test_profile.py new hunk: 'return str(default)  # an empty answer accepts the prompt's default'; criterion c3 text 'empty limit answers reuses previous soft/hard from operator.json'; guards c3 mutation 'carried = {}' -> case failed via limit() -> float('') -> ValueError, proof pass (executed); diff does not touch project_config.py:399-402 or prompt().
suggested fix: Record the check, not a guess: read src/sofa/project_config.py prompt()/limit() to confirm empty answers resolve to the shown default, or add a case that answers soft/hard with the empty form and asserts reuse of 20/25; if the real prompt passes the empty string through, that is a separate pre-existing defect on the rerun flow, to be fixed in its own item.
