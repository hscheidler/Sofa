---
schema: 1
id: sofa-qlepp77dop25ytjw
title: File as its own work item, never part of this pull request. Deciding question…
type: chore
created: '2026-12-12T22:01:50Z'
author: sofa
source: null
external_ref: sofa:review-finding:c02b8d696d16e8717eda1e69963f6b9def5343799aa3162570c89a180c2f62d0
links:
- type: discovered-from
  target: sofa-0143e3f9f68f46400d2d224407bc513d
- type: blocks
  target: sofa-ewjmq22cebslq35g
- type: blocks
  target: sofa-hkfoogdw466og4hn
attachments: []
---

Independently found by the review of sofa-0143e3f9f68f46400d2d224407bc513d (pull request #62) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py initialize_config, ledger-existence block (~line 477-483 at head)
scenario: Operator starts a fresh `sofa init`; the process dies (kill, power loss) after Ledger.create(db, soft, hard) but before write_json(operator.json). On rerun, db.exists() is true so the sizing block is skipped and no refusal is raised; operator.json is written from the new answers while the ledger pool keeps the interrupted run's sizing.
expected: A ledger that exists without its operator binding is refused with a named restore instruction (mirroring the existing 'operator binding exists but ledger is missing; restore it before running'), or the state is documented as supported with its recovery, so pool and binding can never be written from two different answered pairs.
observed: The rerun succeeds silently; the ledger pool retains run-A's soft/hard while operator.json records run-B's answers, so the enforced spending authority can differ from the operator-approved binding with no error naming it.
evidence: Diff of initialize_config at head: `if not db.exists(): if (private/"operator.json").exists(): raise ValueError(...); Ledger.create(db, soft, hard)` followed later by write_json(operator.json) — a two-write sequence with a paired-state check in only one direction. Static reading of the supplied diff; not executed. The unpaired-state skip is identical on main at base and the task scope explicitly said to keep this block unchanged, so it is not caused by this change; the change instruction 'Keep reused-operator.json path (project_config.py:429-430) unchanged' was honored.
suggested fix: File as its own work item, never part of this pull request. Deciding question to record: is a ledger-without-binding a supported rerun state? The rerun path tolerates a missing binding elsewhere (`existing.get("skills", {}) if isinstance(existing, dict) else {}`), so confirm intent before adding the mirror refusal `ledger exists but operator binding is missing; restore it before running` beside the existing check, or instead document the delete-ledger-and-re-init recovery. Minor per the severity scale: a broken secondary path (interrupted-init recovery) with rare occurrence and localized blast radius; workaround exists (delete the ledger and re-init).
