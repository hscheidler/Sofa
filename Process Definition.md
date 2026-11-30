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
as a label. Queues exist to be measured (§3a, §3b) and to be the subject of triggers.

| # | Queue | Produced by | Consumed by | Goal |
|---|---|---|---|---|
| Q1 | `external-input` | GitHub/Codeberg adapter (compute) | 1a | empty |
| Q2 | `quarantine` | 1a rejects content | operator, then release or discard | empty |
| Q3 | `external-defects` | 1a, 1d (reporter answered) | 1c | empty |
| Q4 | `external-enhancements` | 1a | 1e | empty |
| Q5 | `unreproducible-defects` | 1c, 1h | 1d | empty |
| Q6 | `internal-issues` | operators, agents, alarms, CI and deployment adapters, 2a | 1h | empty |
| Q7 | `ready-for-implementation` | 1c, 1e, 1h, 1i, 1j, MVP import | 1f | **may never be empty**; never emptied by budget refusal |
| Q8 | `rework` | 1f verification loop, 1g review failure | 1f | empty, `Urgent` priority |
| Q9 | `operations` | 1c diagnostic coverage, 1d | 1f | empty |
| Q10 | `ktlo` | scheduled scan (compute), CVE event | 1i | empty |
| Q11 | `refactoring` | scheduled statistics (compute), external triggers | 1j | empty |
| Q12 | `pull-request` | 1f | 1g | empty |
| Q13 | `enhancements` | 2a | — | **Gap**: no consumer process is defined; see Gap G4 |
| Q14 | `failed-work` | any step past its retry limit | operator review | empty |

**Decision — queue encoding.** A queue is a label `sofa:q-<name>`, not metadata. `bd ready` filters
labels first-class (`--label`, `--label-pattern`, `--label-regex`, `--exclude-label`), which is how
the runner drains one queue at a time and how the dashboard counts per queue. Metadata is read
after an item is selected, never filtered on. The full label set per item: `sofa:q-<queue>`,
`sofa:work-class-<defect|enhancement|refactoring|ktlo>`, `sofa:untrusted` where content is tainted.

