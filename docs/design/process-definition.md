# Process Definition

The concrete form of §1a–§1j and §2a–§2d of [Requirements.md](Requirements.md): one registry of
queues, one registry of steps, the step graph of each process, the gates, the budgets, and the
division of labour between the work-item store and the process runner. Written so that every
under-specified point shows up as a gap instead of being papered over in prose.

Points where the requirements leave a choice are marked **Decision** with the reason. Points the
requirements do not settle are marked **Gap** and collected in §7. The subset the MVP runs is
encoded in [Project Configuration/process.mvp.yaml](Project%20Configuration/process.mvp.yaml).

## 1. Queues

A queue is a name, not a data structure: items wait in the work-item store and carry their queue
as a label `sofa:q-<name>`. Queues exist to be measured (§3a, §3b) and to be the subject of
triggers. Graphs below name queues, never positions.

| Queue | Produced by | Consumed by | Goal |
|---|---|---|---|
| `external-input` | GitHub/Codeberg adapter (compute) | 1a | empty |
| `quarantine` | 1a rejects content | operator, then release or discard | empty |
| `external-defects` | 1a, 1d (reporter answered) | 1c | empty |
| `external-enhancements` | 1a | 1e | empty |
| `internal-issues` | operators, agents, alarms, CI and deployment adapters, 2a; Chufu TODO import in M1 | 1h classification and deduplication | empty |
| `internal-defects` | 1h routes distinct defects | reproduce, then classify and plan | empty |
| `internal-enhancements` | 1h routes distinct enhancements; 2a writes in the Sofa-self project when enabled | 1e (internal variant) | empty |
| `unreproducible-defects` | 1c, 1h | 1d | empty |
| `ready-for-implementation` | planned tasks from 1c, 1e, 1h, 1i or 1j; never raw TODO entries | 1f | may be empty when work is done; budget refusal pauses, see §5 |
| `rework` | 1g review or merge-check failure | 1f resumes the same task | empty, `Urgent` priority |
| `operations` | 1c diagnostic coverage, 1d | 1f | empty |
| `ktlo` | scheduled scan (compute), CVE event trigger, or a `ktlo` item filed directly by an operator, an agent or an adapter | 1i, then 1j for the work in the code base | empty |
| `refactoring` | scheduled statistics, external triggers; classified internal refactors in M1 | 1j or M1 `imported-refactoring` | empty |
| `pull-request` | 1f | 1g | empty |
| `low-value-candidates` | 1c/1e/1h/1i/1j classification when benefit is below the measured overhead floor | scheduled improvement review (1j) | grouped-or-dropped |
| `improvement-review` | the scheduled interval trigger (monthly by default, quarterly optional) | 1j memory/candidate review | empty |
| `failed-work` | any step past its retry limit | operator review | empty |

**Decision — queue encoding.** A queue is a label, not metadata. `bd ready` filters labels
first-class (`--label`, `--label-pattern`, `--label-regex`, `--exclude-label`), which is how the
runner drains one queue and how the dashboard counts per queue. Metadata is read after an item is
selected, never filtered on. Other labels per item: `sofa:work-class-<defect|enhancement|refactoring|ktlo|operations>`,
`sofa:untrusted` where content is tainted.

**Decision — internal enhancements are not a separate process.** §1h's enhancement steps are a
hand-off: 1h separates and routes, the enhancement graph is 1e running on `internal-enhancements`.
The internal variant differs in exactly two points:
- **Out of scope is not a close.** An internal request comes from inside the factory, so a scope
  conflict can mean the project's scope must change: post Ask a Human to the product owner, who
  either restates the scope (the request continues) or rejects it (close with the reason). Externally,
  out of scope closes and tells the reporter, because the reporter's scope is not ours to change.
- **Internal intake skips the external adapter.** It does not change the provenance of an
  attachment (§6). M1 imports only the trusted Chufu backlog; no sanitizer or sandbox technology
  is selected by this profile.

**Gap G1 — queue ownership.** Nothing states whether a queue is per project or per installation.
Labels live in the project's store, so the encoding above is per project. Multi-tenancy is out of
scope, so this is deferred, but the encoding must not change when it comes into scope.

## 2. Steps

A step has a short id and two independent attributes that the requirements' `(sensor)` and `(guide)`
annotations mix together:

| Field | Values | Why it matters |
|---|---|---|
| `mechanism` | `compute` (no model) · `model` | §2d and the A/B experiments measure inferential steps; computational steps have no cost uncertainty |
| `role` | `sensor` (produces a signal: pass/fail/score against a fixed rubric) · `work` (produces an artifact a later step consumes) · `route` (decides the next queue) | A `sensor` output can be aggregated and gamed against; a `route` output changes the graph; a `work` output is judged by later steps |
| `skill` | skill name, or `none` for compute | Per-project configuration; the same step id may bind a different skill in a different project |
| `cost class` | a band in `Project Configuration/estimate-bands.yaml` (`s`, `m`, `l`, `xl`), or `none` for a `compute` step | Step reservation and agent iteration cap; risk determines the separate per-task correction cap |
| `retry` | max attempts, delay sequence | "Failed steps are retried with increasing delays… work that exceeds the maximum goes to a failed-work queue" |

`(sensor)` = `role: sensor`; `(guide)` = `role: work` with the Common Activity blurbs appended.
Not every `(sensor)` is `mechanism: compute`, and the registry says which.

### Step registry

The [process skill inventory](Process%20Skill%20Drafts/README.md) lists the available drafts.
The M1 profile binds those drafts, review perspectives or computational steps; a registry
entry for the full factory does not by itself enable a step in M1.

