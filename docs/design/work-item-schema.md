# Work Item Schema

Companion to [Requirements.md](Requirements.md). Defines the metadata every
issue, task, and step run carries, split into three parts: what Beads (v1.3.4,
verified November 2026) pre-defines, what Sofa must define on top, and what
lives outside the tracker. Field names in italics are Beads fields.

## 1. Pre-defined by Beads

| Beads field | Notes | Requirement it covers |
| --- | --- | --- |
| *id* | hash-based (bd-a1b2), hierarchical children (.1, .2) | stable unique IDs; no collisions when several agents create items at once |
| *title*, *description*, *notes* | | item content |
| *design* | free text | "Design the best solution" output (1e, 1h) |
| *acceptance_criteria* | free text | machine-verifiable "done" definition; structured form in Sofa metadata (below) |
| *status* | open → in_progress → closed; *close_reason*, *closed_at*, *closed_by_session* | item lifecycle and closure records |
| *priority* | integer 0–4, fixed scale (P0 critical … P4 backlog) | Priority; per-project names map onto 0–4 in project config — Beads cannot carry project-specific scales |
| *issue_type* | bug, feature, task, epic, chore; custom types via types.custom | work class: defect=bug, enhancement=feature, refactoring, ktlo and operations are custom types (`types.custom`); the class is one value, its cause is a label, never a type |
| *labels* | flat strings | routing labels; security labels go to metadata (below), labels carry no provenance |
| *assignee*, *owner* | | claimed-by record |
| *estimated_minutes* | time only | estimate; dollar cost bands go to metadata |
| *created_by*, *created_at*, *updated_at* | | audit entries at item lifecycle points; full audit trail comes from the Dolt-backed history |
| *due_at*, *defer_until* | defer_until hides an item from `bd ready` | gates with time limits; parking |
| *external_ref*, *source_system* | e.g. gh-9, jira-ABC; in M1, Chufu TODO entry identity and import source | tracker sync or repeatable local import without duplicating an issue |
| *dependencies* | blocking: blocks, parent-child, conditional-blocks, waits-for; non-blocking: related, tracks, discovered-from, caused-by, validates, supersedes; graph links: relates-to, duplicates, replies-to | §Work Items relationship types: blocking, parent/child, discovered-from, related, duplicate-of, superseded-by all map; cycles are rejected at write time |
| gates | `--type=gate`, await-type: gh:pr, gh:run, timer, bead, manual | §Terminology "Gate" — a gate is an issue wired into the dependency graph; gh: awaits need a Codeberg adapter |
| *comments* | | message-board threads stored on the work item |
| `bd remember` | memory entries | project memory (MVP-grade; §7 discipline is separate) |
| *metadata* | validated arbitrary JSON | the extension point: all Sofa fields below |
| Formulas | TOML/JSON workflow templates | process templates; compare against the bespoke runner before adopting |

## 2. Defined by Sofa (inside Beads *metadata*, key `sofa`)

The runner validates this JSON semantically at create and update time; Beads
only checks well-formedness. A missing or malformed block is an error: the
item is not offered for work.

Validate against the **current step**, not fields that only a later step can produce.
A fresh TODO bead needs its source reference, source text, `schema_version` and
`sofa:q-internal-issues`, not a guessed work class, severity or estimate. Ready tasks
need classification, cost, risk, priority, dependencies and verifiable done criteria.

```json
"sofa": {
  "work_class":   "defect | enhancement | refactoring | ktlo | operations",
  "disposition":  "assessed | clarification-needed | evidence-needed | context-only",
  "severity":     { "level": "<config vocabulary name>",
                    "impact": "damage to the customer's workflow when it occurs",
                    "likelihood": "always | regular | rare | once | unknown | not-applicable",
                    "evidence": "reproduction id or reporter statement",
                    "source_trust": "confirmed-in-code | reported-only | unknown" },
  "risk":         { "level": "<config vocabulary name>",
                    "factors": ["touchpoints", "components", "test coverage"],
                    "reversibility": "readily-reversible | coordinated | one-way | unknown | not-applicable",
                    "rollback": "restoration action, affected state/consumers, evidence and residual effects" },
  "cost_estimate":{ "band": "<config band name>", "basis": "scope evidence" },
  "budget":       { "max_cost": 0.0, "max_iterations": 0, "currency": "USD" },
  "actual_cost":  { "dollars": 0.0, "tokens": 0, "waste": 0.0 },
  "untrusted":    { "label": true,
                    "inherited_from": ["work-item id or step-run ref"] },
  "done_criteria": [ { "id": "dc-1", "kind": "executable | checklist",
                       "check": "command or assertion", "owner": "task id" } ],
  "reproduction":  { "status": "reproduced | missing-information | environment-mismatch | not-in-current-build",
                     "scenario": "command or minimal input set", "test_ref": "test that acts as the sensor",
                     "environment": "os, compiler, build flags, version under test",
                     "observed": "outcome", "expected": "outcome with its source",
                     "protected": true, "questions": [ "what the reporter must answer" ],
                     "external_info_used": false },
  "diagnostic_gaps": [ "missing log field, metric, or contract assertion" ],  # consumed by diagnostic-improvements
  "findings":       [ { "id": "finding-1", "signature": "attribution + location + scenario or criterion",
                        "...": "remaining fields per Process Definition.md §2 Finding records" } ],
  "step_runs":    ["trace-ref …"],
  "links":        { "pull_request": "url or external_ref" },
  "schema_version": 1
}
```

