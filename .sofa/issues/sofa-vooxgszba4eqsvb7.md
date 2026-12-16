---
schema: 1
id: sofa-vooxgszba4eqsvb7
title: Test the binding with (private/"operator.json").is_file() in the hoisted…
type: chore
created: '2026-12-15T12:23:01Z'
author: sofa
source: null
external_ref: sofa:review-finding:542b7c467d258797913a9d72cb633e638249d17cf0a94bac5940d83cdb15e525
links:
- type: discovered-from
  target: sofa-ceebfabc358d02d5f3557fa37c25a0bc
attachments: []
---

Independently found by the review of sofa-ceebfabc358d02d5f3557fa37c25a0bc (pull request #199) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py:465-470 (hoisted check) and :591-594 (ledger-block mirror) vs the chufu reuse path's (private/"operator.json").is_file() at ~:462
scenario: A project has .sofa/ledger.db and no real operator binding, and something has created a directory named operator.json inside the state_dir; sofa init runs.
expected: A binding is a readable operator.json file: a directory in its place is not a binding, so init should refuse with the ledger-without-binding message before any prompt, leaving the ledger pool untouched.
observed: Both the hoisted condition and the ledger-block mirror test Path.exists(), so a directory named operator.json counts as a binding; init runs the full interview and then fails writing operator.json (IsADirectoryError) instead of refusing cleanly. The ledger is byte-untouched either way, and this behavior is identical on main via the pre-existing late mirror.
evidence: Supplied diff context shows the reuse path using (private/"operator.json").is_file() while the hoisted condition (project_config.py:465-470) and the mirror (:591-594) use .exists(); no test covers a directory named operator.json; ruff/mypy clean and the suite is 866/866, so the mismatch is unexercised rather than disproven.
suggested fix: Test the binding with (private/"operator.json").is_file() in the hoisted condition and the ledger-block mirror — ideally one shared helper alongside _refuse_ledger_without_binding — and pin the refusal for a directory named operator.json in tests/sofa/test_project_config_pair_order.py. File as its own work item; it must not hold this pull request.