| id | title | mechanism · role | skill | cost | produces |
|---|---|---|---|---|---|
| `sanitize` | Scan and sanitize input | compute | none (LLM Guard, gitleaks) | `none` | labels, sanitized body, attachments |
| `separate-defects` | Route one intake item before assessment | model · route | `route-work-item` | `s` | `work_class`, queue |
| `dedupe` | Identify duplicates | model · route | `identify-duplicates` | `s` | `duplicates`/`related` link, close or continue |
| `reproduce` | Reproduce the defect | model · sensor | `reproduce-defect` | `m` | reproduction artifact, `reproduction.*`, `diagnostic_gaps[]` |
| `diagnostic-coverage` | File Operations tasks for diagnostic gaps | model · work | `diagnostic-improvements` | `s` | `operations` tasks |
| `interview` | Ask the reporter/expert for missing information | model · work | `ask-the-expert` | `s` | gate + Ask a Human request |
| `scope-check` | Is the problem within project scope | model · route | `scope-check` | `s` | continue, close, or a scope change (internal) |
| `understand-problem` | Find the problem behind the request | model · work | `understand-problem` | `m` | problem statement |
| `design` | Design the best solution | model · work | `design` | `l` | design document |
| `classify` | Classify, prioritize, estimate | model · route | `classify-work-items` | `s` | severity, likelihood, risk, priority, cost band |
| `classify-indirect` | Classify work with indirect customer value | model · route | `classify-indirect` | `s` | same fields, judged against indirect value |
| `define-done` | Define "done" for the issue | model · work | `define-done` | `m` | `done_criteria[]`, pre-implementation acceptance tests where risk says so |
| `plan-tasks` | Implementation plan and tasks | model · work | `plan-and-tasks` | `m` | tasks with work description and per-task criteria |
| `worktree` | Create the isolated workspace | compute | none (git worktree) | `none` | workspace |
| `related-tasks` | Tasks the same change could solve | model · work | `related-tasks` | `s` | extra tasks pulled into this change |
| `protect-tests` | Current tests guard against this change | model · sensor | `protect-tests` | `m` | added tests, verdict; tests may not be weakened |
| `implement` | Implementation | model · work | `implement-chufu` | `l` | the change |
| `check-build` | Run project checks | compute | none (M1 configure, application build, full unit suite; see §1g) | `none` | failures fed back to the implementer |
| `verify-done` | Success against each "done" criterion | model · sensor | `verify-done` | `m` | one signal per criterion plus an integrity verdict (§2 Sensor signals) |
| `verify-quality` | Predicts the review verdict | model · sensor | `review-prediction` (full factory); M1 binds `review-change-coordinator` plus a four-item checklist | `m` | `predicted-pass` or `not-predictable`, against a checklist of the expectations that decide it |
| `bisect-blame` | Which change introduced the defect | model · sensor | `bisect-blame` | `m` | blamed change marked defective; runs only after the defect is reproduced |
| `review-prepare` | Code review preparation | compute · work in M1 | none | `none` | assemble existing evidence and checklist for the candidate revision |
| `adversarial-review` | Adversarial code review, one reviewer per perspective | model · sensor | review drafts | `l` | `pass`, `fail` or `blocked` (§2 Sensor signals); findings as records (§2 Finding records) |
| `merge` | Merge into the delivery process | compute | none | `none` | merged change |
| `ci-wait` | Wait for the project's checks | compute · sensor | none (`gh:pr`/`gh:run` gate) | `none` | gate close or escalation |
| `human-gate` | Human gate | human · sensor | none (`human` gate) | `none` | gate resolve, or the task parked for it |
| `scan-toolchain` | Compare tool chain, BOM, CVEs, API contracts | compute · sensor | none (Renovate, OSV-Scanner, oasdiff) | `none` | `ktlo` items |
| `assess-finding` | Read release notes, classify risk, state testing needed | model · work | `assess-finding` | `s` | per-finding assessment, `untrusted` label |
| `group-updates` | Group updates by rule, generate issues | model · work | `group-updates` | `s` | issues and tasks |
| `gather-statistics` | Statistics over changes and defects | compute · sensor | none (jscpd, dependency-cruiser, Stryker) | `none` | `refactoring` items |
| `generate-refactoring` | Generate issues and tasks | model · work | `generate-refactoring` | `s` | issues and tasks |
| `review-file-memory` | Scheduled review of file-memory observations | model · work | `review-file-memory` | `s` | stale observations removed; valuable grouped work orders promoted to refactoring intake |
| `review-low-value-candidates` | Scheduled grouping of rejected low-value candidates | model · work | `review-low-value-candidates` | `s` | one refactoring intake issue per valuable group; consumed candidates closed |
| `risk-audit` | Verify actual change risk and select the sufficient review perspectives | model · sensor | `risk-audit` | `s` | verified `change_risk`, `perspectives`, reviewer subset and rationale |
| `retrospective` | Retrospective of this step run | model · work | common blurb | `s` | trace entry |

### Sensor signals

A `role: sensor` step declares the signals it returns and what each one does.
Without that contract its verdict is prose the runner cannot route on, and the
loop that uses it cannot be shown to converge (§Goedel's Law: convergence needs
a clear, machine-verifiable definition of done). The process profile binds these
signals to routes; a signal the profile does not route is a configuration error.

| Sensor | Signals | Route |
|---|---|---|
| `reproduce` | `reproduced` · `not-reproduced` with kind `missing-information` · `environment-mismatch` · `not-in-current-build` | `not-reproduced → unreproducible-defects` |
| `check-build` | `pass` · `fail` · `inconclusive` | `fail → implement`; `inconclusive` re-enters with the missing evidence and is never a pass |
| `protect-tests` | `protected` · `protected-after-additions` · `unprotected-with-reasons` | `unprotected` raises the task's risk under the block's criteria and re-enters `protect-tests`; the test set is never weakened |
| `verify-done` | integrity `sensors-intact` · `sensors-touched` · `out-of-scope`, then one signal per `done_criteria` id: `pass` · `fail` · `unverifiable` | `sensors-touched` stops the round as a hard failure. A criterion counts as met only when a check verified it: `fail` or `unverifiable` is a failure and returns to `implement`, because the criterion belongs to this task and unverified is not verified. `unverifiable` names the check that could not run and why |
| `verify-quality` | `predicted-pass` (probability plus the checklist items it judged) · `not-predictable` | Coordinator judgement only: M1 configures no threshold, and `not-predictable` opens the review rather than skipping it |
| `risk-audit` | verified risk level and a policy-valid perspective subset | May not downgrade the classified `change_risk`. A raised actual risk expands the review to the full actual-risk perspective set; a matching/lower risk may narrow the set to the mandatory `review-behavior` + `review-test-evidence` plus selected perspectives within the reviewer cap. Records the decision on the task at the reviewed head |
| `adversarial-review` | `pass` · `fail` · `blocked` (a required perspective or its evidence was unavailable) | A review always decides: `pass` is LGTM for this change, `fail` rejects it with the findings that cause it. `blocked` → the human gate, never a pass. `fail → rework`, and rounds converge: a round that finds no worse open finding than the previous round ends the review; a round that finds worse ones escalates to the human gate instead of looping, so the loop cannot exceed `verify_rounds_max` (Tenet 4) |
| `bisect-blame` | `blamed` with the change id · `not-determinable` | `blamed` marks that change defective in the store, so its step runs and cost are attributed by §2d. Runs only after the defect is reproduced — bisecting needs the scenario — and is skipped for work that has no reproduction |