Rules:

- `actual_cost` follows the §3 accounting rules: task = sum of step runs,
  issue = sum of tasks, waste = cost of failed step runs; counters are
  maintained by the Coordinator in a ledger, mirrored here for display.
- Persist the task's process version, workspace reference, correction count, any outstanding
  Beads decision and the candidate revision with its build and full unit-test outcome. These
  records and the ledger must still agree after recovery; a move to `rework` is not a new task.
- `untrusted.inherited_from` is set at creation; every derived item copies it
  (label inheritance, §6). Trusted internal items omit the block.
- `done_criteria` entries are linked in Beads with the `validates` dependency
  type to the test that encodes them; the implementing task's step cannot
  change those tests (§1f protected-path rule).
- `findings` live on the change record, not on the defect: review perspectives
  report them against the contract in [Process Definition.md](Process%20Definition.md)
  §2 (Finding records), and the runner merges by `signature`. A rework round
  re-checks the open signatures instead of recounting restated findings as new work.
  A finding stays in this block until the operator or the owner files it as a work
  item; only then does it get a Beads *priority* and a severity `effect`.
- Two trust notions, two places: `severity.source_trust` says how much the factory
  trusts what a *reporter* claims before it is confirmed in the code; a finding's
  `evidence-strength` says how firmly an *agent* established something about the code
  it examined. `severity.impact` × `severity.likelihood` decide the level; neither
  trust value moves it, and neither is ever a pass.
- `reproduction` is written by the reproduce step (1c, 1h) and is the input to
  `diagnostic-improvements`: that skill also runs on a *reproduced* defect when
  `external_info_used` is true, because the factory needed information its own
  diagnostics do not produce. `diagnostic_gaps` are recorded, never filed as
  items, by the reproduce step.
- `severity`, `risk` and `cost_estimate` levels must exist in the project's
  vocabulary configuration; classifying against a level whose definition has
  no criteria is an error.
- Classification disposition is not work class or priority. A decision that
  would change a rating leaves that rating `unknown`; retain the alternatives
  and deciding question with the assessment. Numeric prefixes are for
  [sortable report displays](Project%20Configuration/README.md) only. Neither
  unknown nor a prefix is a writable native Beads priority.
- In M1.3, `sofa.assessment` is the frozen classification for the planning
  cursor: vocabulary keys plus the value, scope/measurement basis and rollback
  evidence. Tasks retain this assessment, the originating run, parent and
  exact `required_links` (including native `validates` edges to criterion
  records). A criterion carries both the check and the expected result. The
  coordinator checks those links and the parent's plan again before claiming.
- A `sofa.decision` identifies its native manual gate, owner, deadline, question
  and resume cursor. Resolutions retain the actor, answer and time in decision
  history; a timed-out waiter also has a durable notification for its owner.

## 3. Outside the tracker

| Data | Home | Link |
| --- | --- | --- |
| step-run traces: prompts, model, skill version, tokens, cost, outcome, per-sensor scores | trace database (Langfuse + local ledger) | *metadata.sofa.step_runs* |
| audit log of gated actions, approvals, security violations (agents cannot modify) | Sofa audit log | audit entries reference work-item ids |
| budgets: levels, reset periods, soft/hard limits | Coordinator counters | budget limits mirrored into *sofa.budget* per item |
| human decisions and approvals | manual Beads gates in M1; M2 inbox over the same records | owner, deadline, decision, actor and time on the affected item |
| agent message board (M2) | Beads *comments* on the work item | runner posts and reads |
| project memory entries | `bd remember` (MVP); §7 repository later | entry records source task and step run |
| measured-threshold records | Coordinator counters; joined to the work item and the traces | the classifier and review steps read the current value; the Coordinator writes it |

A measured threshold is not a bare number — it is a `threshold_record` the
Coordinator updates from step-run traces (§Process Definition.md §6.16):

| Field | Meaning |
|---|---|
| `value` | the number now in force (a `verify-quality` prediction cut, a reviewer cap, a promotion age, a per-step cost reservation) |
| `measure` | the quantity it measures, and the observable it is read from, so a later comparison is like-for-like |
| `sample_size` | how many step runs it was measured over; below a configured minimum it is still the default, not a decision |
| `setting_run` | the experiment or ledger range that set it, so the value can be traced to the runs that produced it |
| `revert_condition` | what returns it to the empirical default — a stale `setting_run`, a shrinking `sample_size`, or a step whose criteria changed |

A threshold with no `threshold_record` is an empirical default: Tenet 4 runs
empirically first, so M1 carries none of these set from measurement, and the
absence of a `revert_condition` is what marks a value as still a default rather
than a decision.

## 4. Open decisions

- Priority scale: map project names to 0–4 in configuration (done in
  [Project Configuration](Project%20Configuration/priority.yaml)). Priority is intentional and
  does not age: low-priority items do not become more important by waiting, and higher-priority
  work is not held behind lower-priority work; age only breaks ties within one priority band.
- Gate deadlines and escalation policy for `--type=gate` issues: Beads gates
  have no timeout semantics beyond `timer`; deadline behavior stays in the
  runner.
- Codeberg has no gh: await adapter. M1 records local build and full unit-suite success,
  not a hosted PR/CI result.
