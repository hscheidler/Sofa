# Process Definition

The concrete form of §1a–§1j and §2a–§2d of [requirements.md](requirements.md): one registry of
queues, one registry of steps, the step graph of each process, the gates, the budgets, and the
division of labour between the work-item store and the process runner. Written so that every
under-specified point shows up as a gap instead of being papered over in prose.

Points where the requirements leave a choice are marked **Decision** with the reason. Points the
requirements do not settle are marked **Gap** and collected in §7. The shipped profiles are:

- [process.sofa.yaml](../../config/process/process.sofa.yaml) — the Sofa-native process: 13 queues,
  43 steps, 17 processes.
- [process.mvp.yaml](../../config/process/process.mvp.yaml) — the Chufu Milestone 1 experiment
  profile: 11 queues, 20 steps and 9 processes, the subset Appendix B runs against Chufu.
- [process.spec.yaml](../../config/process/process.spec.yaml) — an overlay that extends `sofa`
  with two design steps and approval gates; it loads as profile `spec`.

The work-item store is the project-owned ottoman store (`src/sofa/storage.py`, plain Markdown
records under `<project>/.sofa/issues/`), not Beads. Labels carry routing; `metadata.sofa`
carries state. The accounting ledger is `<project>/.sofa/ledger.db` (`project_config.ledger_path`).
Skills live under `config/skills/process/` and `config/skills/review/`; the process vocabulary
and effect keys are documented in [config/process/README.md](../../config/process/README.md).

For a visual overview, see [workflow-overview.svg](workflow-overview.svg) (the Lights-out
Software Factory base with Specification-driven development additions and gates marked).

## 1. Queues

A queue is a name, not a data structure: items wait in the work-item store and carry their queue
as a label `sofa:q-<name>`. Queues exist to be measured (§3a, §3b) and to be the subject of
triggers. Graphs below name queues, never positions.

| Queue | Produced by | Consumed by | Goal |
|---|---|---|---|
| `internal-issues` | operators, agents, alarms, CI/deployment adapters, the self-improvement producer; Chufu TODO import in M1 | `internal-intake` (`separate-defects` then `dedupe`) | empty |
| `internal-defects` | `internal-intake` routes distinct defects; `reproduce` returns an unreproducible item here when re-attempting | `internal-defect` (`reproduce` through `plan-tasks`) | empty |
| `internal-enhancements` | `internal-intake` routes distinct enhancements; self-improvement findings | `enhancement` (Sofa: understand-problem through plan-tasks; Chufu MVP: classify through plan-tasks) | empty |
| `refactoring` | scheduled code-review perspectives, file-memory and low-value-candidate promotions, `internal-intake` distinct refactors | `imported-refactoring` | empty |
| `ktlo` | the declared toolchain/BOM/CVE producer, a declared CVE event or a directly filed `ktlo` item | `imported-ktlo` | empty |
| `unreproducible-defects` | `reproduce` signal `not-reproduced` | `unreproducible` (`diagnostic-coverage`, then close unsuccessful) | empty |
| `operations` | `diagnostic-coverage` diagnostic tasks | `operations-planning` (`dedupe` -> `group-operations` -> `classify` -> `define-done`) | empty |
| `ready-for-implementation` | planned tasks released by `plan-tasks`, `operations-planning` (`define-done`), or a classify evidence fast-track; never raw intake entries | `implement` | work-done; empty is fine after checking upstream, rework, operations and gates; `starvation: allowed`, `budget_refusal: pause` |
| `rework` | failed review or merge checks route the same task back; priority urgent | `implement` (resumes at `implement`) | empty, Urgent priority |
| `pull-request` | `implement` after review preparation/referee hand-off | `validate-and-merge` | empty |
| `low-value-candidates` | `classify`/`classify-indirect` disposition `not-worth-it` | scheduled improvement review (`review-low-value-candidates`) | grouped-or-dropped |
| `improvement-review` | the interval trigger (30d by default; 90d can be configured) | `improvement-review` (`review-file-memory` -> `review-low-value-candidates`) | empty |
| `failed-work` | a step past its retry limit, a denied/expired gate, or an unresolvable merge conflict | operator review | operator-review |