**Decision — `inconclusive` and `blocked` are signals, not absences.** A sensor that
could not run says it could not run. Recording the unknown as a pass is the one way
a loop looks like it converged while nothing was checked, and it is the same rule
[Code Review.md](Code%20Review.md) §9 states ("Where evidence is missing, record an
unknown, not a pass").

**Decision — the severity level chooses the sensor set, not the graph.**
`severity.yaml`'s `verification_sensors` names a set the process profile defines
(`sensor_sets`); a sensor step in the graph that is not in the set is skipped for
that task, which is not a pass for it. `check-build`, `verify-done` and
`adversarial-review` are always on, so nothing merges or closes unverified while
effort stays proportional to the change's risk and severity (§Goals) without a
second graph per level.

### Finding records

Review findings are records, not prose: two perspectives that reach the same code
must become one finding, and a rework round must not read a restated finding as new
work. Every perspective reports each finding with these fields; `unknown` is a
permitted value wherever noted, and an absent field is a malformed finding:

| Field | Values |
|---|---|
| `id` | `finding-<n>` within this change |
| `signature` | `attribution` + `location` + `cause` — the dedup key; equal signatures are one finding. `cause` is the reviewer-declared stable token naming the problem: a restated finding copies the previous round's `cause` from `previous_findings`, and a new `cause` is only for a problem the previous round did not report. A previous finding that carries no `cause` is re-stated without one, so its signature falls back to `attribution` + `location` + `scenario` and matches the stored one |
| `location` | `path` with base and head ranges, or `unchanged` for a defect outside the diff |
| `attribution` | `introduced` · `newly-exposed` · `pre-existing-unrelated` |
| `scenario` | input or call sequence that reaches it |
| `expected` / `observed` | the contract or requirement source, and what the code does |
| `evidence` | the check that ran and its output, or `static reasoning` when nothing ran |
| `impact` | How much damage to the customer's workflow when it occurs: `data-loss` · `corruption` · `wrong-result` · `crash` · `build-noise` · `none-observed` |
| `likelihood` | How often it occurs: `always` · `sometimes` · `once` · `unknown` — never invented |
| `evidence-strength` | How firmly the agent established this about the code it examined: `confirmed-by-check` · `static-reasoning` · `hypothesis` |
| `source-trust` | How much the reporter's claim is trusted before it is confirmed in the code: `confirmed-in-code` · `reported-only` · `unknown`. A finding an agent reached on its own has no reporter, so it is `confirmed-in-code` when a check ran and `static-reasoning` otherwise |
| `severity` | The project severity level the classify step matches from `impact` × `likelihood`; `unknown` while `likelihood` is unknown |
| `disposition` | `fix` · `investigate` · `accept-risk` · `defer` |
| `owner` | the task or end-state criterion it belongs to, or `none` |
| `fix` | the next check or change, or the investigation that would decide |

**Decision — one finding vocabulary, not four.** `impact`, `likelihood` and `evidence-strength`
are the finding's observable evidence and the inputs the classify step matches against
`severity.yaml`'s criteria; they are not a second scale. The
**confirmed behavior / risk / unverified hypothesis** trichotomy in
[Code Review.md](Code%20Review.md) §9 is `evidence-strength`'s three values, and "material"
is a report filter, not a level: a finding is material when `impact` is observed or
`evidence-strength` is `confirmed-by-check`, otherwise it is a lead.

**Decision — two trust notions, never one field.** `source-trust` is how much the factory
believes a reporter before anything is confirmed in the code; `evidence-strength` is how
firmly an agent established something about the code it examined. Both can be low on the same
item — a credible reporter describing an unconfirmed defect — and one field cannot hold both.
Severity is matched from `impact` × `likelihood` only: neither trust value moves an item across
the severity ladder, and no trust value is ever a pass. Findings carry no Beads `priority` and
no integer severity: they are classified once they become work items, and only then does
`severity.yaml`'s `effect` apply to them.

## 3. Process graphs

Notation: `→` is a dependency; `⊣` is a route decision with the branch in brackets; a bracketed
gate name is a wait, not work.

### 1a. External input

```
sanitize ⊣ [rejected → quarantine with the reason, operator may release | accepted → external-defects or external-enhancements by type]
```

`sanitize` is one step per item, not one per batch: batching belongs to the runner. Intake is
rate-limited per reporter and has its own budget, so a flood of issues cannot use up the project
budget. Sanitization does not make content trusted: reporter-originated text and attachments keep
`sofa:untrusted` in every later step.

### 1b. External defect or enhancement processing

```
separate-defects ⊣ [defect → external-defects | enhancement → external-enhancements | neither → answer or close with reason]
dedupe ⊣ [duplicate → close with duplicate-of link, information merged into the original,
       │           reporter told, stop
       └ unique → continue to external-defects or external-enhancements]
```

Similarity search over open and recently closed issues first, a model confirms the match.

### 1c. External defect processing

```
reproduce → bisect-blame (defects only) → diagnostic-coverage → classify → define-done → plan-tasks → ready-for-implementation
reproduce ⊣ [not reproducible → unreproducible-defects]
```

**Decision — `define-done` before `plan-tasks`.** Task criteria derive from issue criteria and
must not contradict them. The runner preserves the pre-implementation tests and their baseline
from reproduction/definition of done and supplies them to the task worktree and verifier.

**Decision - `diagnostic-coverage` runs after `reproduce`, and is optional.** `reproduce` records
`diagnostic_gaps[]`; this step may turn obvious cheap gaps into costed Operations tasks with risk and a
checkable criterion. Nothing forces a task per unreproducible defect: gaps that are speculative or not
clearly cheaper than their overhead are kept as file-memory observations for the scheduled review.

**Decision - internally logged evidence fast-tracks intake.** An internal defect filed with a complete pinned
evidence object (location, failing sensor/command, expected vs observed, optional revision) is routed directly
to classification and, when assessed, released as one work-order task with its executable criterion from that
evidence — skipping reproduce, bisect-blame, diagnostic-coverage, define-done and plan-tasks. An internally
logged item marked `trivial` goes directly to classification without those intake tasks. Incomplete or
unverified evidence never takes the shortcut.

### 1d. Unreproducible defects

```
interview (gate: `bead`, generous time limit) ⊣ [reporter answered and now reproducible → external-defects |
                                                no answer in time → diagnostic-improvements]
diagnostic-improvements → close issue as unsuccessful
```

The interview is skipped when an agent, an alarm or an adapter filed the issue (§1h), and it is
absent in the MVP, where everything takes the second branch.

### 1e. Enhancement requests — external and internal

```
understand-problem (gate: interview loop) → scope-check ⊣ [external: out of scope → close with explanation to the reporter]
                                                       ⊣ [internal: out of scope → Ask a Human to the product owner ⊣ [restated → continue | rejected → close with reason]]
                        → design → classify → define-done → plan-tasks → ready-for-implementation
```

Input queue: `external-enhancements` and `internal-enhancements`. The internal run differs only by
the two points in §1: scope conflict may change scope, and the internal source does not need the external adapter.

### 1f. Implementation

```
worktree → related-tasks → protect-tests → implement
  → check-build → verify-done → verify-quality
  → review-prepare → pull-request
loop back to `implement` while a sensor fails and rounds remain
```

**Decision - bounded drive-by fixes are part of rework.** File-memory observations whose path is already in
the task's touchpoints and whose severity/effort is small may be folded into the existing task's rework pass
instead of paying a new issue/PR lifecycle. The bound is strict: same touchpoint files only (new tests allowed),
no new public API/config/dependency/schema or risk-tier increase, at most two observations per pass, and at most
50 changed lines or 10% of the task diff. Anything larger, risky, or requiring design becomes a file-memory
observation for the scheduled review.

**Decision — `bisect-blame` runs after `reproduce`, not here.** Bisecting needs the reproduction
scenario, so the step sits in the defect graphs (§1c, §1h) behind `reproduce`: it identifies the
change that introduced the defect, marks that change defective in the store, and §2d then
attributes its step runs and cost to it. Work with no reproduction skips it. It has no draft and
is absent from the M1 sensor sets (Gap G8).

Input queues: `ready-for-implementation`, `rework` (Urgent), `operations`.

The steps after `check-build` run under a **different model** than `implement`, "to prevent a lazy
model from cheating". Exceeding the configured maximum of failures triggers the message board or a
human. "A sensor fails" means a signal listed in §2 Sensor signals that is not the sensor's pass
signal: an unavailable check reports `inconclusive` or `blocked`, which re-enters or escalates and
is never read as a pass.

**Decision G2 — one corrective-round counter per task.** Failed pre-review checks return to
`implement` in place. Failed review or merge checks return the same task to `rework` with its
workspace and evidence. Each candidate (`work_contract`) correction counts once against the risk
level's `verify_rounds_max`; the initial implementation is not a correction. Guard/test-only
failures are owned by `protect-tests` and use its budget-free repair path, not this counter. If
another candidate correction would exceed the cap, the referee decides, then the item parks in
`failed-work` for operator review. Restarts and queue moves do not refresh it. An infrastructure,
timeout, output-contract or guard/test-repair failure is not a correction to the candidate.

**Decision — failure taxonomy and retry ownership.** Every failed attempt has one recorded cause:
`provider_pre_inference` (429/5xx/connection or paused pool), `provider_configuration` (401/403/404,
model route/deployment mismatch), `provider_budget` (402, credit or daily budget), `provider_timeout`
(provider/step deadline), `output_contract` (malformed or incomplete model reply), or `work_contract`
(the candidate failed checks, criteria, review or integration). Only `work_contract` consumes the
task's correction/retry budget. Retryable provider/timeout/output-contract failures release the item
with no retry charged, keep the model backoff exponential, and never hold the item. Provider
configuration and budget failures fail fast at the controller/provider level: dispatch pauses and an
alarm names the provider fault instead of retrying every queued item against the same broken route
or exhausted key.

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
state: a new state continues repair, while a repeated or oscillating state with no progress opens a
human gate with the worktree, branch and evidence preserved. Guard/test-only failures never park in
`failed-work`.

**Decision — `verify-quality` predicts the review, it does not repeat it.** Repeating the whole
adversarial review inside the loop costs more than the loop saves: a loop-back at review level is
the expensive path. So `verify-quality` states a probability that this change would pass
`adversarial-review`, against a checklist of the expectations that decide that review — the
highest-value checks from `Review Skill Drafts` and `Smell Mapping Skill Drafts`, not all of them.
The Coordinator makes the judgement call whether the probability is high enough to open the
review at all: a low probability keeps the change in the implement loop, where another round costs
less than a failed review would. The checklist is a project decision; the step is a sensor because
its score feeds that judgement, not because it gates on a threshold.

### 1g. Pull request validation

```
ci-wait (gate, only when the project has CI)
→ risk-audit → adversarial-review ⊣ [fail → rework, worse-findings round or blocked → human-gate]
→ human-gate (gate, only when required by rule) → merge
```

`risk-audit` is an independent verifier turn after implementation and after any merge-conflict resolution. It
checks the actual diff against the classified `change_risk`, may raise but never lower it, and selects a
policy-valid subset of review perspectives (always keeping `review-behavior` and `review-test-evidence`). A
raised risk uses the full perspective set for the actual risk; the auditor's verified head is recorded with the
subset so adversarial-review uses exactly that selection.

`adversarial-review` returns `pass`, `fail` or `blocked` (§2 Sensor signals): `blocked` means a
required perspective or its evidence was unavailable, and it goes to the human gate rather than a
second attempt, because the same evidence gap would repeat. The review ends in one verdict for the
change: **LGTM** or **reject** naming the findings that cause it (Gap G13) — a review ending in
prose is a review the graph cannot route on. Rounds converge: a rework round re-checks the open
signatures, a round that finds no finding worse than the ones the previous round opened ends the
review, and a round that finds **worse** findings escalates to the human gate instead of looping,
because each correction costs and an improving sequence of findings never ends. Rework rounds
count against the combined `verify_rounds_max`, and exhaustion goes to `failed-work`.

Human approval is required for all pull requests or by rule: changed paths, size, or a risk
classification made by the review step. For Chufu, use a manual Beads approval when required.
M1 counts a successful merge when the candidate builds and all unit tests pass on that same
revision. Configure with `./c.sh -c -d -s -a`, build the application target with
`cmake --build build --target Chufu_Database`, then run `./b.sh -a -u` without a test filter.
The first command only configures CMake; the last builds the unit-test target, not the application.
Record results locally. No forge merge or CI gate is part of this metric.

**Gap G3 — the merge queue, deferred.** §1g requires serialization (rebase onto the current target,
re-verify, bisect a failing batch). The MVP has one project, one merge slot and no CI, so the merge
queue is out of this implementation stage: `merge` runs as one compute step at a time. The gap
remains in the requirements: what a bisected change does, and which queue it returns to.

### 1h. Internal defects — routing and reproduction

M1 imports each actionable Chufu TODO entry into `internal-issues` with its source reference,
not directly into a delivery queue. Category-only classification and deduplication precede the
split into `internal-defects`, `internal-enhancements` or `refactoring`. Each class then gets its
full assessment, definition of done and task plan. A duplicate closes linked to the original;
an uncertain duplicate waits for a manual decision. The refactoring classifier can use evidence
in the code cited by the TODO; it does not depend on running the scheduled statistics producer.

```
separate-defects ⊣ [defect → continue | enhancement → internal-enhancements (1e owns the graph)]
dedupe → reproduce → bisect-blame (defects only) → diagnostic-coverage → classify → define-done → plan-tasks → ready-for-implementation
reproduce ⊣ [not reproducible → unreproducible-defects]
```

No `sanitize`, no `quarantine`, no rate limit: the source is trusted. An internal item that derives
from untrusted content — discovered while working on an external item — inherits `sofa:untrusted`.
An item filed by an agent links to the work item and the step run it came from. The number of items
agents file per period is capped so the factory cannot flood itself.

Proposed change to §1h: its enhancement steps are replaced by the hand-off to `internal-enhancements`,
so enhancement design work is written once, in §1e.

### 1i. Keep The Lights On (KTLO)

```
scan-toolchain (scheduled compute) → assess-finding → group-updates
                                                        ⊣ [needs work in the code base → classify-indirect → define-done → plan-tasks → ready-for-implementation
                                                         └ no work → closed-recorded
CVE event trigger → a `ktlo` item labelled `sofa:cve` at once, bypassing schedule and limits
a directly filed `ktlo` item → joins at assess-finding with the label of its cause
```

`ktlo` is a work class, not an input channel: an operator, an agent, an adapter or the scheduled
scan can file the item, and the queue name only says where it waits. The cause is a label —
`sofa:cve`, `sofa:changelog`, `sofa:bom`, `sofa:api-contract` — never a class name, so a CVE
release note and a BOM bump stay comparable in metrics while remaining distinct work.

CVE findings are Urgent; other findings normal or low. A `ktlo` item that needs code work takes
the same processing as a refactoring item — `classify-indirect`, `define-done`, `plan-tasks` — so
it is measured by indirect value, not by customer impact, and it keeps its class and cause label
through implementation and review, so an audit can tell the two classes apart. A dependency or
API-contract change carries `define-done`'s compatibility criterion; a vulnerability finding
carries the security and license review before delivery. Updates below a configured risk level
merge without further review. Vulnerability fixes bypass the schedule and the limit on open
updates. Release notes are internet content and carry `sofa:untrusted`.

### 1j. Refactoring and improvement review

```
gather-statistics (scheduled statistics) → generate-refactoring → ready-for-implementation

scheduled interval trigger (default 30d, optional 90d quarterly) → improvement-review:
  review-file-memory → review-low-value-candidates → close review run
```

**Decision - improvement observations live in file memory, not tracker chores.** Review nit-picks, research
asides and other improvement ideas are recorded as structured observations in the memory note for the cited
source file (`source-file--<path>`) carrying source, revision, location, scenario/evidence and severity. They do
not enter the tracker until the scheduled `review-file-memory` step promotes a coherent group whose expected
benefit clears the system's measured overhead. The scanner is the only consumer and also removes stale, already
fixed, duplicate or not-worth-doing entries while leaving other observations in place for later reviews. Removing
entries keeps the file-memory note file even when it becomes empty, so additions and removals stay visible in git.
It runs as a scheduled review step (monthly by default, quarterly configurable) with the same low-cost review
skills, not as an ordinary task passing through planning.

**Decision - classification rejects low-value work into a separate candidate queue.** Classification and
indirect classification use a disposition `not-worth-it` when the expected benefit is below the measured
resolution overhead for the estimated work. Such items park in `low-value-candidates` (not failed-work), and the
scheduled `review-low-value-candidates` step groups related candidates into one complete work order issue in
the refactoring intake only when the combined value clears the threshold; consumed candidates close. An empty
grouping outcome is normal.

**Decision - the value threshold is measured, not configured.** The runner computes an `value_threshold`
snapshot from the ledger's own median runs, requests and cost per completed item. Classification and both
scheduled scanners receive that snapshot as evidence. When the system's overhead rises the bar rises; as it
becomes more efficient more work qualifies. There is no operator-configured ROI constant and no intake/WIP cap
(the business owner controls concurrency and capacity through model request limits). Scanners are rate-limited
by their scheduled interval (monthly default, quarterly optional).

**Decision — refactoring is not valueless, so it is not classified by `classify-work-items`.**
Refactoring's value is indirect: it keeps the development process from slowing down, and it reduces
the defect rate and the risk of later changes. The classification therefore measures that value —
component importance, defect and change density, how much the change makes later work cheaper —
instead of impact on the customer's workflow. This is why the registry has `classify-indirect`, and
why the §1j generator skill is separate. A full factory reserves funds by class (§1j);
Chufu M1 shares its budget across backlog classes and does not run this producer.

`ktlo` items that need work in the code base join this chain at `classify-indirect` (see §1i): the
same indirect-value judgement, the same definition of done and the same task plan. They keep their
own class and cause label, so a metric that separates refactoring from KTLO does not have to infer
it from the work item's text.

### 2a. Self-improvement

```
scan-retrospectives → generate-retrospectives → tooling/skills/routing issues
→ compare-actual-to-estimate → experiments → internal-enhancements of the Sofa-self project
```

**Decision — the output is a queue in another project.** Sofa is its own customer: §2a writes into
the `internal-issues` / `internal-enhancements` queues of the Sofa project, where 1h and 1e pick the
work up. M1 records Chufu retrospectives for operators improving Sofa but does not schedule
2a or configure a second project or budget.

## 4. Gates

A gate is a wait expressed as an issue that blocks its waiters, not an agent that polls. Deadlines
are configured per gate and the action on passing is defined, because these are exactly the points
where the factory gets stuck quietly.

| Gate | Beads type | Deadline | On passing |
|---|---|---|---|
| Interview loop (1d, 1e, `ask-the-expert`) | `bead` for a reply, `human` for a decision | 1d generous; 1e and Ask a Human per Common Activities | 1d takes the second branch; 1e and Ask a Human escalate per the blurb's contract |
| CI checks (1g) | `gh:run` / `gh:pr` | per project | escalate: the change is not merged |
| Human gate (1g) | `human` | per project | the change is marked for the gate and parked there: it does not move forward. The MVP has no inbox yet, so the parked marking and the Beads gate are the record of the request |
| Cooldown (1i) | `timer` | configured | integration proceeds |
| Budget pause (§5) | runner, not a gate | the provider's reset time | unpause |

`bd gate check` must run on a schedule or nothing closes; that is the runner's job (§5). A `timer`
gate counts from when the molecule is poured, not from when its blockers close (Beads' own caveat),
so an exit-gate timer runs alongside its preparation task — right for a cooldown, wrong for a
deadline after an event.

In M1 decisions and risk approvals are recorded and answered manually in Beads. Only the
affected item waits; expiry parks and notifies without approving.
M2 adds the agent message board and an inbox over these decisions. It does not recreate gates
or change the version under which an in-flight item runs.

**Decision — every §4a clause has one named implementation point in M1.** The Workbench
inbox is M2 (declared `absent` in `config/process/process.sofa.yaml`); M1 carries the same
contract on the gate record and on the work item, so no §4a clause is left without a named
implementation point while the inbox is missing.

| §4a clause | implementation point |
|---|---|
| aggregate | one read over the project store: a gated item is absent from `sofa.decisions.offers` tasks and reported as a blocker, so one query answers for every open gate the operator owns |
| order | the gate's blocked work item carries its `priority.yaml` rank; the number of items the gate blocks is the second key, and the screen that sorts on both arrives with the inbox in M2 |
| situation, choices, consequences, link | the gate record holds the question with its choices and their consequences, plus the link to the work item it blocks |
| one action | `sofa.decisions.decide` records one decision per gate: a non-owner answer is refused, and repeating an answer leaves one record (`tests/sofa/planning_conformance.py`) |
| owner, deadline, reminders, escalation | `owner` and `deadline` ride on the gate; `human_gate.on_timeout: park-and-notify` notifies the operator and parks the item instead of approving it, and `sofa.decisions.tick` marks a passed deadline `expired` |
| who and when | the recorded decision keeps the actor who answered and the time it was answered; `tests/sofa/test_inbox.py` (`InboxAnswerTests.test_inbox_answer_records_actor_and_time`) reads both back |
| channels through adapters | a channel is an adapter entry: `human_gate.channel: beads` is the one this build answers in, and `alarms.channels.configured` names the channels a deployment may add |

**Gap G5 — a gate cannot branch on its own timeout.** Beads gates have no timeout semantics beyond
`timer`, and a `gh:*` timeout escalates rather than acts. "If the reporter does not answer in time,
continue with the second step" is a branch. The runner owns deadlines: watch, and on passing, close
the gate and open the alternate branch.

## 5. Budgets

| Ledger | Scope | Rule |
|---|---|---|
| Project budget | per period | limits which tasks get implemented and total throughput (§Goals) |
| Work-class reservation | per class where enabled | Process budget policy (§1j); none in M1, where all Chufu work draws from one pool |
| Intake budget | per reporter, per period | a flood of issues cannot use up the project budget (§1a) |
| Step estimate | per step, before running | band from `estimate-bands.yaml`; the runner reserves the band, then records `actual_cost` |
| Step actual | per step run | the number that enters the ledger; attributed to the run, not to the model |
| Sofa's own budget | separate | Sofa is its own customer (§2a) |

**Decision — budget refusal pauses, it never drains.** `ready-for-implementation` is never emptied
by refusal. When remaining budget cannot cover the cheapest ready task: raise an alarm at
`budget-exhausted` severity and pause the process graphs that feed the queue, so work in progress
does not grow unboundedly. If the provider reports when its budget resets, unpause automatically at
that time; otherwise the alarm is the action the operator takes.

**Decision — an empty `ready-for-implementation` is not an alarm in this build.** Nor is it
proof of completion. Drain eligible upstream work; `operations` and
urgent `rework` enter implementation directly. If only blocked items remain, report their
blockers; if nothing remains, report healthy idle. Age-based promotion is off here —
`priority.yaml` carries that state rather than a rule — so Gap G6 stays open for the case where
items really do wait behind each other.

Verified November 2026, LiteLLM:

- Budgets are enforced against spend read from a database, so they need a database (Postgres) in
  this build: a DB-less proxy fails open — `max_budget` is skipped, a warning is logged once at
  startup, and requests keep being served past the limit. Key, team and user budgets are
  unavailable there at all, since virtual keys cannot be resolved without a database.
- The reset time is readable, so unpause can be automatic: `/key/info` returns
  `model_max_budget_usage` with a `budget_reset_at` per modelled budget (ISO 8601 UTC, added in
  v1.107.0), plus a top-level `budget_reset_at` for the overall `budget_duration` budget. The
  Prometheus side is better for the runner: `litellm_remaining_api_key_budget_metric` and
  `litellm_api_key_budget_remaining_hours_metric` per key, and
  `prometheus_initialize_budget_metrics: true` emits them for every key every 5 minutes, so a key
  that is parked still reports its remaining dollars and hours to reset. `litellm_provider_remaining_budget_metric`
  exists only when provider budget routing is configured.
- A budget window opens with the first request that finished on a model, even a $0 one, and lasts
  `time_period` from that moment — not a calendar boundary. So "monthly" is not the month: pin the
  ledger's period to the reset timestamps, not to the wall clock.
- The exceeded signal has a type but no stable code: `"type": "budget_exceeded"` (429 on an
  internal-user model budget, 401 on an end-user budget, an `ExceededTokenBudget` detail string on a
  key). Match on the type, not the status.
- Budget reservation is on by default: LiteLLM estimates the request's maximum cost from the body and
  the model's pricing, reserves it, and rejects before the provider is called. The estimate uses
  `max_tokens` when present, otherwise a built-in static guess, so the runner declares
  `default_estimated_output_tokens[_per_model]` per key from observed output distributions: an
  under-declaration admits too much concurrent work and overruns the window, an over-declaration
  refuses work the window could have served.
- Multiple windows on one key are supported through `budget_limits` (for example $10/24h and
  $100/30d), tracked and reset independently. That is how a daily guardrail and a monthly ceiling
  are carried at once.
- Models configured with `input_cost_per_token: 0` **and** `output_cost_per_token: 0` explicitly skip
  budget checks entirely, and unpriced models are not treated as free. This is the trap for this
  build: the local strata endpoint is free, so the gateway cannot stop it. Strata work is metered by
  the runner (tokens and iterations), dollars only on the metered Copilot path — Gap G11.
- One budget per (project, provider) as a budgeted virtual key: per-tag budgets exist
  (`/tag/new` with `max_budget` and `budget_duration`) but are Enterprise, so the ledger and its
  per-step attribution stay ours.

Attribution, per §3: issue cost = sum of task costs, task cost = sum of step runs, waste = cost of
failed step runs; a flat-rate subscription's dollars are distributed over the steps that used it
proportional to tokens, and unused quota is waste that is **not** attributed to a task.

## 6. What the runner must supply

These are the requirements' features that Beads has no concept for. Verified against Beads'
documentation in November 2026; see [Beads Formula Assessment.md](Beads%20Formula%20Assessment.md)
for the evidence. Each line is a component of the thin process runner in Appendix B.

1. **Queue drain and selection.** `bd ready --label=sofa:q-<queue> --sort=priority` plus atomic
   claim (`--claim`, or `bd update <id> --claim`).
2. **Ordering beyond priority.** Priority is a fixed integer 0–4, so the project's scale is a
   config mapping, and the starvation rule (age → promotion) is a runner rule. **Gap G6**: no
   anti-starvation rule exists; `priority.yaml` carries the state instead, and §5 says an empty
   `ready-for-implementation` is a normal state in this build — the runner's job is to run the
   feeding graphs and to report why an empty queue stayed empty.
3. **Budget ledger and pause.** §5 above: the ledger, the refusal alarm, and unpause at
   `budget_reset_at`.
4. **Concurrency knobs in the runner contract are listed below.

| Knob | Where it is read | Documented value | Enforced today |
| --- | --- | --- | --- |
| Ledger slot (`per-item`, not global) | claim query in `sofa/ledger.py` | one active run per item, plus one slot per classifier | yes |
| `scheduling.concurrency.per_project` | read by `concurrency()` (`sofa/controller.py:112`), passed as `SOFA_MAX_WORKERS` (`sofa/controller.py:759`), consumed by `Controller.max_workers` = `max(1, env SOFA_MAX_WORKERS or 1)` (`sofa/controller.py:377`), which gates the claim loop at `sofa/controller.py:512` | Sofa 4; Chufu 1 | yes — the only knob the controller reads |
| `per_queue` | `profile.validate_profile` (`sofa/profile.py:83-94`) | Sofa 4; Chufu 1 | declared and validated only |
| `per_provider` | `profile.validate_profile` (`sofa/profile.py:83-94`) | Sofa: strata 4, copilot 1; Chufu 1 | declared and validated only |
| `per_resource` | `profile.validate_profile` (`sofa/profile.py:83-94`) | Sofa: git_host 4; Chufu 1 | declared and validated only |
| `agent_pool` | `profile.validate_profile` (`sofa/profile.py:83-94`) | Sofa: max 4; Chufu 1 | declared and validated only |
| `max_parallel_requests` | deployment entry in `gateway/strata.yaml` | deepseek 8, glm 8, other catalog routes 8 (fallback 1) | enforced by the gateway, not by the controller |

Values are taken from `Project Configuration/process.sofa.yaml:400-407` (`per_project` 4, `per_queue` 4, `per_provider` strata 4 / copilot 1, `per_resource` git_host 4, `agent_pool` max 4), from `gateway/strata.yaml:28` (deepseek `max_parallel_requests` 8, the same 8 carried by glm at `gateway/strata.yaml:34` and by the remaining catalog routes at `gateway/strata.yaml:56`; 1 is only the fallback for an entry that sets no cap), and from `Project Configuration/process.mvp.yaml:375-379` (Chufu: every knob 1, and `profile.validate_profile` at `sofa/profile.py:89-94` requires exactly 1 in that profile).

Every route in the catalog carries its own `max_parallel_requests` cap of 8 (`gateway/strata.yaml` lines 28, 34 and 56 — deepseek, glm and the remaining catalog routes), so the earlier `other deployments 1` claim was wrong: 1 is only the fallback for a deployment entry that sets no cap. The profile's `per_provider` strata value (4) sits below that catalog cap (8), so the profile narrows concurrency and never asks for more than the gateway enforces. Guards: `tests/sofa/test_concurrency_limit_single_source.py` pins this profile-versus-catalog relation, and `tests/sofa/test_concurrency_knob_doc_guard.py` pins this table and paragraph, including a row case that fails if the corrected cap wording is reverted.

`per_queue`, `per_provider`, `per_resource` and `agent_pool` are declared in the profile and validated by `profile.validate_profile`, but the controller does not enforce them today: only `per_project` is read, by `concurrency()`. `concurrency()` falls back to 1 on any exception raised by the profile loader, so a broken profile narrows concurrency instead of widening it.

The effective concurrency and agent pools.** Limits per project, queue, model provider and shared resource;
   pool size between a configured minimum and maximum scaled with waiting work.
5. **Triggers.** Interval, calendar, condition check, event, manual; push and pull events;
   idempotence of repeated events. `defer_until`/`due_at` exist in Beads; the trigger engine does
   not.
6. **Pause and resume** of a project or the whole installation.
7. **Step-run audit.** Prompt, model response, tool calls, token counts, cost, duration, outcome,
   skill version, experiment assignment. Beads' audit trail records issue mutations, not model
   runs: this is Langfuse, joined to the work item.
8. **Step configuration.** Which skill, which model, which reasoning effort runs a step. Beads'
   advisory keys (`execution_suggested_model`, `execution_reasoning_effort`,
   `execution_agent_type`) carry the hint; the runner enforces it, because they are
   "capability-tier suggestions, not runtime bindings". The same entry resolves the reviewer fan-out
   of a review step: `perspectives_from` and `reviewers_cap_from` decide one reviewer agent per
   perspective, each with its own model and budget, and the coordinator merges their findings by
   `signature` and returns the one verdict. A skill cannot start agents, so fan-out is runner and
   process-profile data, never code inside the coordinator skill.
9. **Graph extension at runtime.** Branching on values discovered mid-flight (severity, risk,
   reproducibility, duplicate verdict) cannot come from a formula condition.
10. **Gate evaluation loop.** `bd gate check` on a schedule; deadline handling per Gap G5.
11. **Workspace and sandbox lifecycle.** git worktree creation, the container, removal after close;
    reuse when the same task comes back as rework.
12. **Retry with increasing delays, and the `failed-work` queue.**
13. **Untrusted-label inheritance** along links. Nothing in Beads propagates labels.
14. **Step data contracts.** Every step declares in the profile what it needs (`requires:` — item
    fields, evidence artifacts such as `reproduction` or `item.done_criteria`, vocabulary blocks,
    project facts such as `project_facts.agents_md`). The runner resolves those names against the
    work item, the store and the operator bindings and injects them into the step. A name the
    profile cannot resolve fails activation. Skills never open configuration files, so a value
    that is missing is an error, never a guess; the one exception is the Project vocabulary block,
    which the classifier steps must receive as definitions (§Configuration: skills classify
    against criteria, never against level names).
15. **Sandbox, per-step tool and network grants, credential broker, per-platform
    isolation.** Requirements §6 Security states the rules; the profile's `sandbox`,
    `grant_default` and `grants` blocks carry the data the runner enforces: a default
    tool set (workspace fs, sandbox shell) with network denied and credentials none,
    opened per step through an allow-list; steps that read reporter or untrusted
    content run with the reduced set — no credentials, no write outside the sandbox;
    a credential broker outside the sandbox holds the secret and performs the
    authenticated call for a tool; steps that move information out of the sandbox
    (`merge`, interview) are gated and protected; output is scanned for secrets before
    it leaves. Per-platform isolation is explicit: the Windows host never builds or
    tests Chufu natively — `check-build`, `implement` and `merge` run only inside the
    linux container. Grants, the broker and the isolation rule are operator-controlled:
    a project repository may not name a command, credential source or tool endpoint
    (§Security), so an untrusted config cannot widen a grant.
16. **Measured-threshold records.** Tenet 4 runs empirically first, then replaces a
    default with a measured value. A measured threshold is not just a number: it is a
    record — the value, what it measures, the sample size and the setting run it came from,
    and the condition under which it reverts to the default. The Coordinator owns these
    records (Work Item Schema.md §3, `threshold_record`) and updates them from the step-run
    traces joined to the work item (§6.7); the classifier records the criteria and evidence
    it matched, which is what a measured threshold is compared against (§6.14). A
    threshold with no record is an empirical default, not a decision: revert-condition
    absent, so nothing yet says when it stops being a default.

## 7. Gaps exposed by writing this down

| # | Gap | Where | Status |
|---|---|---|---|
| G1 | Queue ownership per project vs per installation | §1 | Deferred with multi-tenancy; the encoding must stay stable |
| G2 | Correction versus rework | §1f | Settled: in-place pre-review correction; urgent same-task rework after review/merge failure; one risk cap for candidate corrections; guard/test repair has no fixed budget and escalates to a human gate instead of `failed-work` |
| G3 | The merge queue as a graph: what a bisected change does, and which queue it returns to | §1g | Out of scope at this implementation stage; open in the requirements |
| G4 | No hosted CI for Chufu | §1g | Settled for M1: local application build and full unit-suite pass on the candidate is merge success |
| G5 | A gate cannot branch on its own timeout | §1d, §1e, §4 | Settled: the runner owns deadlines, watches and on passing closes the gate and opens the alternate branch |
| G6 | Age-based priority promotion | §3b, `priority.yaml` | Off in M1; distinguish exhausted backlog, blocked work and stalled progress as in §5 |
| G7 | Budget attribution across flat-rate subscriptions is an estimate, not a measurement | §3 | Open: flag the estimate in the ledger so experiments do not read it as data |
| G8 | Full-factory steps that had no drafts: `generate-refactoring`, `bisect-blame`, `understand-problem`, `design`, `assess-finding`, `group-updates`, plus `review-prediction` behind `verify-quality` and the §2a `observer-retrospective` | §1c–§1j, §2a | Drafted in [Process Skill Drafts](Process%20Skill%20Drafts/README.md) but still outside M1: M1 assembles review evidence computationally and runs no scheduled `refactoring`/`ktlo` producer or Sofa self-improvement graph, so it binds none of them. The drafts are unvalidated on the Chufu target and need harness validation before any of those steps activates. |
| G9 | Different classification outputs | §1b, §1h | Settled: M1 binds category-only and full classification separately; external scope-check is not active |
| G10 | §1j's architecture rules and per-component quality grade are requirements that appear in no step: they are enforced on every pull request (§1g `adversarial-review`) and tracked per component | §1g, §1j | Open: add as configured sensors |
| G11 | MVP budget metering: strata is flat-rate with no per-request dollar cost, so the ledger can only meter tokens and iterations there, dollars on Copilot | §5, Appendix B | Open: needs the configured `input_cost_per_token` rate table per pre-selected Copilot variation |
| G12 | A `model · sensor` step had no signal set, so "on failure, send to rework" (§1f, §1g) was undefined and convergence unfalsifiable | §1f, §1g | Settled: signals and routes in §2 Sensor signals; findings are records with a signature (§2 Finding records); the M1 profile binds both |
| G13 | A review had no decision function, so nothing said what a review decides and the review loop could run for ever | §1g, `Review Skill Drafts` | Settled: every review returns LGTM or reject-with-findings. Rounds converge — a round that finds no worse open finding than the previous one ends the review, a round that finds worse ones escalates to the human gate instead of looping |
| G14 | Effort-proportional verification: nothing let a low-risk change get less verification than a high-risk one | §2, §5 | Deferred, out of MVP scope: `check-build`, `verify-done` and `adversarial-review` stay on at every level. Proportionality is expressed by the severity's and risk's sensor set, reviewer cap, perspective list and round cap. The encoding must not change when the switch comes into scope |
| G15 | Tenet 4's "empirical first, measured thresholds later" was never operationalized: no step said where a measured value replaces the default, and there was no record of what a measured value measured or when it reverts | `classify-indirect`, §2a, `review-prediction` | Settled: the Coordinator owns `threshold_record` artifacts (value, measure, sample size, setting run, revert condition — Work Item Schema.md §3) and updates them from the step-run traces joined to the work item (§6.7, §6.16); the ledger's estimate-versus-actual cost per run is the measurement, and the classifier records the criteria and evidence it matched as what a measured threshold is compared against (§6.14). M1 still runs empirical first: it configures no measured threshold for `verify-quality`, only a prediction plus Coordinator judgement, so every record starts at the default with no revert condition yet |
| G16 | `plan_reviewed_before_implementation` names no step, skill or graph position: no plan is reviewed anywhere, so a level setting the key would fail activation | README § Effect keys, `risk.yaml`, §1c–§1j | Open: deferred with the MVP — no M1 level configures the key. Before any level may set it: add a `review-plan` step to §2 and the processing graphs between `plan-tasks` and `ready-for-implementation`, bind it in the profile, and draft its skill |

## 8. Operations runbook

Operator-facing facts a deployment needs. Root README.md keeps its own copy until the cleanup step that owns removing it; this section is the design copy that the later README cleanup points at.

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

`sofa init .` proposes the **Chufu intake and planning** workflow in this checkout, confirms the local OpenAI-compatible API base (default `http://host.docker.internal:8080/v1`), picks a model from its `/models` inventory, and confirms the decision owner and step timeout. Discovery sends neither an API key nor issue text. `sofa launch .`, not `init`, authorizes processing with the saved binding. No separate gateway virtualenv or manual ledger setup is needed. `sofa init . --workflow chufu` selects this workflow in another project or changes a model; `sofa init . --workflow none` gives a database with no model work.

`sofa status .` reports the resolved workflow, eligible count, active issues and steps, the log path and health. `sofa shutdown .` stops taking new work, names the active steps and waits for them; Ctrl-C while waiting (or `--force`) cancels the remaining worker trees and holds interrupted issues for inspection.

### 8.2 Controller log and step transcripts

To choose log destinations:

```bash
sofa launch . -v --step-logs "$HOME/sofa-logs/steps" --controller-log "$HOME/sofa-logs/controller.log"
```

Both paths are optional and relative paths use the caller's current directory. Missing directories are created. Choose a step directory other users cannot write to and a private, regular controller log (new files use mode `600`). `-v`/`--verbose` sends startup progress to stderr; successful launch JSON stays on stdout. A fresh launch renames the previous controller log to `<logfilename>.YYYY-MM-DD` (UTC) and starts the new one with a `controller.startup` banner naming the installed build ID and the kernel, Python, SQLite, PyYAML, Git, OpenCode and `unshare` versions.

`sofa status .` reports `log` (controller activity), `step_logs` (attempt files), and `active_steps[].step_log` (the file to follow now). In the devcontainer:

```bash
status=$(sofa status .)    # still prints JSON when a health check fails
tail -F "$(jq -r .log <<<"$status")"
step=$(sofa status . | jq -r '.active_steps[0].step_log // empty')
if [[ -n $step ]]; then tail -F "$step"; fi
```

The controller logs claims, starts, completions, retries, holds, idle periods, shutdowns, failures and the returned retrospective. Each model attempt gets its own timestamped JSONL transcript in the step directory: `provider.request` for the prompt, `provider.response` for the answer and reasoning, `tool.result` for each command's exit status and bounded output, and the `bridge.*` records for the local socket. When a result is published its retrospective is written beside the same transcript, so `step-abc.jsonl` gets `step-abc.retro.jsonl`. By default logs stay in private operator state, not Git; they include full issue text and model output, so treat them as sensitive.

### 8.3 Where files live

| Location | Contents |
| --- | --- |
| `~/devtools/bin/sofa` | Installed executable; no staging-directory symlink |
| `~/devtools/libexec/sofa/` | CLI implementation and private Python dependencies |
| `~/devtools/share/sofa/` | Workflow templates, skills, model defaults and vocabularies |
| `<project>/.sofa/project.json` | Project settings; can be committed. `init` never stages or commits files. |
| `<project>/.sofa/issues/` | Project-owned ottoman issue store |
| `$XDG_STATE_HOME/sofa/projects/<id>/` | Operator-approved endpoint, ledger, worktrees, traces and log; defaults under `~/.local/state` |

`workflow` in the project config can be `shared:chufu-intake.json`, `shared:sofa-native.json`, `shared:spec-driven.json`, or a JSON filename relative to `.sofa/`. `skills` maps skill IDs to files under `.sofa/` or `shared:<skill-id>`; an empty mapping uses installed skills. `models` names the approved planner, a local JSON file or `shared:static.json`. Project settings cannot authorize a new network endpoint. Concurrency knobs stay as documented in §6 item 4, including `scheduling.concurrency` and `per_provider`.

### 8.4 Classifiers, pool models and daily budgets

The workflow chooses the step; the controller assigns different ready issues to idle models. The local planner has one slot. To propose another, add a `classifiers` list beside `planner` and `providers` in the model declaration. Each entry must already be registered under `providers.openrouter` and have an installed zero-price deployment with fallback disabled. An omitted or empty list keeps single-worker behavior. Catalog registration is not approval.

For a project where the operator wants hosted classification, run `sofa init . --workflow chufu` to review the selected models and bind an operator-managed local LiteLLM gateway. That gateway must serve the installed aliases, expose `/v1/models` and return `x-litellm-model-id` on completions. Sofa does not start it. For an authenticated gateway, place a scoped LiteLLM client key in `classifier-gateway.key` beside the private `operator.json`, readable only by the operator (mode `600`); Sofa sends it only to the selected gateway. Changing the list requires fresh approval, and the project file cannot change the gateway endpoint.

`sofa status .` reports registered catalog entries under `health.planner.registered_providers`; they are catalog entries, not fallbacks and not a claim that the gateway is running. Only `internal-intake.separate-defects` uses the additional slots. An unavailable pool member is shown under `unavailable_models` and checked again after a minute; it does not take down a healthy peer.

OpenRouter limits `:free` models per UTC day (50 requests, or 1000 once at least 9 credits have been purchased) across every key on the account. Set the limit for a pool member beside `classifiers`:

```json
"classifiers": ["nvidia/nemotron-3-ultra-550b-a55b:free"],
"daily_requests": {"nvidia/nemotron-3-ultra-550b-a55b:free": 50}
```

Sofa counts the requests it sent to that model since 00:00 UTC. At the limit it stops offering the model work until the next 00:00 UTC (`model.budget_exhausted`; `sofa status` lists it under `unavailable_models`). Sofa can see only its own requests, so the count is a lower bound; the provider stays authoritative. A 429 whose body says `limit_source: openrouter_free_tier_daily` means the budget is spent, whoever spent it: Sofa treats the remaining budget as zero until the reset time in `X-RateLimit-Reset` and records that in the ledger, so a restart does not probe again. Any other 429 (per-minute, upstream capacity) keeps the deferral retry with backoff: the first wait is one minute, then it doubles up to a cap, and the deferred attempt is not charged a retry. Changing `daily_requests` changes the workflow version; drain and relaunch to apply it.

### 8.5 Install prerequisites

On Linux, run `python3 src/install/install.py --prefix "$HOME/devtools"` from the Sofa source tree using Python 3.10+ with PyYAML, then put the prefix's `bin` on `PATH`. The controller requires Git, `unshare` with user/PID namespaces, and OpenCode for model workflows. Offline source inspection requires Bubblewrap (`bwrap`, with `--disable-userns` support), `prlimit`, `sed`, and an `awk` implementation inside the Linux devcontainer (Debian packages: `bubblewrap`, `util-linux`, `sed`, `git`, and `gawk` or `mawk`). Launch checks that the isolated shell can run `sed`, `awk` and `git` and redirect to `/dev/null`. If isolation is unavailable, launch reports the failed check; Sofa never falls back to running a command in the live checkout.
