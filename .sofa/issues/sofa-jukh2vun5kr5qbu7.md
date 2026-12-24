---
schema: 1
id: sofa-jukh2vun5kr5qbu7
title: Actor/ownership is a plain string in the pin, so any caller can retire or release
  project-owned runs
type: chore
created: '2026-12-24T06:40:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:9bc597fdbf80dc08581952f549a66291
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component ledger · component level
Location: src/diwan/__init__.py:classifier_pin / project_flat_rate_pin
Observed: Authorization to retire, pause-clear, or admit is decided by a string a caller writes into its own submission record; nothing binds `claim_actor` to the caller of the ledger API, so a misbehaving or buggy caller can act as the project controller and retire another actor's in-flight reservation.
Expected: The actor that owns a reservation should come from the calling context (e.g. a parameter on `admit`/controller gate that the ledger validates), and retirement/takeover methods should reject when the recorded owner does not match the authenticated caller, failing closed when the field is missing or malformed.
Evidence: `classifier_pin` and `project_flat_rate_pin` both begin with `pin.get("claim_actor") == PROJECT_ACTOR`; `PROJECT_ACTOR = "sofa-project-controller"` is a public constant importable by any module. The acceptance test `test_an_unowned_or_foreign_actor_reservation_is_left_for_the_operator_and_named` treats pin-supplied actor values as the whole authorization input, and `Ledger.admit` writes `pin` verbatim (`INSERT INTO runs ... pin`).
Suggested change: Pass an explicit `actor` argument to `admit`, `retire_local_attempt`, `cancel`, `abandon`, and the pause-clearing methods; record it server-side on the run and refuse retirement when it does not match the caller's actor. Treat missing or non-string `claim_actor` as foreign (already partially done in tests) and add a regression test for a forged controller actor.
Impact: high · Effort: m · Confidence: medium
Check/sensor: `python -m unittest tests.sofa.test_ledger_wedge_sweep` plus a new negative test: admit a run with a foreign `claim_actor`, then call `retire_local_attempt` from the controller path and assert it refuses without a receipt; `grep -n "claim_actor" src/diwan/__init__.py src/sofa/controller.py`.
Affected paths: src/diwan/__init__.py, tests/sofa/test_ledger_wedge_sweep.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The only authorization signal on a reservation is `pin["claim_actor"]`, compared to the module-level constant `PROJECT_ACTOR`, and the pin is caller-supplied JSON stored on the run. `admit` accepts whatever pin the caller passes, `project_flat_rate_pin` and `classifier_pin` authorize retirement/admission by comparing that string, and `retire_local_attempt`/`cancel` decide whether a run may be taken over based on it. Because any caller can put `"claim_actor": "sofa-project-controller"` in the pin, or route a different `item`'s run through the same ledger, the access check is self-asserted rather than derived from the authenticated caller. The sweep tests show the expected semantics explicitly: an actor that is `None` or `'some-other-actor'` must be left for the operator, while `PROJECT_ACTOR` may be retired. There is no notion of a caller identity passed to the methods, so the check cannot fail closed when the identity is missing or spoofed.
Finding key: pin-claim-actor-self-asserted