The Chufu MVP profile declares the same queues except `low-value-candidates` and
`improvement-review`, and its `operations` queue is declared for the diagnostic rows. The external
queues from the requirements (`external-input`, `quarantine`, `external-defects`,
`external-enhancements`) are not declared in either shipped profile: there is no external tracker
adapter, sanitizer or quarantine (profiles' `absent` block, §3 1a–1e).

**Decision — queue encoding.** A queue is the label `sofa:q-<name>`. The store filters on labels
first-class (`Store.ready_from`/`Store.claim_ready`: status, assignee, required labels, excluded
labels, issue type, open `blocks` prerequisites and stored backoff `metadata.sofa.retry_due`);
metadata is read after an item is selected, never filtered on. Work class is stored in
`metadata.sofa.work_class`, not in a label. Additional labels are routing cursors and control
state:

- `sofa:task-<id>` on child task issues;
- `sofa:next-<step>` on non-first planning/delivery steps — the first step of a process
  (`implement.worktree`, `internal-intake.separate-defects`) is selected by its queue label alone
  and must carry no cursor, and the first-step selector excludes `sofa:step-pending` and every
  `sofa:next-*` label;
- `sofa:step-pending` on a planning item waiting between steps (the dashboard reads
  `sofa:next-<step>` first, then `sofa:step-pending`, else no step);
- `sofa:waiting` while a human decision gate blocks the item, and `sofa:needs-inspection` when a
  controller step is held after repeated failures;
- `sofa:retry:<process>.<step>:N`, `sofa:deferred:<process>.<step>:N` and
  `sofa:planning-rerun:<process>.<step>:N` for retry/deferral counters;
- `sofa:notify` on an expired gate's waiter and `sofa:alarm` on an alarm issue.

`sofa:untrusted` marks work derived from external input that cannot be perfectly scanned for
malicious content; the policy for when and how to process attachments is not defined yet (Gap G17).
The shipped profiles have no external adapter, so internal input is trusted: `metadata.sofa.untrusted`
is the boolean flag enforced by the store/runner (`src/sofa/planning.py`, `src/sofa/runner.py`,
`src/sofa/decisions.py`), and the profile's `sandbox.untrusted_label_inherited: true` carries the
external-input marker through derived work.

**Decision — selection order.** `Store.ready_from` accepts open, unassigned items with the
required labels, without excluded labels, of the requested type when the step keeps a delivery
type filter, with no open `blocks` prerequisite and no future `metadata.sofa.retry_due`.
`Store._order` sorts by integer priority (0 urgent through 4 backlog), then an issue that already
has an implemented or completed child task, then oldest creation time, then the step's attempt
count, then id. Within a dispatch poll the controller serves equivalent steps in
`scheduling.planning_order` first (the emitted map order for a workflow without it); the first
eligible step receives the slot. While any actionable pull-request item exists (open or
in-progress, excluding waiting gates, inspection holds and parked work), the controller skips
steps that start new work — planning, intake and scheduled-producer steps plus
`implement.worktree` — and keeps review, merge and already-started task steps moving, so open
pull requests drain before new tasks are started. When `ready-for-implementation` is empty,
`pull_ready_edge` creates one idempotent pull-intake item for the empty episode so the feeding
graphs refill it.

**Decision — internal enhancements are not a separate process.** `internal-intake` routes an
internal enhancement to `internal-enhancements`; the `enhancement` process then owns its graph.
The Chufu MVP enhancement graph starts at `classify` and runs `classify -> define-done ->
plan-tasks`. The Sofa profile runs the full internal graph `understand-problem -> scope-check ->
design -> classify -> define-done -> plan-tasks`; an out-of-scope result opens a human gate on the
product owner rather than closing the item, because an internal request can be a request to change
the project's scope. No external adapter, reporter or sanitizer is involved (1a–1e are absent).
Internal intake still rejects a record whose source path/revision/body digest does not match the
trusted intake shape and therefore does not run an external adapter (§6).

**Gap G1 — queue ownership.** Nothing states whether a queue is per project or per installation.
Labels live in the project's store, so the encoding above is per project. Multi-tenancy is out of
scope, so this is deferred, but the encoding must not change when it comes into scope.

## 2. Steps

A step has a short id and independent attributes that the requirements' `(sensor)` and `(guide)`
annotations mix together:

| Field | Values | Why it matters |
|---|---|---|
| `mechanism` | `compute` (no model) · `model` | §2d and the A/B experiments measure inferential steps; computational steps have no cost uncertainty |
| `role` | `sensor` (produces a signal: pass/fail/score against a fixed rubric) · `work` (produces an artifact a later step consumes) · `route` (decides the next queue) | A `sensor` output can be aggregated and gamed against; a `route` output changes the graph; a `work` output is judged by later steps |
| `skill` | skill name under `config/skills/process/` or `config/skills/review/`, or `none` for compute | Per-project configuration; the same step id may bind a different skill in a different project |
| `cost class` | a band in [estimate-bands.yaml](../../config/process/estimate-bands.yaml) (`s`, `m`, `l`, `xl`), or `none` for a `compute` step | Selects the step's `budget_class` (`minimal`, `standard`, `generous`) reservation and `max_iterations` (16, 32, 48, 64); risk determines the separate per-task correction cap |
| `retry` | max attempts, delay sequence | `step_defaults.retry` is `{max: 1, delays: []}`; a step override declares `max` and exactly `max - 1` delays in `s`/`m`/`h`/`d` units. Infrastructure retries are distinct from corrective rounds |

`(sensor)` = `role: sensor`; `(guide)` = `role: work` with the Common Activity blurbs appended.
Not every `(sensor)` is `mechanism: compute`, and the registry says which.

### Step registry

The available process skills are listed in
[config/skills/process/README.md](../../config/skills/process/README.md); review perspectives are
listed in [config/skills/review/README.md](../../config/skills/review/README.md). The profile
binds those skills, review perspectives or computational steps; a registry entry for the full
factory does not by itself enable a step in M1.

| id | title | mechanism · role | skill | cost | produces |
|---|---|---|---|---|---|
| `separate-defects` | Route one intake item before deduplication | model · route | `route-work-item` | `s` | mode `category-only`; `work_class`, disposition, evidence |
| `dedupe` | Identify duplicates | model · route | `identify-duplicates` | `s` | decision `unique`/`duplicate`/`unresolved`, duplicate link/close or question |
| `reproduce` | Reproduce the defect | model · sensor | `reproduce-defect` | `m` | reproduction record: status, reason/kind, test reference, scenario, expected/observed and `diagnostic_gaps`; the controller schedules `internal-defect.reproduce` as a delivery step (`implement.Worker.reproduce`) |
| `bisect-blame` | Which change introduced the defect | model · sensor | `bisect-blame` | `m` | `blame` record (decision and evidence); recorded as evidence, does not route today |
| `diagnostic-coverage` | File Operations tasks for diagnostic gaps | model · work | `diagnostic-improvements` | `s` | optional `operations` tasks, bounded by `operator.diagnostic_task_limit`; unreproducible gaps become file-memory observations |
| `group-operations` | Group operations tasks by touched code area | model · work | `group-operations` | `s` | selected open operations task ids, combined touchpoints and grouping evidence |
| `understand-problem` | Find the problem behind the request | model · work | `understand-problem` | `m` | `problem` statement |
| `scope-check` | Is the problem within project scope | model · route | `scope-check` | `s` | `scope_check` `{in_scope, reason}` and evidence; out-of-scope internal items open a human gate |
| `design` | Design the best solution | model · work | `design` | `l` | design text; approval-gated in the `spec` overlay |
| `classify` | Classify, prioritize, estimate | model · route | `classify-work-items` | `s` | assessment: impact, likelihood, severity, change_risk, reversibility, cost_band, priority, source_trust, evidence_strength, disposition, value, basis, rollback; `not-worth-it` parks in `low-value-candidates` |
| `classify-indirect` | Classify work with indirect customer value | model · route | `classify-indirect` | `s` | same assessment fields for refactoring/ktlo/operations with impact forced `indirect` |
| `define-done` | Define done for the issue | model · work | `define-done` | `m` | `design` and `done_criteria[]` with check, expected and artifact (executable checks preferred; acceptance tests before implementation where risk says so) |
| `plan-tasks` | Implementation plan and tasks | model · work | `plan-and-tasks` | `m` | tasks in dependency order with criteria, touchpoints and blocking links; released task issues |
| `scan-toolchain` | Compare tool chain, BOM, CVEs, API contracts | compute · sensor | none | `none` | `writes_to: ktlo` candidates; declared but unimplemented and unscheduled |
| `assess-finding` | Assess one toolchain finding | model · work | `assess-finding` | `s` | finding assessment fields (impact, likelihood, evidence-strength, source-trust, disposition, check, risk); untrusted release notes |
| `group-updates` | Group updates and generate issues | model · work | `group-updates` | `s` | grouped updates and task proposals |
| `gather-statistics` | Statistics over changes and defects | compute · sensor | none | `none` | legacy producer step; not required (scheduled code-review perspectives produce refactoring issues) |
| `generate-refactoring` | Generate refactoring issues and tasks | model · work | `generate-refactoring` | `s` | refactoring proposals with criteria and evidence; the skill powers `file-quality-issue`, the standalone producer is retired |
| `review-file-memory` | Scheduled review of file-memory observations | model · work | `review-file-memory` | `s` | promotions of saved observations and stale IDs; unselected observations stay in memory and consumed IDs are removed |
| `review-low-value-candidates` | Scheduled grouping of rejected low-value candidates | model · work | `review-low-value-candidates` | `s` | complete work-order groups; groups become refactoring intake items and consumed candidates close |
| `scan-retrospectives` | Scan published retrospectives | compute · sensor | none (`PYTHONPATH=src python -m sofa.self_improvement scan-retrospectives`) | `none` | hourly scheduled compute worker: public `.retro.jsonl` learnings aggregated into retrospective memory notes; the historical pure `scan()` contract remains |
| `review-retrospectives` | Weekly review of retrospective memories | model · work | `review-retrospectives` | `s` | scheduled weekly worker: groups accumulated memories into new or existing open issues, removes addressed memories |
| `generate-retrospectives` | Legacy retrospective step name | model · work | `observer-retrospective` | `s` | legacy inert name; superseded by `scan-retrospectives` and `review-retrospectives` |
| `compare-actual-to-estimate` | Compare actual cost against estimate | compute · sensor | none | `none` | findings on cost-band misses; declared in the self-improvement graph, not dispatched in this build |
| `compute-heatmap` | Compute quality heatmap | compute · sensor | none | `none` | `writes_to: internal-enhancements`; declared but unimplemented and unbound |
| `rank-quality-areas` | Rank quality areas | model · work | `review-change-coordinator` | `m` | ranked areas with evidence; declared and unbound |
| `select-review-skill` | Select review perspective | model · work | `review-change-coordinator` | `s` | perspective selection and evidence; declared and unbound |
| `review-quality-area` | Review one quality area | model · work | `review-change-coordinator` | `m` | findings with evidence and deciding check; declared and unbound |
| `monthly-cross-cutting-review` | Monthly cross-cutting review | model · work | `review-change-coordinator` | `m` | cross-area findings; declared and unbound |
| `file-quality-issue` | File quality issues | model · work | `generate-refactoring` | `s` | quality issues or the already-filed item; declared and unbound |
| `worktree` | Create the isolated workspace | compute · work | none (git worktree) | `none` | task workspace |
| `related-tasks` | Tasks the same change could solve | model · work | `related-tasks` | `s` | related task ids and evidence |
| `protect-tests` | Current tests guard against this change | model · sensor | `protect-tests` | `m` | guards (criterion, path, case, wrong_change, optional mutation), verdict; deterministic differential proofs; assertions are never weakened |
| `implement` | Implementation | model · work | `implement-sofa` (Sofa); `implement-chufu` (Chufu) | `l` | edits/change, or a cited no-op acknowledgement; optional bounded `drive_by` observation fixes |
| `referee` | Adjudicate a correction or exception request | model · route | `referee` | `s` | decision `allow_exception`/`retry`/`park`, root_cause, allowed_paths (files, directories or justified globs), optional amended criteria as full `id/kind/check/expected/artifact` definitions preserving intent and assertion strength, instruction; no lifetime round cap — asking the same or nearly the same question twice fails to a human gate with the worktree and branch preserved |
| `check-build` | Run project checks | compute · sensor | none (`project_checks.sofa` or `project_checks.chufu`) | `none` | check results and criterion records; Sofa runs ruff, mypy and the full unfiltered unit suite; failures feed correction |
| `verify-done` | Success against each done criterion | model · sensor | `verify-done` | `m` | integrity `sensors-intact`/`sensors-touched`/`out-of-scope` plus one verdict per criterion (`pass`/`fail`/`unverifiable`) with evidence |
| `verify-quality` | Predict the review verdict | model · sensor | `review-change-coordinator` with checklist `[review-behavior, review-test-evidence, review-readability, review-error-handling]` | `m` | probability (0–1 or null) and checklist evidence; advisory prediction, no threshold configured |
| `review-prepare` | Code review preparation | compute · work | none | `none` | assembled recorded evidence and checklist for the candidate revision; the Coordinator decides whether to open review |
| `risk-audit` | Verify actual change risk and select review perspectives | model · sensor | `risk-audit` | `s` | verified `change_risk` (never below classified), policy-valid perspective subset, reviewers within cap, rationale and evidence; recorded at the reviewed head |
| `adversarial-review` | Adversarial code review, one reviewer per perspective | model · sensor | `review-change-coordinator` (one per assigned perspective) | `l` | reviewer verdicts (`LGTM`/`reject`/`blocked`), change_risk, evidence, finding records; coordinator merges findings by signature and returns one decision |
| `merge` | Merge into the delivery process | compute · work | none (`project_checks.sofa` or `project_checks.chufu`) | `none` | tested revision and results; integrated/merged change or rework/conflict route |
| `merge-conflict` | Resolve a merge conflict with main | model · work | `merge-conflict` | `m` | resolution edits or `rework`/`unresolvable`; output contract and bounded conflict rounds |

### Sensor signals

A `role: sensor` step declares the signals it returns and what each one does. Without that
contract its verdict is prose the runner cannot route on, and the loop that uses it cannot be
shown to converge (§Goedel's Law: convergence needs a clear, machine-verifiable definition of
done). The process profile binds these signals to routes; a signal the profile does not route is
a configuration error (`profile.validate_profile`).

| Sensor | Signals | Route |
|---|---|---|
| `reproduce` | `reproduced` · `not-reproduced` with kind `missing-information` · `environment-mismatch` · `not-in-current-build` | `not-reproduced -> unreproducible-defects`; the model writes a minimal failing test in the task worktree, the runner executes the project checks and derives the verdict from that executed result (not the model claim); an uncollectable or green test gets one informed retry, then parks |
| `check-build` | `pass` · `fail` · `inconclusive` | `fail` feeds correction (or `protect-tests` for a guard/test-only failure); a timeout is exit 124, never a pass; an incomplete or inconclusive result re-enters and is never a pass |
| `protect-tests` | `protected` · `protected-after-additions` · `unprotected-with-reasons` | `unprotected-with-reasons` goes to the referee first; a referee park or a repeated unanswerable question opens a human guard gate with the worktree and branch preserved (it does not park in `failed-work`); the runner derives the verdict from edits, proves each guard deterministically, and never weakens or deletes an existing assertion |
| `verify-done` | integrity `sensors-intact` · `sensors-touched` · `out-of-scope`, then one verdict per `done_criteria` id: `pass` · `fail` · `unverifiable` | The runner reconciles integrity from the implement diff; a criterion counts as met only when a check verified it and its executed record agrees. A failed criterion or contradicted pass returns to correction; `unverifiable` with no failed criterion goes to the referee first (which may repair a malformed criterion binding); only a referee park or repeated question opens a human gate; `sensors-touched` is a hard integrity failure rather than a pass |
| `verify-quality` | profile signals `predicted-pass` · `not-predictable`; the delivery answer carries `probability` (0–1 or null) and `checklist` evidence | Advisory prediction only: no threshold is configured; the Coordinator decides whether to open the adversarial review in `review-prepare`, and a declined review is a correction round |
| `risk-audit` | verified risk level and a policy-valid perspective subset | May not downgrade the classified `change_risk`. A raised actual risk expands the review to the full actual-risk perspective set; a matching/lower risk may narrow the set to the mandatory `review-behavior` + `review-test-evidence` plus selected perspectives within the reviewer cap. The audit is recorded on the task at the reviewed head |
| `adversarial-review` | profile signals `pass` · `fail` · `blocked`; reviewer verdicts `LGTM` · `reject` · `blocked` | A review always decides: `LGTM` accepts, `reject` sends the task to rework with the findings that cause it, and `blocked` or worsening findings opens the human gate, never a pass. Only open findings matter; `reject` requires at least one open in-scope finding of major/critical/unknown severity. Minor/trivial-only findings take a polish pass (fix, re-check, merge without another review). Rounds converge and a finding that survives the rework limit escalates to the human gate (Tenet 4) |
| `bisect-blame` | `blamed` with change id · `not-determinable` | Recorded as evidence in `metadata.sofa.blame`; it does not route or mark a change defective today |
| `merge` | `pass` · `fail`; the Sofa profile also pins a `conflict -> rework` route | `fail` or `conflict` returns to rework; the Sofa profile enters `merge-conflict` for a conflict; `project_checks` results are the merge evidence |

**Decision — `inconclusive` and `blocked` are signals, not absences.** A sensor that could not run
says it could not run. Recording the unknown as a pass is the one way a loop looks like it
converged while nothing was checked, and it is the same rule
[code-review.md](../reference/code-review.md) §9 states ("Where evidence is missing, record an
unknown, not a pass").

**Decision — the severity level chooses the sensor set, not the graph.**
[severity.yaml](../../config/process/severity.yaml)'s `verification_sensors` names a set the
process profile defines (`sensor_sets`); a sensor step in the graph that is not in the set is
skipped for that task, which is not a pass for it. `check-build`, `verify-done` and
`adversarial-review` are always on (`always_on_sensors`), so nothing merges or closes unverified
while effort stays proportional to the change's risk and severity (§Goals) without a second graph
per level.

### Finding records

Review findings are records, not prose: two perspectives that reach the same code must become one
finding, and a rework round must not read a restated finding as new work. Every perspective
reports each finding with these fields; `unknown` is a permitted value wherever noted, and an
absent load-bearing field is a malformed finding:

| Field | Values |
|---|---|
| `id` | `finding-<n>` within this change |
| `cause` | reviewer-declared stable token naming the problem; a restated finding copies the previous round's `cause` from `previous_findings`, and a new `cause` is only for a problem the previous round did not report |
| `signature` | `attribution` + `location` + `cause` — the dedup key; equal signatures are one finding. A previous finding that carries no `cause` is re-stated without one, so its signature falls back to `attribution` + `location` + `scenario` and matches the stored one |
| `location` | `path` with base and head ranges, or `unchanged` for a defect outside the diff |
| `attribution` | `introduced` · `newly-exposed` · `pre-existing-unrelated` |
| `scenario` | input or call sequence that reaches it |
| `expected` / `observed` | the contract or requirement source, and what the code does |
| `evidence` | the check that ran and its output, or `static reasoning` when nothing ran |
| `impact` | how much damage to the customer's workflow when it occurs: `data-loss` · `corruption` · `wrong-result` · `crash` · `build-noise` · `none-observed` |
| `likelihood` | how often it occurs: `always` · `sometimes` · `once` · `unknown` — never invented |
| `evidence-strength` | how firmly the agent established this about the code it examined: `confirmed-by-check` · `static-reasoning` · `hypothesis` |
| `source-trust` | how much the reporter's claim is trusted before it is confirmed in the code: `confirmed-in-code` · `reported-only` · `unknown`. A finding an agent reached on its own has no reporter, so it is `confirmed-in-code` when a check ran and `static-reasoning` otherwise |
| `severity` | the project severity level the classify step matches from `impact` × `likelihood`; `unknown` while `likelihood` is unknown |
| `disposition` | `fix` · `investigate` · `accept-risk` · `defer` |
| `status` | `open` · `addressed` · `follow-up`; only `open` findings force a rework |
| `owner` | the task or end-state criterion it belongs to, or `none` |
| `fix` | the next check or change, or the investigation that would decide |

**Decision — one finding vocabulary, not four.** `impact`, `likelihood` and `evidence-strength`
are the finding's observable evidence and the inputs the classify step matches against
`severity.yaml`'s criteria; they are not a second scale. The
**confirmed behavior / risk / unverified hypothesis** trichotomy in
[code-review.md](../reference/code-review.md) §9 is `evidence-strength`'s three values, and
"material" is a report filter, not a level: a finding is material when `impact` is observed or
`evidence-strength` is `confirmed-by-check`, otherwise it is a lead.

**Decision — two trust notions, never one field.** `source-trust` is how much the factory
believes a reporter before anything is confirmed in the code; `evidence-strength` is how firmly
an agent established something about the code it examined. Both can be low on the same item — a
credible reporter describing an unconfirmed defect — and one field cannot hold both. Severity is
matched from `impact` × `likelihood` only: neither trust value moves an item across the severity
ladder, and no trust value is ever a pass. Findings carry no native priority and no integer
severity: they are classified once they become work items, and only then does `severity.yaml`'s
`effect` apply to them.

## 3. Process graphs

Notation: `→` is a dependency; `⊣` is a route decision with the branch in brackets; a bracketed
gate name is a wait, not work.

### 1a. External input — absent in shipped profiles

```
sanitize ⊣ [rejected -> quarantine with the reason, operator may release | accepted -> external-defects or external-enhancements by type]
```

This graph is the requirements' external-intake design. Neither [process.sofa.yaml](../../config/process/process.sofa.yaml)
nor [process.mvp.yaml](../../config/process/process.mvp.yaml) binds it: there is no GitHub,
Codeberg or Jira adapter, no `sanitize` or `interview` step, no `quarantine`, `external-input`,
`external-defects` or `external-enhancements` queue. The `absent` blocks say so explicitly.
If external intake is added later, sanitization is one step per item, not one per batch;
batching belongs to the runner, intake is rate-limited per reporter with its own budget, and
reporter-originated text and attachments keep the untrusted marker in every later step.

### 1b. External defect or enhancement processing — absent; internal intake runs

```
internal-intake (in internal-issues):
separate-defects -> dedupe
separate-defects ⊣ [clarification-needed -> human-gate | defect -> internal-defects
                    | enhancement -> internal-enhancements | refactoring -> refactoring
                    | ktlo -> ktlo | other -> closed-with-reason]
dedupe ⊣ [duplicate -> closed-duplicate with duplicate link | unresolved -> human-gate | unique -> route by work class]
```

The external 1b graph is not shipped. The active graph in both profiles is `internal-intake`
above. `separate-defects` is category-only; `dedupe` compares wording and scope against the
recent-window item pool, follows duplicate chains to a canonical original, keeps a duplicate of a
closed item open as a recurrence, and routes a unique item by its work class to the corresponding
planning queue (with an evidence/trivial fast-track when applicable). A duplicate is closed
linked to the original with the original's evidence merged; an uncertain duplicate is retried with
a binding referee brief, and a repeated inability to settle parks for review rather than opening an
operator gate.

### 1c. Defect processing

The external 1c graph is absent. The shipped defect graphs are:

```
Sofa internal-defect (in internal-defects):
reproduce -> bisect-blame -> diagnostic-coverage -> classify -> define-done -> plan-tasks -> ready-for-implementation
reproduce ⊣ [not-reproduced -> unreproducible-defects]

Chufu MVP internal-defect:
reproduce -> diagnostic-coverage -> classify -> define-done -> plan-tasks -> ready-for-implementation
reproduce ⊣ [not-reproduced -> unreproducible-defects]
```

`reproduce` runs in the per-issue worktree: the model writes a minimal failing test, the runner
runs the project checks and derives the verdict from that executed result (a test that cannot be
collected or passes is not accepted; one informed retry is allowed, then the item parks). A
model-reported `not-reproduced` carries one of the declared kinds and routes to
`unreproducible-defects`. It writes `reproduction` including `diagnostic_gaps`. The planning-step
`planning.step_context` path also accepts a revision-bound operator/sensor observation, but the
project controller uses the delivery-step implementation above. `diagnostic-coverage` may turn
obvious cheap gaps into costed `operations` tasks with risk and executable criteria, bounded by
`operator.diagnostic_task_limit`; unreproducible gaps are recorded as file-memory observations
rather than forcing a task per gap.

**Decision — `define-done` before `plan-tasks`.** Task criteria derive from issue criteria and
must not contradict them. The runner preserves the pre-implementation tests and their baseline
from protection/definition of done and supplies them to the task worktree and verifier.

**Decision - internally logged evidence fast-tracks intake.** An internal defect filed with a
complete pinned `intake_evidence` object (location, failing sensor/command, expected vs observed,
optional revision) is routed directly to `classify` and, when assessed as plannable, released as
one work-order task with an executable criterion built from that evidence, skipping reproduce,
bisect-blame, diagnostic-coverage, define-done and plan-tasks. A refactoring issue carrying the same
complete evidence (for example from a quality review) is routed to `refactoring` at
`classify-indirect` with the evidence fast-track and released as one work-order task when assessed as
plannable. A `trivial` internally logged item goes directly to `classify` without those intake
tasks. Incomplete or unverified evidence never takes the shortcut (`improvements.intake_shortcut`).

### 1d. Unreproducible defects

The external interview branch is absent (no `interview` step and no external reporter). In both
shipped profiles:

```
unreproducible (in unreproducible-defects):
diagnostic-coverage -> closed-unsuccessful
```

`diagnostic-coverage` on the `unreproducible` process records the reproduction's
`diagnostic_gaps` as file-memory observations for the scheduled review and then closes the issue
unsuccessfully. Nothing forces an `operations` task for an unreproducible defect.

Operations tasks enter `operations-planning` rather than implementation directly:

```
operations-planning (in operations):
dedupe -> group-operations -> classify -> define-done -> ready-for-implementation
```

`dedupe` compares each task against open and recently closed operations tasks; a confirmed duplicate
merges its criteria and parent provenance into the open original and closes with the duplicate link.
`group-operations` folds supplied open operations tasks whose changes touch the same code area into
the current task, unions criteria/touchpoints/parent links and closes absorbed members as grouped.
`classify` uses the project vocabulary to assign an operations priority (diagnostic value, effort,
risk) instead of leaving every task at normal. `define-done` writes the implementation design and
executable criteria for the combined task, then the release moves it to
`ready-for-implementation` (or opens the approval gate for high-risk work). Existing legacy
operations tasks can be moved onto the pipeline entry with `sofa.operations.migrate_operations_queue`.

### 1e. Enhancement requests — internal variant

```
Sofa enhancement (in internal-enhancements):
understand-problem -> scope-check -> design -> classify -> define-done -> plan-tasks -> ready-for-implementation
scope-check ⊣ [out-of-scope -> human-gate]

Chufu MVP enhancement (in internal-enhancements):
classify -> define-done -> plan-tasks -> ready-for-implementation
```

Internal intake skips the external adapter and has no sanitizer or quarantine. Out of scope is not
a silent close: the gate asks the product owner to restate the scope (the request continues) or
reject it (close with the reason). The `spec` overlay adds `approval_gates: [design,
incremental-design]` and gates design steps on operator approval.

### 1f. Implementation

```
implement (in ready-for-implementation, rework — rework resumes at implement):
worktree -> related-tasks -> protect-tests -> implement -> check-build
  -> verify-done -> verify-quality -> review-prepare -> referee
out: pull-request
```

`worktree` creates the isolated workspace; `related-tasks` identifies tasks the same change could
solve; `protect-tests` owns the acceptance tests and guards; `implement` changes production code;
`check-build` runs the configured project checks and then the executable criteria at that head;
`verify-done` judges each criterion; `verify-quality` predicts the review; `review-prepare`
assembles the evidence and lets the Coordinator decide whether to open review; the configured
graph ends at `referee`, which adjudicates a correction/exception request and returns the task to
`implement`/`protect-tests`/`check-build`. The referee is a no-progression cap, not a lifetime budget:
a distinct question may be asked again, while asking the same or nearly the same question twice fails
to a human gate; a `park` decision also opens a human gate with the branch and worktree preserved.
Every automation escalation path (guard-repair stalls, `unprotected-with-reasons`, unverifiable
criteria, rework/review escalation, correction-limit exhaustion) goes through the referee first; the
only direct gates are policy-required approvals (risk/merge) and the referee's own `park`.
On a clean passage `implement.project` sends the task to `pull-request`, where `validate-and-merge`
starts at `risk-audit` (or directly at `merge` after a minor polish pass).

The steps after `check-build` run under a **different model** than `implement`, "to prevent a
lazy model from cheating" (`model_rule` in the profile; the operator binds an implementer and an
independent verifier). Exceeding the configured maximum of failures triggers the referee, a
human gate or parking. "A sensor fails" means a signal listed in §2 Sensor signals that is not the
sensor's pass signal: an unavailable check reports `inconclusive` or `blocked`, which re-enters or
escalates and is never read as a pass.

Input queues: `ready-for-implementation`, `rework` (Urgent). Diagnostic tasks reach
`ready-for-implementation` through `operations-planning` after `dedupe -> group-operations ->
classify -> define-done`.

**Decision - bounded drive-by fixes are part of rework.** File-memory observations whose path is
already in the task's touchpoints and whose severity/effort is small may be folded into the
existing task's rework pass instead of paying a new issue/PR lifecycle. The bound is strict: same
touchpoint files only (new tests allowed), no new public API/config/dependency/schema or
risk-tier increase, at most two observations per pass, and at most 50 changed lines or 10% of
the task diff (`improvements.DRIVE_BY_*`). The runner offers eligible observations, applies the
bounded edits and removes them from memory; anything larger, risky, or requiring design stays in
file memory for the scheduled review.

**Decision — `bisect-blame` runs after `reproduce`, not here.** Bisecting needs the reproduction
scenario, so the step sits in the Sofa defect graph behind `reproduce`. Its output is recorded as
evidence, not a route, and no draft/sensor set binding is required in M1.

**Decision G2 — one corrective-round counter per task.** Failed pre-review checks return to
`implement` in place. Failed review or merge checks return the same task to `rework` with its
workspace and evidence. Each candidate (`work_contract`) correction counts once against the risk
level's `verify_rounds_max`; the initial implementation is not a correction. Guard/test-only
failures are owned by `protect-tests` and use its budget-free repair path, not this counter. If
another candidate correction would exceed the cap, the referee decides; if the referee parks or the
same question repeats without progress, the item opens a human gate with the worktree and branch
preserved for operator direction rather than parking in `failed-work`. Restarts and queue moves do
not refresh the correction counter. An infrastructure, timeout, output-contract or guard/test-repair
failure is not a correction to the candidate.

**Decision — failure taxonomy and retry ownership.** Every failed attempt has one recorded cause:
`provider_pre_inference` (429/5xx/connection or paused pool), `provider_configuration` (401/403/404,
model route/deployment mismatch), `provider_budget` (402, credit or daily budget), `ledger_budget`
(Sofa's own project-ledger hard limit), `provider_timeout` (provider/step deadline),
`output_contract` (malformed or incomplete model reply), or `work_contract` (the candidate failed
checks, criteria, review or integration). Only `work_contract` consumes the task's correction/retry
budget. Retryable provider/timeout/output-contract and local-ledger refusals release the item with no
retry charged and never hold the item. Provider configuration and budget failures fail fast at the
controller/provider level: dispatch pauses and an alarm names the provider fault (including the
provider name and model in the log) instead of retrying every queued item against the same broken
route or exhausted key. A Sofa ledger hard-limit pause is reported separately from provider credit,
naming both the ledger spend/limit and the provider's separate budget in launch diagnostics.

**Decision — output contracts are soft where non-load-bearing and repaired in-session.** The shared
`retrospective` and `handover` blocks are bookkeeping, not the step's load-bearing answer: missing,
blank, wrong-typed or nested fields normalize to `none`, and an off-contract enum normalizes to its
unknown-safe member rather than failing a step. Load-bearing step keys (edits, guards, criterion
verdicts, findings) stay required. When one is missing or semantically incomplete, the runner makes
one more request in the already-open model session with the concrete complaint, keeping the same
messages and worktree context; only a second violation is an `output_contract` failure, which defers
without charging the item rather than discarding otherwise-good work.

**Decision — timeouts recover, never fail the item.** A step or provider timeout is
`provider_timeout`, not a work-item failure. The controller kills the worker, retires the pending
request as interrupted (cost zero), clears any unreconciled-request pause, and returns the item to
its queue with no retry charged and its worktree, branch and recorded progress intact. The retry
resumes the same task and reuses the existing durable/logged context (OpenCode session, research
carry, guard-proof carry, completed review perspectives) instead of starting blind.

**Decision — deterministic differential guard proofs and test ownership.** `protect-tests` owns the
acceptance tests and guards it adds or edits; the implementer owns production code and any new test
file it adds after protection. Ownership is derived from guard declarations, the protection commit
and the diff the review already sees, so no separate ownership metadata is stored. Each guard is
proven deterministically: its case must pass at head and fail on a disposable tree with the
implementation reverted to the protection base while the guard tests stay at head. A model-supplied
`{path,old,new}` textual mutation is an optional fast path only; when it is stale or does not apply,
the runner re-anchors or falls back to the differential proof instead of returning a preimage
correction. The deterministic differential proof is authoritative.

**Decision — guard/test repair has no fixed budget and never parks in `failed-work`.** Guard/test-only
failures — a broken guard definition, a weak/failed/missing guard proof, a stale or unknown guard, an
added test that breaks checks, or a protected-test edit routed to protection — go to the
`protect-tests` owner path. No fixed repair count is configured. The runner judges progress by failure
state: a new state continues repair, while a repeated or oscillating state with no progress goes to the
referee first; a referee park, an amended criterion binding, or a repeated referee question ends in a
human gate with the worktree, branch and evidence preserved. Guard/test-only failures never park in
`failed-work`.

**Decision — `verify-quality` predicts the review, it does not repeat it.** Repeating the whole
adversarial review inside the loop costs more than the loop saves: a loop-back at review level is
the expensive path. So `verify-quality` states a probability that this change would pass
`adversarial-review`, against a checklist of the expectations that decide that review — the
highest-value checks from the review skills, not all of them. The Coordinator makes the judgement
call whether the probability is high enough to open the review at all: a low probability keeps the
change in the implement loop, where another round costs less than a failed review would. The
checklist is a project decision; the step is a sensor because its score feeds that judgement, not
because it gates on a threshold.

### 1g. Pull request validation

```
Sofa validate-and-merge (in pull-request):
merge-conflict -> risk-audit -> adversarial-review -> merge -> closed-successful
routes:
  adversarial-review: { fail -> rework, blocked -> human-gate }
  merge: { fail -> rework, conflict -> rework }
before_merge: human-gate  # legacy declaration required by profile validation; runtime escalations use referee
on_correction_limit: human-gate
merge_queue: absent

Chufu MVP validate-and-merge (in pull-request):
adversarial-review -> merge -> closed-successful
routes:
  adversarial-review: { fail -> rework, blocked -> human-gate }
  merge: { fail -> rework }
```

`risk-audit` is an independent verifier turn after implementation and after any merge-conflict
resolution. It checks the actual diff against the classified `change_risk`, may raise but never
lower it, and selects a policy-valid subset of review perspectives (always keeping
`review-behavior` and `review-test-evidence`). A raised risk uses the full perspective set for the
actual risk; the auditor's verified head is recorded with the subset so `adversarial-review` uses
exactly that selection (`improvements.validate_risk_audit`,
`review_perspectives_for`). The Chufu MVP graph starts at `adversarial-review` and reuses the
profile's risk/severity perspective defaults.

`adversarial-review` returns `LGTM`, `reject` or `blocked` (§2 Sensor signals): `blocked` means a
required perspective or its evidence was unavailable, and it opens the human gate rather than a
second attempt, because the same evidence gap would repeat. The review ends in one verdict for the
change: **LGTM** or **reject** naming the findings that cause it (Gap G13) — a review ending in
prose is a review the graph cannot route on. Findings are scoped: a `pre-existing-unrelated` finding
is an observation filed as a separate work item (or file-memory observation) and is never a reason
to hold this pull request. Rounds converge: a rework round re-checks the open signatures, a round
that finds no worse open finding than the previous round stays in rework, and a round that finds a
new or worsened major/critical/unknown finding escalates to the human gate instead of looping; a
finding surviving two rework rounds also escalates. Rework rounds count against the combined
`verify_rounds_max`, and exhaustion opens a human gate with the branch, pull request and worktree
preserved (`Promoter.review_convergence`, `send_to_rework`).

High/extreme risk or critical severity levels (the `human_gate: required` effect) route through
the independent `referee` first: `decisions.release_task` queues the task with a `risk_approval`
referee request and resumes `worktree` when the referee approves (`allow_exception`) or retries;
only a referee `park` opens the human gate, and approval then resumes `worktree`. Legacy waiting
release-risk gates are moved to the same referee route. When a review requires a human gate, the
task likewise routes through `referee` first (`implement.request_referee` / `Promoter.escalate_review`);
`referee` either returns `allow_exception` or `retry` to implementation/check-build or parks the
question in a human gate with the worktree, branch and evidence preserved. A repeated referee
question opens the human gate directly. The profile still carries and validates the legacy
`before_merge: human-gate` key, but no runtime step consumes it; there is no separate merge-time
gate created from that key. A blocked or worsening review can also open the merge gate, and
approval resumes `merge`.

The Sofa project's checks are lint (`python -m ruff check .`), types
(`python -m mypy src/sofa src/ottoman src/diwan`) and the full unfiltered unit suite on the
candidate revision; merge success is all three passing on that same revision. The Chufu MVP
checks configure with `./c.sh -c -d -s -a`, build `Chufu_Database` with
`cmake --build build --target Chufu_Database`, and run `./b.sh -a -u` without a filter. Record
results locally; no hosted CI gate is part of the M1 metric.

**Decision — no merge queue.** Sofa is small enough that one validated pull request moves through
`merge` at a time: the profiles declare `merge_queue: absent`, `merge` integrates `main` and
re-checks the candidate revision, and a failing merge returns to rework. There is no batch queue
or bisect-batch graph, by design.

### 1h. Internal defects — routing and reproduction

The internal-intake graph (§1b) classifies each trusted internal item. Category-only
classification and deduplication precede the split into `internal-defects`,
`internal-enhancements`, `refactoring`, `ktlo` or a terminal close. Each class then gets its full
assessment, definition of done and task plan in its own process graph (§1c–§1j). A duplicate closes
linked to the original; an uncertain duplicate waits for a human gate. The refactoring classifier
can use evidence in the code cited by the item; it does not depend on the legacy standalone
statistics producer.

No `sanitize`, no `quarantine`, no external adapter and no rate limit are implemented: internal
input is trusted by the intake schema (`source.path`, revision and body digest). `sofa:untrusted`
is the marker for external input that cannot be perfectly scanned for malicious content; the
policy for when and how to process attachments is not defined yet (Gap G17), while internal
`metadata.sofa.untrusted` is the boolean trusted-intake flag enforced by the runner. An item filed
by an agent links to the work item and the step run it came from (`sofa file` supports pinned
`intake_evidence` and `trivial`). The evidence and trivial fast-tracks are described in §1c.

### 1i. Keep The Lights On (KTLO)

```
ktlo-producer (in []):
scan-toolchain -> assess-finding -> group-updates -> ktlo
(declared; not scheduled in this build; scan-toolchain is unimplemented)

imported-ktlo (in ktlo):
assess-finding -> classify-indirect -> define-done -> plan-tasks -> ready-for-implementation
```

`ktlo` is a work class, not an input channel: an operator, an agent, an adapter, a declared CVE
event or the declared scheduled toolchain scan can file the item, and the queue name only says
where it waits. The cause is a label — `sofa:cve`, `sofa:changelog`, `sofa:bom`,
`sofa:api-contract` — never a class name, so a CVE release note and a BOM bump stay comparable in
metrics while remaining distinct work. CVE findings are Urgent (`priority.yaml` overrides); other
findings normal or low. A `ktlo` item that needs code work enters `imported-ktlo` and is measured
by indirect value (`classify-indirect`), keeping its class and cause label through implementation
and review. Release notes are untrusted content (`assess-finding`/`group-updates` grants declare
`untrusted_inputs: [release-notes]`).

The `ktlo-producer` process is declared in [process.sofa.yaml](../../config/process/process.sofa.yaml)
with the `scheduling.triggers` declaration (`cve-match` event and the inert historical producer
schedule), but no trigger engine schedules or dispatches it in this build; `scan-toolchain` has no
implementation. This is an intentional gap for now. The Chufu MVP has only `imported-ktlo`,
starting at `classify-indirect`, with no scheduled producer.

### 1j. Refactoring and improvement review

```
imported-refactoring (in refactoring):
classify-indirect -> define-done -> plan-tasks -> ready-for-implementation

improvement-review (in improvement-review; interval trigger 30d default):
review-file-memory -> review-low-value-candidates -> closed-successful
```

Refactoring production no longer uses a standalone `refactoring-producer`: the scheduled
code-review perspectives (`quality-review-scan` and `cross-cutting-review-scan`) file
evidence-backed refactoring issues into `internal-issues`, which intake routes to `refactoring`,
and file-memory/low-value-candidate promotions can enter the same queue. The legacy
`refactoring-producer`/`gather-statistics` declaration is retired and not required; the
`generate-refactoring` skill remains the writer behind `file-quality-issue`.

**Decision - improvement observations live in file memory, not tracker chores.** Review nit-picks,
research asides and other improvement ideas are recorded as structured observations in the memory
note for the cited source file (`source-file--<path>`, under `.sofa/memory/`) carrying source,
revision, location, scenario/evidence and severity. They do not enter the tracker until the
scheduled `review-file-memory` step promotes a coherent group whose expected benefit clears the
system's measured overhead. The scanner is the only consumer and also removes stale, already
fixed, duplicate or not-worth-doing entries while leaving unselected observations in place for
later reviews. Removing observations keeps the file-memory note file even when it becomes empty, so
additions and removals stay visible in git (`improvements.remove_file_observations`). The
improvement-review process is wired to the controller scheduler: `maybe_fire_scheduled_reviews`
calls `improvements.fire_due_reviews` on the interval trigger's window; the trigger declaration is
an interval of `30d` (monthly by default; `90d` selects quarterly).

Classification and indirect classification resolve facts, measurements, test coverage, cost-band
tradeoffs and internal design choices themselves from the repository, tests, history, memory and
project rules, recording the rejected alternative. A non-plannable answer is retried with the question
as a binding referee brief; a repeated inability to settle after bounded passes parks for review and is
never opened as a waiting operator gate. Only an operator-owned intent or external scope choice, and
the separate-defects scope route, keep the human gate.

**Decision - classification rejects low-value work into a separate candidate queue.** Classification
and indirect classification use a disposition `not-worth-it` when the expected benefit is below the
measured resolution overhead for the estimated work. Such items park in `low-value-candidates` (not
failed-work), and the scheduled `review-low-value-candidates` step groups related candidates into one
complete work-order issue in the refactoring intake only when the combined value clears the threshold;
consumed candidates close. An empty grouping outcome is normal.

**Decision - the value threshold is measured, not configured.** The runner computes a
`value_threshold` snapshot from the ledger's own median runs, requests and cost per completed item
(`improvements.overhead_baseline`). Classification and both scheduled scanners receive that snapshot
as evidence. When the system's overhead rises the bar rises; as it becomes more efficient more work
qualifies. There is no operator-configured ROI constant and no intake/WIP cap in M1; the business
owner controls concurrency and capacity through model request limits. Scanners are rate-limited by
their scheduled interval.

**Decision — refactoring is not valueless, so it is not classified by `classify-work-items`.**
Refactoring's value is indirect: it keeps the development process from slowing down, and it reduces
the defect rate and the risk of later changes. The classification therefore measures that value —
component importance, defect and change density, how much the change makes later work cheaper —
instead of impact on the customer's workflow. This is why the registry has `classify-indirect`, and
why the refactoring generator skill is separate. The scheduled code-review perspectives produce
refactoring issues, and a directly filed refactoring item uses `imported-refactoring`; the former
standalone producer is retired. A full factory reserves funds by class (§1j); both shipped profiles
share one budget pool across classes.

`ktlo` items that need work in the code base join this chain at `classify-indirect` (see §1i): the
same indirect-value judgement, the same definition of done and the same task plan. They keep their
own class and cause label, so a metric that separates refactoring from KTLO does not have to infer
it from the work item's text.

### 2a. Self-improvement

```
self-improvement (hourly scan scheduled by scheduling.retrospectives):
scan-retrospectives -> retrospective memory
(compare-actual-to-estimate is a legacy graph leg; declared, not dispatched)

retrospective-review (in []; weekly scheduled by scheduling.retrospectives):
review-retrospectives -> closed-successful
```

**Decision — hourly retrospective memory and weekly grouped improvement.** `scan-retrospectives`
is a runnable compute worker scheduled every hour by `scheduling.retrospectives` (`1h`). Each pass
reads new `*.retro.jsonl` records under the step logs, aggregates the non-placeholder blurb fields
(`missing`, `wanted`, `friction`, `cost`, `cheaper`) by normalized `step`/`field`/`text` key, and
updates per-learning memory notes under `.sofa/memory/retrospective-learning--*` with occurrence
counts. A project state file records processed record digests, so old step logs can be deleted when
convenient without losing learnings or recounting records. The existing pure `scan()` contract and
`planning.project` finding projection remain available for the historical watermark contract.

`review-retrospectives` (skill `review-retrospectives`) is a model-backed compute worker scheduled
weekly by the same list (`7d`), owned by the `retrospective-review` process. It reads the accumulated
retrospective memories and open issues, identifies the biggest repeated friction, groups related
memories into one issue (creating a new `internal-enhancements` issue or appending evidence to an
existing open issue), and removes the addressed memory notes after the filing succeeds.
`generate-retrospectives` was an incorrect legacy name and is not part of the active workflow:
`scan-retrospectives` handles hourly memory aggregation and `review-retrospectives` handles the
weekly issue review. `compare-actual-to-estimate` remains a declared compute sensor in the legacy
graph and is not dispatched. The Chufu MVP does not declare these processes or schedule 2a.

### Quality scan processes

```
code-quality-heatmap (in []):       compute-heatmap -> closed-successful
quality-review-scan (in []):        rank-quality-areas -> select-review-skill -> review-quality-area -> file-quality-issue -> internal-issues
cross-cutting-review-scan (in []):  monthly-cross-cutting-review -> file-quality-issue -> internal-issues
```

The quality processes are implemented in
[quality.py](../../src/sofa/quality.py) as scheduled compute workers. On the first UTC day of each month:
- `monthly-heatmap` queues `compute-heatmap`, which discovers/loads the project's components, runs the
  existing smell-mapping skills over bounded component slices, writes a project-relative component heatmap
  snapshot and human-readable Markdown/HTML reports under `.sofa/quality/` (committed with the live store),
  and closes successfully without filing work issues.
- `monthly-cross-cutting-scan` queues `cross-cutting-review-scan` right after it. It runs the project-wide
  review perspectives (`review-architecture`, build/release, journeys, privacy, protocol and
  production-operation perspectives) and files the most impactful refactoring improvements as
  `internal-issues` with structured review evidence for fast-track intake.
- `daily-quality-scan` queues `quality-review-scan` at 06:00 each day until the next heatmap; the first
  daily review for a newly generated heatmap fires on the next scheduler tick on that UTC day instead of
  waiting for 06:00, and later components follow at 06:00 on subsequent days. Each run takes the next
  lowest-quality component from the heatmap and runs every component/class/function/file review perspective
  for that component together, persisting progress in `.sofa/quality/review-state.json`; related findings
  can be grouped and deduplicated across perspectives. Each finding is filed as a refactoring issue with
  evidence, or appended to an existing open or in-progress issue only when its title and body wording also
  match; distinct findings at one cited function or location are filed separately, and intake dedupe closes
  semantic duplicates.

Complete review evidence is stored in the issue metadata as `intake_evidence` (and the full review record
under `quality_review`), so refactoring intake can fast-track from evidence the review already produced.
The snapshot is exposed as the `statistics` input of `rank-quality-areas`. On-demand runs use
`sofa quality scan`, `sofa quality report` and `sofa quality review --mode project|daily`. Each scan
also writes a self-contained presentation, `.sofa/quality/report.html`, with the current heatmap, score
and family-density changes since the previous snapshot, growth/decline summaries, trends and component
drill-downs. The report is committed with the live store and rendered through Codeberg Pages at
`https://hscheidler.codeberg.page/Sofa/.sofa/quality/report.html`. The same presentation can be printed
with `sofa quality report --format=html` or regenerated
from the saved JSON with `PYTHONPATH=src python -m sofa.quality_html .sofa/quality/latest.json -o
heatmap.html`; the script can also take a project root or quality directory and selects the previous
snapshot automatically. The three
processes are selected by the default workflow materialized by `sofa init`; Chufu MVP excludes them. The
declared `rank-quality-areas`, `select-review-skill`, `review-quality-area`,
`monthly-cross-cutting-review` and `file-quality-issue` model steps stay as process contracts while the
scheduled review worker performs the orchestration.

### Spec overlay

[process.spec.yaml](../../config/process/process.spec.yaml) extends `sofa` (the `sofa` processes,
steps, budgets and scheduling are inherited) and overrides:

- `internal-defect`: inserts `group-defect-themes` after `diagnostic-coverage` and
  `incremental-design` before `define-done`
  (`reproduce -> bisect-blame -> diagnostic-coverage -> group-defect-themes -> classify ->
  incremental-design -> define-done -> plan-tasks`);
- `imported-refactoring`: inserts `incremental-design` before `define-done`;
- adds steps `group-defect-themes` (model, skill `group-updates`, cost `m`, requires
  `project_memory`) and `incremental-design` (model, skill `design`, cost `l`, requires
  `project_memory`);
- declares `approval_gates: [design, incremental-design]`; `planning.project` opens a design
  decision gate with a `revisit` step for an ungated design answer and records `design_revisions`;
- sets `validate-and-merge.before_merge: human-gate` (legacy declaration retained because profile
  validation requires the key; no runtime gate is created from it — review escalations go through
  `referee` to human-gate or back).

## 4. Gates

A gate is a wait expressed as an issue that blocks its waiters, not an agent that polls. In the
current implementation a gate is a native `gate` issue (`type="gate"`) in the ottoman store linked
as a `blocks` prerequisite to its waiter: `Store.ready` withholds the waiter while the prerequisite
is open, and `sofa.decisions.open_decision` is the single gate constructor. The waiter's
`metadata.sofa.decision` holds the gate id, run, owner, question, deadline, optional `remind_at`,
`escalate_to` and `escalated_at`, optional `design_revision_limit`, state `waiting`, queue, resume,
answer, actor and answer time; the gate issue mirrors the record under `metadata.sofa`.

| Gate | Store type | Deadline | On passing |
|---|---|---|---|
| Interview / clarification / scope / design gate (`ask-the-human`, §1c–§1e, `ask-the-expert`) | native `gate` issue via `open_decision` | `operator.gate_timeout` (`policy.gate_seconds`), computed from the gate's own `created_at` unless a deadline is supplied | Approval resumes the waiter's queue and resume cursor (a first step such as `worktree` gets no cursor), removes `sofa:waiting`, and writes `operator_answer` for the resumed step. Denial parks in `failed-work` with `park_reason`; expiry is coercion to `expired` at the deadline, parks and records a notification + `sofa:notify` (never approves). A `revise` action is accepted only when the gate carries a `revisit` step and stays within the optional `design_revision_limit` |
| Review / merge gate (1g) | native `gate` issue via `open_decision` from `Promoter.open_gate` / `Delivery.gate` | `GATE_SECONDS` (7 days) for the project controller's review gate; the operator `gate_timeout` policy for the experiment path | A blocked review, worsening findings, or a required approval opens the gate; approval resumes the waiting step (`merge` for the review gate, supplying `operator_merge_approved`), denial/expiry parks the waiter and records `pr_reconcile` so the pull-request sweep comments and closes the PR |
| CI checks (1g) | none | — | No hosted CI gate exists in the shipped profiles; `merge` runs the project's local checks |
| Cooldown (1i) | none | — | No timer gate is implemented; the profile declares a `cve-match` event trigger but no trigger engine dispatches it |
| Budget pause (§5) | ledger `pool.paused`, not a gate | provider reset time when reported | Controller skips claiming while paused; `Ledger.resume` clears the pause only for an operator or after an elapsed `reset_at` with no pending request or active run; no automatic unpause timer is wired in this build |

The controller runs `decisions.tick` every `DECISIONS_TICK_SECONDS` (60s) and `refill` calls it
between cycles. `tick`:

- records a due `remind_at` once at `metadata.sofa.reminder` without expiring the gate;
- when a gate has `escalate_to` and its deadline has passed, reassigns the owner to that target
  once (`escalated_at`) and leaves the gate waiting instead of expiring it;
- otherwise expires an overdue waiting gate through `decide(..., "expired", "sofa-deadline", ...)`,
  which parks the waiter and writes the notification;
- replays a terminal decision whose native gate close was interrupted, supersedes a waiting
  decision whose waiter closed or moved past `human-gate`, and repairs a damaged waiting record
  without letting one damaged gate abort the sweep.

`decisions.decide(store, waiter, gate_id, action, actor, answer)` is the single writer of a decision:
it requires the named owner before expiry, refuses a non-owner answer, coerces an overdue answer to
`expired`, appends exactly one decision history record (an identical replay is idempotent and a
conflicting replay is refused), closes the native gate (`store.resolve_gate`), and updates the
waiter labels/cursor. `decisions.answer` resolves a gate id to its waiter and delegates to
`decide`; `sofa.inbox.waiting_rows` lists `sofa:waiting` decisions with id, waiter, question, owner,
state and deadline, and the CLI channel (`python -m sofa.decisions inbox ...`) and stdlib HTTP page
(`sofa.inbox.serve`) share that one answer path. The profile still carries the legacy
`human_gate.channel: beads` wording in its comments; the implemented store is the ottoman gate
record and the decisions/inbox surfaces above.

Decisions and risk approvals are recorded as native Store gate issues and answered manually through the decisions and inbox surfaces (`src/sofa/decisions.py`, `src/sofa/inbox.py`). Release-time risk approvals are adjudicated by the referee first; only a referee park opens one of those gates for the operator.
M2 adds the agent message board (Ask the Expert) and the Workbench inbox over the same decision records; the gate records, owner/deadline/reminder/escalation and one-action answer path are already present in M1.

**Decision — every §4a clause has one named implementation point in M1.**

| §4a clause | implementation point |
|---|---|
| aggregate | `sofa.decisions.offers` reports gated items as blockers and `sofa.inbox.waiting_rows` reads `sofa:waiting` gates across the given projects; one read answers for every open gate the operator owns |
| order | `waiting_rows` sorts by `(deadline, gate id)`; the gate's blocked work item carries its `priority.yaml` rank and the dashboard/offers report blockers. The §4a priority-then-blocked-count screen is not implemented as a shared multi-project sort in M1 (Gap) |
| situation, choices, consequences, link | the gate record holds the question, choices/consequences in the decision/answer path, its owner/deadline and the id of the item it blocks (`metadata.sofa.decision`, gate `metadata.sofa.waiter`) |
| one action | `sofa.decisions.decide` records one decision per gate: a non-owner answer is refused and repeating an answer leaves one record (`tests/sofa/test_inbox.py`, `tests/sofa/planning_conformance.py`) |
| owner, deadline, reminders, escalation | `owner`, `deadline`, `remind_at`, `escalate_to` and `escalated_at` ride on the gate; `human_gate.on_timeout: park-and-notify` parks instead of approving; `sofa.decisions.tick` returns the gate to the escalation owner or marks a passed deadline `expired` |
| who and when | the recorded decision keeps `actor`, `answer` and `at`; `metadata.sofa.decisions` retains the history; `tests/sofa/test_inbox.py` (`InboxAnswerTests.test_inbox_answer_records_actor_and_time`) reads them back |
| channels through adapters | `sofa.inbox.Channel` defines one render/answer view with CLI and HTTP implementations; `sofa.inbox.waiting_rows` is the shared read and `decisions.answer` the shared write. Chat/email adapters and the Workbench screen are M2; `alarms.channels.configured` names channels this build does not deliver |

**Gap G5 — a gate cannot branch on its own timeout.** A gate timeout is a branch, not just an
expiry: the runner owns deadlines through `decisions.tick` and `decide`, marks an overdue gate
`expired`, parks the waiter in `failed-work` and records the notification. The alternate-branch
behavior required by §1d/§1e ("if the reporter does not answer in time, continue with the second
step") is not implemented in the shipped internal profiles; the unreproducible path is an explicit
`diagnostic-coverage` process instead.

## 5. Budgets

| Ledger | Scope | Rule |
|---|---|---|
| Project budget | per period in `<project>/.sofa/ledger.db` (`pool` table) | `operator.soft_limit_usd` and `operator.hard_limit_usd`; `period` is shared with the pool row (profile declares monthly). `Ledger.admit` refuses a run when settled spend plus the step reservation would exceed the hard limit (`HardLimit`, pool paused with `budget-exhausted`); reaching the soft limit records a `soft-limit` event and does not block |
| Work-class reservation | per class where enabled | `process.mvp.yaml` and `process.sofa.yaml` declare one pool `shared-across-all-work-classes`; no per-class reservation is implemented in M1 |
| Intake budget | per reporter, per period | No external intake/reporter budget exists in the shipped profiles (1a–1e absent) |
| Step estimate | per step, before running | cost band from [estimate-bands.yaml](../../config/process/estimate-bands.yaml) maps to `budget_class` (`minimal`/`standard`/`generous`) and `max_iterations`; the band's class selects the operator `budget_classes` tokens/USD reservation pinned in the run (`Ledger.admit`, `Ledger.begin_request`) |
| Step actual | per step run | `Ledger.settle` records actual tokens and cost against the run's route rates; cost is attributed to the run, not to a model; `report`/`status` read the ledger |
| Provider budget | per provider key | Controller `provider_budget` reads OpenRouter remaining credit from the gateway env file (`/api/v1/key`, falling back to `/api/v1/credits` when the key sets no limit), caches it in `provider-budget.json`, and stops dispatch at `budget.exhausted` when remaining is zero; both dashboard and controller startup read and cache it, and a 402 or provider budget fault pauses the ledger with the provider reset time when reported (`provider_fault`, `Ledger.pause`). Provider-budget faults and logs name the provider (`openrouter`) and remain distinct from Sofa's own `ledger_budget` hard-limit pause. |
| Model daily free budget | per free classifier model | `daily_requests` maps extra classifiers to a positive UTC-day request count. `enforce_daily_budgets` counts Sofa's own requests since 00:00 UTC via `Ledger.requests_since`; at the limit it records `model.budget_exhausted` until the next 00:00 UTC (`unavailable_models`); a provider 429 whose body marks the free-tier daily limit records reset from `X-RateLimit-Reset` in the ledger; other 429s defer with exponential backoff (60s doubling to a 300s cap) without charging a retry |
| Sofa's own budget | separate project pool when enabled | Sofa is its own customer; a second project has its own `.sofa/ledger.db` pool. The retrospective producers are scheduled; the legacy `ktlo-producer`/refactoring-producer declarations are not |

**Decision — budget refusal pauses, it never drains.** `ready-for-implementation` is never emptied
by refusal. When remaining budget cannot cover the cheapest ready task, `Ledger.admit` pauses the
pool with `budget-exhausted` and the controller's `ledger_gate` skips claiming so work in progress
does not grow unboundedly. The ledger records a provider `reset_at` when one is reported and
`Ledger.resume` permits a resume after that time (or with an explicit operator), but the controller
does not call `resume` on a timer: an operator/CLI or external caller resumes, or the alarm is the
action the operator takes.

**Decision — an empty `ready-for-implementation` is not an alarm in this build.** Nor is it proof
of completion. The `refill` rule drains eligible upstream work: `pull_ready_edge` fires one
idempotent pull-intake item per empty episode and the controller runs the planning graphs;
`operations-planning` feeds diagnostic tasks to `ready-for-implementation`, and urgent `rework`
enters implementation directly. If only blocked items remain, the
report names their blockers; if nothing remains, report healthy idle. Priority does not age:
low-priority work does not become more important by waiting, high-priority work is not held behind
low-priority work, and `priority.yaml` keeps `starvation.promote_on_age: never`. Age only breaks
ties within one priority band. Inconsistent classification or too many items at one priority is a
prioritization/capacity issue, not a reason to promote by age.

Verified November 2026, LiteLLM:

- Budgets are enforced against spend read from a database, so they need a database (Postgres) in
  this build: a DB-less proxy fails open — `max_budget` is skipped, a warning is logged once at
  startup, and requests keep being served past the limit. Key, team and user budgets are
  unavailable there at all, since virtual keys cannot be resolved without a database.
- The reset time is readable, so unpause can be automatic in principle: `/key/info` returns
  `model_max_budget_usage` with a `budget_reset_at` per modelled budget (ISO 8601 UTC, added in
  v1.107.0), plus a top-level `budget_reset_at` for the overall `budget_duration` budget. The
  Prometheus side is better for the runner: `litellm_remaining_api_key_budget_metric` and
  `litellm_api_key_budget_remaining_hours_metric` per key, and
  `prometheus_initialize_budget_metrics: true` emits them for every key every 5 minutes, so a key
  that is parked still reports its remaining dollars and hours to reset.
  `litellm_provider_remaining_budget_metric` exists only when provider budget routing is
  configured. The controller currently reads OpenRouter `/api/v1/key` for the shared provider
  credit and `gateway.reset_at()` for the LiteLLM reset timestamp; it does not yet poll those
  Prometheus metrics itself.
- A budget window opens with the first request that finished on a model, even a $0 one, and lasts
  `time_period` from that moment — not a calendar boundary. So "monthly" is not the month: pin the
  ledger's period to the reset timestamps, not to the wall clock.
- The exceeded signal has a type but no stable code: `"type": "budget_exceeded"` (429 on an
  internal-user model budget, 401 on an end-user budget, an `ExceededTokenBudget` detail string on a
  key). Match on the type, not the status.
- Budget reservation is on by default: LiteLLM estimates the request's maximum cost from the body
  and the model's pricing, reserves it, and rejects before the provider is called. The estimate uses
  `max_tokens` when present, otherwise a built-in static guess, so the runner declares
  `default_estimated_output_tokens[_per_model]` per key from observed output distributions: an
  under-declaration admits too much concurrent work and overruns the window, an over-declaration
  refuses work the window could have served. Sofa's own ledger reserves per run from
  `operator.budget_classes` and settles from provider usage.
- Multiple windows on one key are supported through `budget_limits` (for example $10/24h and
  $100/30d), tracked and reset independently. That is how a daily guardrail and a monthly ceiling
  are carried at once.
- Models configured with `input_cost_per_token: 0` **and** `output_cost_per_token: 0` explicitly skip
  budget checks entirely, and unpriced models are not treated as free. The earlier local strata
  endpoint was free, so LiteLLM could not stop it and Sofa metered it itself; the current installed
  catalog routes `strata` through OpenRouter with declared rates, while the profile still declares
  the `strata` budget entry as flat-rate with token/iteration metering — Gap G11.
- One budget per (project, provider) as a budgeted virtual key: per-tag budgets exist
  (`/tag/new` with `max_budget` and `budget_duration`) but are Enterprise, so the ledger and its
  per-step attribution stay ours.

Attribution, per §3 of the requirements: issue cost = sum of task costs, task cost = sum of step
runs, waste = cost of failed step runs; a flat-rate subscription's dollars are distributed over
the steps that used it proportional to tokens, and unused quota is waste that is **not** attributed
to a task.

## 6. What the runner must supply

These are features the work-item store does not own by itself; the implementation lives in
`src/sofa/` and the configuration under `config/`. Each line is a component of the thin process
runner described by [config/process/README.md](../../config/process/README.md).

1. **Queue drain and selection.** `Store.ready_from`/`claim_ready_from` filter by
   `sofa:q-<queue>` and the step's cursor/type/exclusions, enforce open `blocks` prerequisites
   and `metadata.sofa.retry_due`, order by priority/started-parent/age/attempts/id, and claim
   atomically through the tracker.
2. **Ordering beyond priority.** Priority is a fixed integer 0–4, so the project's scale is a
   config mapping. Priority is intentional and does not age: a low-priority item never becomes
   more important by waiting, and high-priority work is not queued behind low-priority work. Within
   one priority band, age (oldest first) breaks ties with started-parent/attempts/id; an empty
   `ready-for-implementation` is a normal state in this build, and the runner's job is to run the
   feeding graphs and report why an empty queue stayed empty. Inconsistent prioritization or too
   many items at the same priority is a separate classification/capacity concern.
3. **Budget ledger and pause.** §5 above: the SQLite ledger, reservations and settlements, the
   refusal pause, provider budget checks, and the reset-aware `Ledger.resume` control surface.
4. **Concurrency knobs in the runner contract are listed below.**

| Knob | Where it is read | Documented value | Enforced today |
| --- | --- | --- | --- |
| Ledger slot (`per-item`, not global) | claim query in `sofa/ledger.py` | one active run per item, plus one slot per classifier | yes |
| `scheduling.concurrency.per_project` | read by `concurrency()` in `src/sofa/controller.py` (summed with `classifier` into `SOFA_MAX_WORKERS`), consumed by `Controller.max_workers` = `max(1, env SOFA_MAX_WORKERS or 1)`, which gates the claim loop | Sofa 12; Chufu 1 | yes — worker caps; catalog caps are read separately for route admission |
| `classifier` | `concurrency_limits` in `src/sofa/controller.py`; `Controller.classifier_max` (raised to the size of the configured classification pool) | Sofa 4; Chufu 1 | yes — dedicated classifier slots |
| `per_queue` | `profile.validate_profile` (`src/sofa/profile.py`) | Sofa 12; Chufu 1 | declared and validated only |
| `per_provider` | `profile.validate_profile` (`src/sofa/profile.py`) | Sofa: strata 4, copilot 1; Chufu 1 | declared and validated only |
| `per_resource` | `profile.validate_profile` (`src/sofa/profile.py`) | Sofa: git_host 12; Chufu 1 | declared and validated only |
| `agent_pool` | `profile.validate_profile` (`src/sofa/profile.py`) | Sofa: max 16; Chufu 1 | declared and validated only |
| `max_parallel_requests` | deployment entry in `gateway/strata.yaml` | deepseek 8, glm 8, strata 8, other catalog routes 8 (fallback 1) | controller-enforced per-alias admission; a full alias is reported as `route_saturated` |

Values are taken from `config/process/process.sofa.yaml` (`scheduling.concurrency`: `per_project` 12, `classifier` 4, `per_queue` 12, `per_provider` strata 4 / copilot 1, `per_resource` git_host 12, and `agent_pool` max 16), from `config/gateway/strata.yaml` (`model_list[].litellm_params.max_parallel_requests`: deepseek 8, glm 8 and strata 8; 1 is the fallback only for an entry with no cap), and from `config/process/process.mvp.yaml` (`scheduling.concurrency`: every knob 1, and `profile.validate_profile` requires exactly 1 in that profile).

Every route in the catalog carries its own `max_parallel_requests` cap of 8 (`strata`, deepseek and glm in `config/gateway/strata.yaml`), so the earlier `other deployments 1` claim was wrong: 1 is only the fallback for a deployment entry that sets no cap. The profile's `per_provider` strata value (4) sits below that catalog cap (8), so the profile narrows concurrency and never asks for more than the gateway enforces. Guards: `tests/sofa/test_concurrency_limit_single_source.py` pins this profile-versus-catalog relation, and `tests/sofa/test_concurrency_knob_doc_guard.py` pins this table and paragraph, including a row case that fails if the corrected cap wording is reverted.

`per_queue`, `per_provider`, `per_resource` and `agent_pool` are declared in the profile and validated by `profile.validate_profile`, but the controller does not enforce those profile knobs today: it reads `per_project` and `classifier` through `concurrency_limits` (`concurrency()` sums them into `SOFA_MAX_WORKERS`) and reads the catalog's per-alias `max_parallel_requests` through `route_parallel_caps` for route admission. `concurrency()` falls back to 1 on any exception raised by the profile loader, so a broken profile narrows concurrency instead of widening it.
5. **Triggers.** `src/sofa/triggers.py` parses the statement kinds `interval`, `schedule`, `condition`, `event` and `manual`; an interval missing `every` or a schedule missing `at` is kept as inert and emits `trigger.unconfigured`; duplicate named schedules are refused. Fire keys are idempotent per window (interval window, schedule day/time, condition key, event/manual caller key). `TriggersState` persists fired/paused state and an accepted-but-unfired request outbox in `triggers.json`. The controller implements the ready-empty condition pull, accepts event/manual control requests from the client socket and drains them on the controller thread, and fires the `improvement-review` interval through `maybe_fire_scheduled_reviews`/`improvements.fire_due_reviews`; it also fires the `scheduling.retrospectives` hourly scan and weekly review through `self_improvement.fire_due_retrospective_items`. The `ready-work` and `gate-resolved-or-expired` declarations remain out of the parser's scope and no generic scheduled-process dispatch loop exists; the legacy `ktlo-producer`, retired `refactoring-producer`, `self-improvement` schedule entry and quality-scan schedule/event entries remain declaration-only where noted (§3).
6. **Pause and resume** of a project or the whole installation. The controller's `shutdown` drains active workers and stops taking work; `--force` interrupts worker trees and holds interrupted issues (`sofa:needs-inspection`). A ledger pause stops claiming in `ledger_gate` and is cleared through `Ledger.resume`/reconciliation; `scheduling.pause: manual` is the profile default. No installation-wide pause switch exists in this build.
7. **Step-run audit.** The ledger (`runs`, `requests`, `events` tables in `<project>/.sofa/ledger.db`) records run state, pinned route/model/skill/version, tokens, cost, receipts, error class and pause/hold events. Step transcripts are timestamped JSONL in the private step-log directory (`provider.request`, `provider.response`, `tool.result`, `bridge.*`, `opencode.*`, `worker.error`); a published planning result writes `step-abc.retro.jsonl` beside `step-abc.jsonl`. Traces are local, not uploaded to Langfuse in this project-controller path.
8. **Step configuration.** Which skill, which model, which reasoning effort runs a step. The profile binds each step's skill and route (`project_planner.steps` and `implement.py`/`promote.py` resolve the operator's bound models); the runner validates the JSON answer schema and data contracts per step and records the skill source/hash and workflow version in the step log. `adversarial-review` fans out one reviewer per perspective selected by `risk-audit`/risk and severity (`perspectives_from`, `extra_perspectives_from`, `reviewers_cap_from`), and the coordinator merges findings by `signature` before returning one decision. A skill cannot start agents, so fan-out is runner and process-profile data, never code inside the coordinator skill.
9. **Graph extension at runtime.** Branching on values discovered mid-flight (disposition, severity, risk, reproducibility, duplicate verdict, review findings) comes from the profile's `routes`, `out_by_class`, loop-back and approval-gate definitions and the runner's projection code (`planning.project`, `implement.apply_model_step`, `promote.Promoter`), not from a formula condition.
10. **Gate evaluation loop.** `decisions.tick` is called by the controller every 60 seconds and by the refill cycle; it expires overdue gates, records reminders and escalation, replays interrupted terminal decisions, and supersedes/repairs stale waiting records. `Store.ready` excludes `sofa:waiting` waiters until the gate closes.
11. **Workspace and sandbox lifecycle.** `worktree` creates the task workspace in private operator state; delivery reuses it on rework and removes it on close/park (`implement.cleanup`). Model and compute workers run in a Linux user/PID namespace (`unshare --user --map-current-user --pid --fork --kill-child=KILL`); project checks run inside the configured container/sandbox, with the profile's `sandbox`, `grant_default` and `grants` policy. The Chufu profile requires Linux/container isolation; the Windows host never builds or tests Chufu natively. All git wrappers share a positive-allowlist push guard (`src/sofa/git_guard.py`): only one plain fast-forward push of a branch to one remote is allowed; force flags/refspecs (`+...`), deletions, broad/mirror/tag pushes and direct pushes to `main` are refused (the dedicated store publisher is the sole `allow_main` caller). Commits stage only explicit changed paths and refuse unexpected paths, deletions/renames, binary or unreasonably large changes and amending on main; corrections amend only an unpublished implement commit and append a fast-forward child commit once the branch/PR head has been published; merges with main assert main's changes outside resolver-owned paths survived. Server-side branch protection (main: no force push/delete, PR required; self-hosted `receive.denyNonFastForwards`/`receive.denyDeletes`) is the required defense in depth.
12. **Retry with increasing delays, and the `failed-work` queue.** Profile `retry` ladders define each step's infrastructure attempts and delays. The controller tracks retry/deferral counters in labels (`sofa:retry:<step>:N`, `sofa:deferred:<step>:N`, `sofa:planning-rerun:<step>:N`), defers retryable provider/timeout/output failures without charging the item, bounds deferrals/reruns (`MAX_DEFERRALS = 5`, `MAX_ATTEMPTS = 3`), holds repeated failures under `sofa:needs-inspection`, and routes exhausted work or denied/expired gates to `sofa:q-failed-work`; `remediation.triage_parked` performs a bounded periodic triage sweep of parked work.
13. **Untrusted-input marker** (`sofa:untrusted`). It marks external input that cannot be perfectly scanned for malicious content; skill contracts/MVP profiles carry the marker through derived work. The shipped internal profile has no external adapter and uses `metadata.sofa.untrusted` as the enforced trusted-intake flag. When and how attachments are processed is not defined yet (Gap G17).
14. **Step data contracts.** Every step declares in the profile what it needs (`requires:` — item fields, evidence artifacts such as `reproduction` or `item.done_criteria`, vocabulary blocks, project facts such as `project_memory`). `runner.bundle_for_step` and `planning.step_context` resolve those names against the work item, the ledger/store and operator bindings and inject them into the step; a name the profile cannot resolve fails activation. Skills never open configuration files, so a value that is missing is an error, never a guess; the Project vocabulary block is injected into the relevant planning/classifier steps.
15. **Sandbox, per-step tool and network grants, credential broker, per-platform isolation.** Requirements §6 Security states the rules; the profile's `sandbox`, `grant_default` and `grants` blocks carry the data the runner enforces: a default tool set (workspace fs, sandbox shell) with network denied and credentials none, opened per step through an allow-list; steps that read reporter or untrusted content run with the reduced set — no credentials, no write outside the sandbox; a credential broker outside the sandbox holds the secret and performs the authenticated call for a tool; steps that move information out of the sandbox (`merge`, interview) are gated and protected; output is scanned for secrets before it leaves. Per-platform isolation is explicit: `check-build`, `implement` and `merge` run only inside the Linux container. Grants, the broker and the isolation rule are operator-controlled: a project repository may not name a command, credential source or tool endpoint, so an untrusted config cannot widen a grant.
16. **Measured-threshold records.** Tenet 4 runs empirically first, then replaces a default with a measured value. A measured threshold is not just a number: it is a record — the value, what it measures, the sample size and the setting run it came from, and the condition under which it reverts to the default. The Coordinator owns these records ([work-item-schema.md](work-item-schema.md) §3, `threshold_record`) and updates them from the step-run traces joined to the work item (§6.7); the classifier records the criteria and evidence it matched, which is what a measured threshold is compared against (§6.14). `improvements.overhead_baseline` currently computes a `value_threshold` snapshot (median runs, requests and settled cost per completed item) from the ledger for classification and the scheduled scanners; the general `threshold_record` store is not populated yet and no measured threshold is configured for `verify-quality` (Gap G15).

## 7. Gaps exposed by writing this down

| # | Gap | Where | Status |
|---|---|---|---|
| G1 | Queue ownership per project vs per installation | §1 | Deferred with multi-tenancy; the encoding must stay stable |
| G2 | Correction versus rework | §1f | Settled: in-place pre-review correction; urgent same-task rework after review/merge failure; one risk cap for candidate corrections; guard/test repair has no fixed budget; all automation escalation paths go through the referee first, whose no-progression cap is a repeated question (not a lifetime round limit), and a referee park or repeated question opens a human gate with work preserved |
| G3 | The merge queue as a graph: what a bisected change does, and which queue it returns to | §1g | Closed by decision: Sofa is small; no merge queue is needed. `merge_queue: absent` is intentional and merge runs one validated change at a time |
| G4 | No hosted CI for Chufu | §1g | Settled for M1: local application build and full unit-suite pass on the candidate is merge success; Sofa uses local ruff, mypy and unfiltered unit suite |
| G5 | A gate cannot branch on its own timeout | §1d, §1e, §4 | Partly settled: `decisions.tick` owns deadlines, reminders, escalation and expiry; a timeout parks the waiter rather than implementing the external interview's alternate branch (the interview is absent) |
| G6 | Age-based priority promotion | §3b, [priority.yaml](../../config/process/priority.yaml) | Closed by decision: priority does not age; low priority is not wine, and high-priority work must not wait behind low-priority work. Age only breaks ties in one band; inconsistent prioritization or too many equal-priority items is the separate concern |
| G7 | Budget attribution across flat-rate subscriptions is an estimate, not a measurement | §3 of requirements | Open: flag the estimate in the ledger so experiments do not read it as data |
| G8 | Full-factory steps and producers | §1c-§1j, §2a, quality scans | Partly built: skills and contracts exist for `generate-refactoring`, `bisect-blame`, `understand-problem`, `design`, `assess-finding`, `group-updates`, `observer-retrospective`, `review-retrospectives`, `referee`, `merge-conflict`, `risk-audit`, `scope-check`, `review-file-memory` and `review-low-value-candidates`; `scan-retrospectives` is a scheduled hourly compute worker into retrospective memory and `review-retrospectives` is a scheduled weekly review worker; the monthly `code-quality-heatmap` smell scan/report and the monthly project-wide and daily component quality review scans are implemented (`compute-heatmap`, `cross-cutting-review-scan`, `quality-review-scan`) as scheduled compute workers and produce refactoring issues. The legacy `refactoring-producer`/`gather-statistics` path is retired and not required; `generate-retrospectives` was an incorrect legacy name superseded by `scan-retrospectives` + `review-retrospectives`; `ktlo-producer`/`scan-toolchain` are intentional gaps for now; `compare-actual-to-estimate` remains a legacy declared, undispatched sensor. See [config/skills/process/README.md](../../config/skills/process/README.md) |
| G9 | Different classification outputs | §1b, §1h | Settled: `separate-defects` is category-only; full classification uses `classify`/`classify-indirect`; external scope-check is absent (no external process); internal scope-check runs in the Sofa enhancement graph and is omitted by the Chufu MVP graph |
| G10 | §1j's architecture rules and per-component quality grade are requirements that appear in no active step: they are reviewed on every pull request (`adversarial-review`) and tracked per component through the quality scans | §1g, §1j | Partly settled: `compute-heatmap` produces a monthly per-component smell-quality score and heatmap artifact under `.sofa/quality/`; the review scans turn the heatmap and project-wide review perspectives into evidence-backed refactoring issues; machine-checkable architecture rules and importance weighting remain open |
| G11 | Budget metering across flat-rate or subscription providers | §5 | Open: profile strata is flat-rate with token/iteration metering while the catalog route declares USD rates for ledger reserve/settle; Copilot subscription variants require operator-declared rates. A measured per-request dollar rate table remains unbuilt |
| G12 | A `model · sensor` step had no signal set, so "on failure, send to rework" (§1f, §1g) was undefined and convergence unfalsifiable | §1f, §1g | Settled: signals and routes in §2 Sensor signals; findings are records with a signature (§2 Finding records); the profiles bind both |
| G13 | A review had no decision function, so nothing said what a review decides and the review loop could run for ever | §1g, review skills | Settled: every review returns LGTM or reject-with-findings (or blocked); blocked/worsening/critical findings gate to a person, major/unknown findings rework, minor/trivial findings polish; convergence bounds the loop |
| G14 | Effort-proportional verification: nothing let a low-risk change get less verification than a high-risk one | §2, §5 | Deferred, out of MVP scope: `check-build`, `verify-done` and `adversarial-review` stay on at every level. Proportionality is expressed by the severity's and risk's sensor set, reviewer cap, perspective list and round cap |
| G15 | Tenet 4's "empirical first, measured thresholds later" was never operationalized completely | `classify-indirect`, §2a, `review-prediction`, §5 | Partly settled: `value_threshold` is computed from ledger medians for classification and scheduled scanners; the `threshold_record` concept (value/measure/sample_size/setting_run/revert_condition, [work-item-schema.md](work-item-schema.md) §3) is not populated in a store, and M1 configures no measured threshold for `verify-quality` (prediction plus Coordinator judgement only) |
| G16 | `plan_reviewed_before_implementation` names no step, skill or graph position: no plan is reviewed anywhere, so a level setting the key would fail activation | [config/process/README.md](../../config/process/README.md) § Effect keys, [risk.yaml](../../config/process/risk.yaml), §1c–§1j | Open: deferred with the MVP — no M1 level configures the key. Before any level may set it: add a `review-plan` step to §2 and the processing graphs between `plan-tasks` and `ready-for-implementation`, bind it in the profile, and draft its skill |
| G17 | Untrusted external input and attachments: `sofa:untrusted` marks external input that cannot be perfectly scanned for malicious content; when and how attachments are processed is not defined | §1, §6.13 | Open policy gap only for future external input; shipped profiles have no external adapter and internal intake uses `metadata.sofa.untrusted` |
| G18 | `validate-and-merge.before_merge: human-gate` is a legacy profile declaration with no runtime consumer; profile validation still requires the key | §1g, §4 | Settled by documentation: review escalations route through `referee`, which either returns to implementation/check-build or parks to a human gate; a repeated referee question opens the human gate directly. High/extreme risk approval runs through the referee at task release; no separate merge-time gate is created from `before_merge` |

## 8. Operations runbook

Operator-facing facts a deployment needs. Root README.md keeps its own copy of the Chufu
commands until the cleanup step that owns removing it; this section is the design copy that the
later README cleanup points at.

### 8.1 First run in Chufu

In Bash inside the Linux devcontainer:

```bash
unset -f sofa 2>/dev/null       # only if an older experiment defined a shell function
cd /workspaces/b-tree
sofa init .
sofa import-chufu-todo .        # optional; unchanged entries are reused
sofa status .
sofa launch .
```

`sofa init .` proposes the **Chufu intake and planning** workflow in this checkout (the checkout
path `/workspaces/b-tree` defaults to Chufu; elsewhere `--workflow chufu` selects it
explicitly), confirms the local OpenAI-compatible API base (default
`http://host.docker.internal:8080/v1`), picks a model from its `/models` inventory, and confirms
the decision owner, step timeout, final-answer reserve and soft/hard budget limits. For
`qwen3.8-flash-next-coder-iq1_m`, `sofa init` proposes **600 seconds per step,
including 240 seconds for the final answer**. Both values are configurable for the selected model. Discovery
sends neither an API key nor issue text. `sofa launch .`, not `init`, authorizes processing with
the saved binding. No separate gateway virtualenv or manual ledger setup is needed.
`sofa import-chufu-todo .` explicitly imports actionable `TODO.md` entries into
`internal-issues`; unchanged entries are reused. `sofa init . --workflow sofa` or `--workflow
spec` selects another shipped workflow; `sofa init . --workflow none` gives a database with no
model work.

`sofa status .` reports the resolved workflow, eligible count, active issues and steps, the log
path and health. Active-step and planner-health model labels resolve historical gateway aliases
through the installed catalog to the configured upstream models (for example
`deepseek/deepseek-v4.1-flash-1214` and `subquadratic/subq-savant-1.5`), while ledger history and
internal route/deferral keys keep the stable aliases. `sofa shutdown .` stops taking new work,
names the active steps and waits for them; Ctrl-C while waiting (or `--force`) cancels the
remaining worker trees and holds interrupted issues for inspection. Once shutdown begins, other
calls report `shutdown in progress`.

### 8.2 Controller log and step transcripts

To choose log destinations:

```bash
sofa launch . -v --step-logs "$HOME/sofa-logs/steps" --controller-log "$HOME/sofa-logs/controller.log"
```

Both paths are optional and relative paths use the caller's current directory. Missing directories
are created. Choose a step directory other users cannot write to and a private, regular controller
log (new files use mode `600`). `-v`/`--verbose` sends startup progress to stderr; successful launch
JSON stays on stdout. A fresh launch renames the previous controller log to
`<logfilename>.YYYY-MM-DD` (UTC, adding `.1`, `.2`, etc. on collision) and starts the new one with a
`controller.startup` banner naming the installed build ID and the kernel, Python, SQLite, PyYAML,
Git, OpenCode and `unshare` versions. Symlinked paths and managed data locations are refused.

`sofa status .` reports `log` (controller activity), `step_logs` (attempt files), and
`active_steps[].step_log` (the file to follow now). A running quality scan is reported under
`quality_scan` with its process id, revision, last progress message and update time, whether it
was started by the monthly schedule or by `sofa quality scan` on the command line. In the devcontainer:

```bash
status=$(sofa status .)    # still prints JSON when a health check fails
tail -F "$(jq -r .log <<<"$status")"
step=$(sofa status . | jq -r '.active_steps[0].step_log // empty')
if [[ -n $step ]]; then tail -F "$step"; fi
```

The controller logs claims, starts, completions, retries, hold/defer events, idle periods,
shutdowns, failures and returned retrospectives. Each model attempt gets its own timestamped JSONL
transcript in the step directory: `provider.request` for the prompt, `provider.response` for the
answer and reasoning, `tool.result` for each command's exit status and bounded output, and
`bridge.*`/`opencode.*` records for the local bridge and session. A follow-up request carries
`history_from`/`prefix_messages` (and `tools_from` when unchanged) for the unchanged prefix. When a
planning result is published its retrospective is written beside the same transcript, so
`step-abc.jsonl` gets `step-abc.retro.jsonl`. Retries have their own transcripts; attempts without a
result have no retrospective. By default logs stay in `<project>/.sofa/logs/` (ignored by Git), not
committed; they include full issue text and model output, so treat them as sensitive. Sofa does
not upload logs or prune old controller archives, transcripts or retrospectives.

### 8.3 Where files live

| Location | Contents |
| --- | --- |
| `~/devtools/bin/sofa` | Installed executable; no staging-directory symlink |
| `~/devtools/libexec/sofa/` | CLI implementation and private Python dependencies |
| `~/devtools/share/sofa/` | Workflow templates, skills, model defaults, process profiles, gateway catalog and vocabularies (under `config/`) |
| `<project>/.sofa/project.json` | Project settings; can be committed. `init` never stages or commits files. |
| `<project>/.sofa/issues/` | Project-owned ottoman issue store (Markdown records) |
| `<project>/.sofa/ledger.db` | Project-local accounting ledger (ignored by Git) |
| `<project>/.sofa/memory/` | Committed project memory notes, including file-memory observation notes |
| `<project>/.sofa/logs/` | Default controller log and per-attempt step logs (ignored by Git) |
| `$XDG_STATE_HOME/sofa/projects/<id>/` | Private operator state: `operator.json`, `classifier-gateway.key` when used, `triggers.json`, `provider-budget.json`, worktrees/source git, traces and session homes; defaults under `~/.local/state` |

`workflow` in the project config can be `shared:chufu-intake.json`, `shared:sofa-native.json`,
`shared:spec-driven.json`, or a JSON filename relative to `.sofa/`; a custom workflow may `extends`
a shared template and select `processes` with `include`/`exclude`. `skills` maps skill IDs to files
under `.sofa/` or `shared:<skill-id>`; an empty mapping uses installed skills. `models` names the
approved planner, a local JSON file or `shared:static.json`; it may also carry `verifier`,
`providers`, `pools`, `classifiers`, `daily_requests` and `escalation`. Project settings cannot
authorize a new network endpoint. Concurrency knobs stay as documented in §6 item 4, including
`scheduling.concurrency` and `per_provider`.

### 8.4 Classifiers, pool models and daily budgets

The workflow chooses the step; the controller assigns different ready issues to idle models for
`internal-intake.separate-defects` when a classification pool is approved. The local planner has
one slot. To propose another classifier in the project model declaration, add a `classifiers` list
beside `planner` and `providers`. Each entry must already be registered under
`providers.openrouter` and have an installed zero-price deployment with fallback disabled. An
omitted or empty list keeps single-worker behavior. Catalog registration is not approval.

For a project where the operator wants hosted classification (extra pool members or the Sofa
workflow), run `sofa init . --workflow chufu` (or `--workflow sofa`) to review the selected models
and bind the operator-managed local LiteLLM gateway. That gateway must serve the installed aliases,
expose `/v1/models` and return `x-litellm-model-id` on completions. Sofa does not start the
gateway; `sofa gateway up/status/down` are separate operator controls. For an authenticated
gateway, place a scoped LiteLLM client key in `classifier-gateway.key` beside the private
`operator.json`, readable only by the operator (mode `600`); Sofa sends it only to the selected
gateway. Changing the list requires fresh approval, and the project file cannot change the gateway
endpoint.

`sofa status .` reports registered catalog entries under `health.planner.registered_providers`;
they are catalog entries, not fallbacks and not a claim that the gateway is running. Only
`internal-intake.separate-defects` uses the additional slots. An unavailable pool member is shown
under `unavailable_models` and checked again after a minute; it does not take down a healthy peer.

A project's `.sofa/project.json` may set `gateway_optimizer` to `speed` (the default when absent)
or `cost`. Sofa attaches OpenRouter provider preferences to each gateway request while preserving
the catalog row's `allow_fallbacks` and `max_price` constraints. `cost` sorts by `price` so the
cheapest offer is chosen even when slower; `speed` sorts by `latency` for ordinary prompts and by
`throughput` when the estimated input context reaches 32,768 tokens. The dashboard Settings
Paths and project dropdown updates the setting through `/api/control`
`set-gateway-optimizer`. The setting is per request, so the shared machine-level gateway honours
each project independently; it currently assumes one selected model per pool.

OpenRouter limits `:free` models per UTC day (50 requests, or 1000 once at least 9 credits have
been purchased) across every key on the account. Set the limit for a pool member beside
`classifiers`:

```json
"classifiers": ["nvidia/nemotron-3-ultra-550b-a55b:free"],
"daily_requests": {"nvidia/nemotron-3-ultra-550b-a55b:free": 50}
```

Sofa counts the requests it sent to that model since 00:00 UTC. At the limit it stops offering the
model work until the next 00:00 UTC (`model.budget_exhausted`; `sofa status` lists it under
`unavailable_models`). Sofa can see only its own requests, so the count is a lower bound; the
provider stays authoritative. A 429 whose body says `limit_source: openrouter_free_tier_daily`
means the budget is spent, whoever spent it: Sofa treats the remaining budget as zero until the
reset time in `X-RateLimit-Reset` and records that in the ledger, so a restart does not probe
again. Any other 429 (per-minute, upstream capacity) keeps the deferral retry with backoff: the
first wait is one minute, then it doubles up to a 300-second cap, and the deferred attempt is not
charged a retry. Changing `daily_requests` changes the workflow version; drain and relaunch to
apply it.

### 8.5 Install prerequisites

On Linux, run `python3 src/install/install.py --prefix "$HOME/devtools"` from the Sofa source tree
using Python 3.10+ with PyYAML, then put the prefix's `bin` on `PATH`. The controller requires Git,
`unshare` with user/PID namespaces, and OpenCode for model workflows. Offline source inspection
requires Bubblewrap (`bwrap`, with `--disable-userns` support), `prlimit`, `sed`, and an `awk`
implementation inside the Linux devcontainer (Debian packages: `bubblewrap`, `util-linux`, `sed`,
`git`, and `gawk` or `mawk`). Launch checks that the isolated shell can run `sed`, `awk` and `git`
and redirect to `/dev/null`. If isolation is unavailable, launch reports the failed check; Sofa
never falls back to running a command in the live checkout.