**Gap G1 — queue ownership.** Nothing states whether a queue is per project or per installation.
The label encoding above is per project (labels live in the project's store). Multi-tenancy is out
of scope, so this is deferred, but the encoding must not change when it comes into scope.

## 2. Steps

A step is identified by a short id, and has two independent attributes the requirements mix
together in the `(sensor)` and `(guide)` annotations:

| Field | Values | Why it matters |
|---|---|---|
| `mechanism` | `compute` (no model) · `model` | §2d and the A/B experiments measure inferential steps; computational steps have no cost uncertainty |
| `role` | `sensor` (produces a signal: pass/fail/score against a fixed rubric) · `work` (produces an artifact a later step consumes) · `route` (decides the next queue) | A `sensor` step's output is a score that can be aggregated and gamed against; a `route` step's output changes the graph; a `work` step's output is judged by later steps |
| `skill` | skill name, or `none` for compute | Per-project configuration; the same step id may bind a different skill in a different project |
| `cost class` | a band in `Project Configuration/estimate-bands.yaml` (`s`, `m`, `l`, `xl`), or `none` for a `compute` step | The runner's budget estimate before the step runs; `actual_cost` recorded after. Bands also carry `max_iterations`, which is where the loop limits in §1f come from |
| `retry` | max attempts, delay sequence | §"Failed steps are retried with increasing delays up to a maximum number of attempts. Work that exceeds the maximum goes to a failed-work queue" |

The two annotations in the requirements stay as shorthands: `(sensor)` = `role: sensor`, `(guide)`
= `role: work` with the common activity blurbs appended. Not every `(sensor)` is `mechanism:
compute`, and the table below says which.

### Step registry

`mechanism` and `cost class` in brackets. Cost classes are the bands in
[estimate-bands.yaml](Project%20Configuration/estimate-bands.yaml).

| id | title | mechanism · role | skill | cost | produces |
|---|---|---|---|---|---|
| `sanitize` | Scan and sanitize input | compute | none (LLM Guard, gitleaks) | `none` | labels, sanitized body, attachments |
| `separate-defects` | Separate defects from enhancements | model · route | `classify-work-items` | `s` | `work_class`, queue |
| `dedupe` | Identify duplicates | model · route | `identify-duplicates` | `s` | `duplicates`/`related` link, close or continue |
| `reproduce` | Reproduce the defect | model · sensor | `reproduce-defect` | `m` | reproduction artifact, `reproduction.*`, `diagnostic_gaps[]` |
| `diagnostic-coverage` | File Operations tasks for diagnostic gaps | model · work | `diagnostic-improvements` | `s` | `operations` tasks |
| `interview` | Ask the reporter/expert for missing information | model · work | `ask-the-expert` | `s` | gate + Ask a Human request |
| `scope-check` | Is the problem within project scope | model · route | `classify-work-items` | `s` | continue or close with explanation |
| `understand-problem` | Find the problem behind the request | model · work | (open) | `m` | problem statement |
| `design` | Design the best solution | model · work | (open) | `l` | design document |
| `classify` | Classify, prioritize, estimate | model · route | `classify-work-items` | `s` | severity, likelihood, risk, priority, cost band |
| `define-done` | Define "done" for the issue | model · work | **not yet drafted** | `m` | `done_criteria[]`, pre-implementation acceptance tests where risk says so |
| `plan-tasks` | Implementation plan and tasks | model · work | `plan-and-tasks` | `m` | tasks with work description and per-task criteria |
| `worktree` | Create the isolated workspace | compute | none (git worktree) | `none` | workspace |
| `related-tasks` | Tasks the same change could solve | model · work | **not yet drafted** | `s` | extra tasks pulled into this change |
| `protect-tests` | Current tests guard against this change | model · sensor | `protect-tests` | `m` | added tests, verdict; tests may not be weakened |
| `implement` | Implementation | model · work | `implement-chufu` | `l` | the change |
| `check-build` | Format, lint, build, unit tests | compute | none | `none` | failures fed back to the implementer |
| `verify-done` | Success against each "done" criterion | model · sensor | `verify-done` | `m` | one score per criterion |
| `verify-quality` | Code quality | model · sensor | `verify-done` | `m` | quality scores |
| `bisect-blame` | Which change introduced the defect | model · sensor | (open) | `m` | blamed change marked defective |
| `review-prepare` | Code review preparation | model · work | (open) | `m` | review evidence in the pull request |
| `adversarial-review` | Adversarial code review | model · sensor | review drafts | `l` | verdict, rework or continue |
| `merge` | Merge into the delivery process | compute | none (merge queue) | `none` | merged change |
| `ci-wait` | Wait for the project's checks | compute · sensor | none (`gh:pr`/`gh:run` gate) | `none` | gate close or escalation |
| `human-approval` | Human approval | human · sensor | none (`human` gate) | `none` | gate resolve |
| `scan-toolchain` | Compare tool chain, BOM, CVEs, API contracts | compute · sensor | none (Renovate, OSV-Scanner, oasdiff) | `none` | `ktlo` items |
| `assess-finding` | Read release notes, classify risk, state testing needed | model · work | (open) | `s` | per-finding assessment, `untrusted` label |
| `group-updates` | Group updates by rule, generate issues | model · work | (open) | `s` | issues and tasks |
| `gather-statistics` | Statistics over changes and defects | compute · sensor | none (jscpd, dependency-cruiser, Stryker) | `none` | `refactoring` items |
| `generate-refactoring` | Generate issues and tasks | model · work | (open, distinct from `classify-work-items`) | `s` | issues and tasks |
| `retrospective` | Retrospective of this step run | model · work | common blurb | `s` | trace entry |

## 3. Process graphs

Notation: `→` is a dependency; `⊣` is a route decision with the branch in brackets; a
bracketed gate name is a wait, not work.

### 1a. External input

```
sanitize ⊣ [rejected → Q2 quarantine with the reason, operator may release | accepted → Q3 or Q4 by type]
```

`sanitize` is one step per item, not one per batch: batching belongs to the runner. Intake is
rate-limited per reporter and has its own budget, so a flood of issues cannot use up the project
budget. Sanitized content is still not trusted: reporter-originated text and attachments keep
`sofa:untrusted` in every later step.

### 1b. External defects intake (sanitization, dedupe, classify)

```
separate-defects ⊣ [defect → Q3 | enhancement → Q4 | neither → answer or close with reason]
dedupe ⊣ [duplicate → close with duplicate-of link, information merged into the original,
       │            reporter told, stop
       └ unique → Q3 or Q4]
```

Similarity search over open and recently closed issues first, a model confirms the match.

### 1c. External defects

```
reproduce → diagnostic-coverage → classify → define-done → plan-tasks → Q7
reproduce ⊣ [not reproducible → Q5 unreproducible-defects]
```

**Decision — `define-done` before `plan-tasks`.** §1c and §1e disagree. Task criteria are derived
from issue criteria and must not contradict them, and `define-done` is where the risk-triggered
acceptance tests get written before implementation. One order: classify → define-done →
plan-tasks. §1c's list is the copy slip.

**Decision — `diagnostic-coverage` runs after `reproduce`.** The reproduce step records
`diagnostic_gaps[]`; this step turns them into Operations tasks. Without it the gaps have no
consumer. Proposed change to §1c and §1h in the requirements (not yet applied to the body).

### 1d. Unreproducible defects

```
interview (gate: `bead`, generous time limit) ⊣ [reporter answered, now reproducible → Q3 |
                                               no answer in time → diagnostic-improvements]
diagnostic-improvements → close issue as unsuccessful
```

The interview is skipped when an agent, an alarm or an adapter filed the issue (§1h). In the MVP
there is no human in the loop, so the interview is absent and everything takes the second branch
([Appendix B](Requirements.md)).

### 1e. External enhancement requests

```
understand-problem (gate: interview loop) → scope-check ⊣ [out of scope → close with explanation]
→ design → classify → define-done → plan-tasks → Q7
```

### 1f. Implementation

```
worktree → related-tasks → protect-tests → implement
  → check-build → verify-done → verify-quality → bisect-blame (defects only)
  → review-prepare → Q12 pull-request
implement-and-verify rounds: bounded loop back to `implement` on a failed sensor
```

The steps after `check-build` run under a **different model** than `implement` ("to prevent a lazy
model from cheating"). Exceeding the configured maximum of failures triggers the message board or
a human.

**Gap G2 — the loop's shape is not defined.** §1f says "A failed step can loop back to the
implementation step" and "the number of implement-and-verify rounds and of CI rounds per task is
limited by a configurable maximum". Undefined: which sensor failures loop back (build failure? a
failed "done" criterion? a quality score below threshold?), the threshold that makes a score a
failure, and whether a loop-back reuses the workspace (§1f requires reuse for rework) or is a fresh
task in `rework`. Encoded as `loop_back` and `failure_rule` in the MVP config with the thresholds
flagged unresolved.

### 1g. Pull request validation

```
ci-wait (gate, only when the project has CI) → adversarial-review ⊣ [fail → Q8 rework,
                                          repeated fail → message board or human]
→ human-approval (gate, only when required by rule) → merge
merge: serialized by the merge queue; rebase onto current target and re-verify;
       a failing batch is bisected
```

Human approval is required for all pull requests or by rule: changed paths, size, or a risk
classification made by the review step. In the MVP there is no CI on Codeberg: build and `make test`
in the container is the check ([Appendix B](Requirements.md)), so `ci-wait` is absent and `merge`
follows the compute step.

**Gap G3 — the merge queue is not specified as a step graph.** §1g describes it in one sentence;
bisecting a failing batch re-enters `adversarial-review` or `rework` for the offending change, and
nothing states which, nor whether a bisected change returns to `Q12` or `Q8`.

### 1h. Internal defects and enhancements

Same graph as 1c/1e with the external-only steps removed: no `sanitize`, no `quarantine`, no rate
limit. `dedupe` and `separate-defects` run first. An internal issue derived from untrusted content
inherits `sofa:untrusted`. Issues filed by an agent link to the work item and step run they came
from; issues filed per period are capped so the factory cannot flood itself.

### 1i. KTLO

```
scan-toolchain (scheduled compute) → assess-finding → group-updates → Q7
CVE event trigger → Q10 at once, bypassing schedule and limits
```

CVE findings are `very high` priority; other findings normal or low. Updates below a configured
risk level merge without further review. Vulnerability fixes bypass the schedule and the limit on
open updates.

### 1j. Refactoring

```
gather-statistics (scheduled compute) → generate-refactoring → Q7
```

Refactoring and KTLO get a configurable share of the project budget so they are not outranked by
work with direct customer value; the Coordinator can ask for budget changes based on failure and
missed-defect rates.

### 2a. Self-improvement

```
scan-retrospectives → generate-retrospectives → tooling/skills/routing issues
→ compare-actual-to-estimate → experiments → Q13 enhancements
```

Sofa is its own customer and needs its own budget. **Gap G4: `Q13 enhancements` has no consumer
process.** §2a ends by writing into it; no process reads it, so these changes can never reach
`Q7`.

## 4. Gates

A gate is a wait expressed as an issue that blocks its waiters, not an agent that polls
(Beads' own words). Two deadlines are configured per gate and the action on passing is defined,
because these are exactly the points where the factory gets stuck quietly.

| Gate | Beads type | Deadline | On passing |
|---|---|---|---|
| Interview loop (1d, 1e, `ask-the-expert`) | `bead` for a reply, `human` for a decision | 1d: generous; 1e and `ask-the-expert`: the deadlines in Common Activities | 1d continues to the second step; 1e and `ask-the-expert` escalate per the blurb's contract |
| CI checks (1g) | `gh:run` / `gh:pr` | per project, `timeout` on the gate | escalate: the change is not merged |
| Human approval (1g) | `human` | per project | the change is parked; the Workbench inbox carries the decision |
| Cooldown (1i) | `timer` | configured | integration proceeds |

`bd gate check` must run on a schedule or nothing closes: it is the runner's job (§5). A
`timer` gate counts from when the molecule is poured, not from when its blockers close
(Beads' own caveat) — an exit-gate timer therefore runs alongside its preparation task, which is
what a cooldown wants and not what a deadline-after-an-event wants.

**Gap G5 — gate deadline semantics are missing for the decisions we need.** Beads has no
timeout semantics beyond `timer`, and `gh:*` timeouts escalate rather than act. Our requirements
need "if the reporter does not answer in time, continue with the second step" — a *branch* on
timeout, which a gate cannot express. The runner must own that: watch the deadline, and on passing,
close the gate and take the alternate branch.

## 5. What the runner must supply

These are the requirements' features that Beads has no concept for. Verified against Beads'
documentation in November 2026; see [Beads Formula Assessment.md](Beads%20Formula%20Assessment.md)
for the evidence. Each line is a component of the thin process runner in Appendix B.

1. **Queue drain and selection.** `bd ready --label=sofa:q-<queue> --sort=priority` plus
   atomic claim (`--claim`, or `bd update <id> --claim`).
2. **Ordering beyond priority.** Priority is a fixed integer 0–4, so the project's priority scale
   is a config mapping, and the starvation rule (age → priority promotion) is a runner rule.
   **Gap G6**: no anti-starvation rule exists; `Project Configuration/priority.yaml` carries
   `starvation: unresolved`.
3. **Budget ledger.** No cost or budget concept in Beads. Ledger per installation/project/period,
   cost attributed to the step run, rolled up task → issue; `waste` = failed step runs;
   flat-rate subscriptions distributed over steps proportional to tokens.
4. **Concurrency and agent pools.** Limits per project, queue, model provider and shared resource;
   pool size between a configured minimum and maximum scaled with waiting work. Beads has no
   scheduler.
5. **Triggers.** Interval, calendar, condition check, event, manual; push and pull events;
   idempotence of repeated events. `defer_until`/`due_at` exist in Beads; the trigger engine does
   not.
6. **Pause and resume** of a project or the whole installation.
7. **Step-run audit.** Prompt, model response, tool calls, token counts, cost, duration, outcome,
   skill version, experiment assignment. Beads' audit trail records issue mutations, not model
   runs: this is Langfuse, joined to the work item.
8. **Step configuration.** Which skill, which model, which reasoning effort runs a step. Beads'
   own advisory keys (`execution_suggested_model`, `execution_reasoning_effort`,
   `execution_agent_type`) carry the hint; the runner enforces it, because those keys are
   "capability-tier suggestions, not runtime bindings".
9. **Graph extension at runtime.** Branching on values discovered mid-flight (severity, risk,
   reproducible, duplicate) cannot come from a formula condition; the runner creates the next
   issues and dependencies.
10. **Gate evaluation loop.** `bd gate check` on a schedule; deadline handling per Gap G5.
11. **Sandbox and workspace lifecycle.** git worktree creation, container, removal after close.
12. **Retry with increasing delays, and the failed-work queue.**
13. **Untrusted-label inheritance** along links. Nothing in Beads propagates labels.

## 6. Budgets

| Ledger | Scope | Rule |
|---|---|---|
| Project budget | per period | limits which tasks get implemented and total throughput (§Goals) |
| Queue share | per queue | `priority.yaml budget_shares`: development / refactoring / ktlo, so refactoring and KTLO are not permanently outranked (§1j) |
| Intake budget | per reporter, per period | a flood of issues cannot use up the project budget (§1a) |
| Step estimate | per step, before running | band from `estimate-bands.yaml`; the runner reserves the band's `budget_class`, then records `actual_cost` |
| Step actual | per step run | the number that enters the ledger; attributed to the run, not to the model |
| Sofa's own budget | separate | Sofa is its own customer (§2a) |

Attribution, per §3: issue cost = sum of task costs, task cost = sum of step runs, waste = cost of
failed step runs; a flat-rate subscription's dollars are distributed over the steps that used it
proportional to tokens, and unused quota is waste that is **not** attributed to a task.

## 7. Gaps exposed by writing this down

| # | Gap | Where | Needs |
|---|---|---|---|
| G1 | Queue ownership per project vs per installation | §1 | Deferred with multi-tenancy; keep the encoding stable |
| G2 | The implement-and-verify loop's shape: which failures loop back, the score threshold that is a failure, workspace reuse | §1f | A rule per sensor, plus thresholds in configuration |
| G3 | The merge queue as a graph: what a bisected change does, and which queue it returns to | §1g | Specify; currently one sentence |
| G4 | `enhancements` queue (§2a output) has no consumer process | §2a | A process that reads it, or route §2a output into `Q6 internal-issues` |
| G5 | Gate deadlines need a branch on timeout, which gates cannot express | §1d, §1e, §1g | Runner-owned deadline handling |
| G6 | No anti-starvation rule for `ready-for-implementation`, which must never be empty | §3b, `priority.yaml` | Age-based promotion rule |
| G7 | Budget attribution across flat-rate subscriptions is an estimate, not a measurement | §374 | Keep the estimate flag in the ledger so experiments do not read it as data |
| G8 | Three steps have no skill drafted yet: `define-done`, `related-tasks`, and the §1j generator that must differ from `classify-work-items` | §1c, §1f, §1j | Draft them |
| G9 | `separate-defects` and `scope-check` reuse `classify-work-items` with different outputs; nothing says whether that is one skill with a mode or two skills | §1h, §1e | Decide before installing |
| G10 | The two named "architecture rules" and quality-grade sensors in §1j are listed as requirements but appear in no step: they are enforced on every pull request (§1g `adversarial-review`) and tracked per component, and neither step is in a graph | §1g, §1j | Add as configured sensors of `adversarial-review` |
