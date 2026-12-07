# Appendix B implementation plan: Chufu

[Appendix B](Requirements.md#appendix-b-minimum-implementation-to-experiment) has two releases: **M1 works the trusted Chufu backlog; M2 adds expert and human conversations without stopping M1 work.** The gates below are increments of those releases, not additional product requirements. The [M1 profile](Project%20Configuration/process.mvp.yaml) defines the routes and checks; the [operator bindings](Project%20Configuration/README.md#required-operator-settings) and [work item schema](Work%20Item%20Schema.md) define what must be available at dispatch.

## Starting point

Read-only checks in the existing [Chufu devcontainer](../b-tree/.devcontainer/devcontainer.json) found the following. These observations are not an acceptance run.

| Observed | Consequence for implementation |
| --- | --- |
| Linux user `vscode`; checkout mounted at `/workspaces/b-tree`; `b-tree-devtools` mounted at `/home/vscode/devtools`. OpenCode v2.4.5 exposes `run --format json`, `--model` and `--session`. CMake 4.3.2, Clang, clang-tidy and cppcheck resolve there. | Reuse the running container. Select it by workspace label, set the working directory and login-shell PATH explicitly, and run each task in a runner-owned Git worktree. Do not rebuild the container or reuse the developer's build, database or log directories. |
| Inspected HEAD: `45e486e3d460d59370dc08b746d3b610169610c3`. The mounted [TODO](../b-tree/TODO.md) is modified (observed SHA-256 `3af7706b5add17ca81c7cae7f97968d30a1d25d1b2433f4b484740cc0fcfce0c`). | At experiment start, record the actual base revision **and snapshot the offered working-file bytes**. Import that snapshot, not an assumed `HEAD:TODO.md`. Leave the checkout, local edits and branch untouched. |
| `bd` and `litellm` did not resolve on the probed agent PATH. This does not determine whether services are available elsewhere. | Test the actual operator-owned endpoints before activation. Do not infer readiness from installed binaries, contact a paid model during preview, or silently substitute another store. |

**Boundary:** only Chufu's TODO is imported. No external tracker, sanitizer pipeline for external input, scheduled refactoring/KTLO producer, forge push/PR, hosted CI, deployment, or separate Sofa budget. This privileged development container is for the trusted experiment, not an isolation claim for untrusted submissions.

## M1: run Chufu's backlog

### M1.0 - Establish the baseline and a no-spend preview

Implementation: see [Running M1.0](appendix-b-runbook.md#running-m10) for the preview, validation, isolated baseline and test commands.

**Build:** Create an experiment-local Git ref at the selected base and an isolated worktree inside Linux. Record the TODO snapshot, tool versions, and process/skill versions. Load and validate the effective profile, including queue consumers, failure routes, skill bindings, vocabulary effects, limits and model identities. Separate preview from activation.

**Pass when:**
- Preview a mixed selection from the snapshot: for each entry show its heading, supporting text, proposed intake record, possible routes and shared pool. Running preview twice leaves work-item, session and ledger counts unchanged and sends no provider requests.
- In a disposable worktree, configure the unchanged base and run `./b.sh -a -u`; the wrapper builds the unit-test executable before running it. Retain both command results, test counts and diagnostics. A red or incomplete baseline blocks the live run; even a green baseline is not a candidate merge.
- Negative configuration tests reject a missing rate, an unresolved review skill, a queue without a consumer, and an unsafe host limit **before dispatch**. Record missing operator settings as blockers; test fixtures are not production defaults.

### M1.1 - Make work records and intake repeatable (after M1.0)

Implementation and reproducible store checks: [Running M1.1](appendix-b-runbook.md#running-m11).

**Build:** Use `bd serve` for Beads work records, labels, parent/child and blocking links, atomic claims and manual gates; use `bd remember` for sourced project memory. Probe these capabilities against a disposable store, including persistence after restart (the HTTP service does not run per-command auto-commit hooks). If Beads cannot meet the contract, record the failing test and operator decision, then run the same conformance tests against the SQLite fallback before proceeding.

**Pass when:**
- Freeze an expected entry list for a small real TODO excerpt: include the nested allocator proposal, an ObjectManager finding with its continuation, and two independently written overlapping findings. Compare IDs **and full context** after two imports and after interruption midway through one import. Exactly one unclassified `internal-issues` record exists per source entry; no child task or implementation claim exists. Keep a stable source-entry key, not just a line number or whole-file hash.
- Show that source replay and semantic duplicates are different: the two distinct findings survive import; intake can later link one to the other. Race two consumers for one ready item: exactly one owns it. Restart the store and recover its links, owner, gate and a memory entry with source task/step.

### M1.2 - Admit, run and account for one step (after M1.0; integrate with M1.1)

Implementation and no-spend conformance: [Running M1.2](appendix-b-runbook.md#running-m12).
Local conformance uses real OpenCode and Beads. A separate **three-model live pilot** in Chufu
ran three synthetic category-only items through Beads -> Sofa -> OpenCode -> LiteLLM and back
to Beads, one each on local Strata/Qwen, OpenRouter Nemotron 3 Ultra Free and ERNIE 5.5 Flash
Preview Free. The shared ledger settled three distinct receipts (3,073 input and 2,595 output
tokens, $0); the two dedupe cursors and one clarification cursor survived a Beads HTTP restart.
Each run retained its handover and retrospective. Langfuse delivery was explicitly deferred,
not acknowledged. The pilot did not activate the Chufu backlog or validate the Copilot tiers.

**Build:** Coordinator selects unblocked affordable work by priority, oldest first on ties. Runner claims it, opens/reuses its worktree and invokes headless OpenCode with a pinned skill, session and requested model. Join work item, step attempt, actual model, process version, hand-over, retrospective and self-hosted Langfuse trace by durable IDs. Reserve before dispatch and settle usage once per request in a durable ledger, not from trace counts.

**Pass when:**
- With a deterministic provider, replay one completion twice: one charged request, one step transition and one linked trace. Show structured hand-over and retrospective. Then smoke-test the actual OpenCode -> LiteLLM -> Copilot and local Strata routes under operator-supplied limits before enabling live dispatch.
- Validate six distinct Copilot variants (two per price tier), input/output rates and output caps. With one shared Chufu pool, spend on diagnostics or rework reduces what is available for implementation. At soft limit warn; at hard refusal keep work queued and alarm. Do not unpause before the provider-reported reset or an authorized manual action. If the ledger or required database-backed gateway metering is unavailable, start no chargeable work.
- Offer two Strata requests: at most one runs; tokens and iterations are metered locally even at zero marginal dollar cost. Exercise per-step iteration exhaustion independently of task correction limits. Demonstrate eligible fallback on provider failure and refusal if the actual fallback would make the implementer define done, verify or review its own work.

### M1.3 - Turn unclassified issues into eligible tasks and durable decisions (after M1.1-2)

Implementation and reproducible acceptance: [Running M1.3](appendix-b-runbook.md#running-m13).
The mixed-excerpt test uses the real store and ledger with deterministic model
results. Human decision deadlines belong to the runner, not a Beads timer.
A separate local Strata run classified the real benchmark-driver entry against
the pinned generator CLI (`--duration 60` rejected), distinguishing a new
measurement capability from a speedup claim. Its isolated Beads cursor reached
`define-done`, not implementation. No production issue or approval was changed.

**Build:** Apply the profile's category and semantic dedupe steps first. Reproduce defects; record indirect value for refactoring. Classify impact, risk, cost and priority, then define observable done criteria **before** planning linked tasks. The runner owns deadlines; a manual Beads gate suspends only its waiter.

**Pass when:**
- Replay a labeled mixed excerpt against deterministic step results: one confirmed duplicate is linked and closed; one reproduced defect has expected/observed evidence and a regression sensor; one not reproduced records the reason and routes to diagnostic coverage/unsuccessful closure, not implementation. One enhancement and one imported refactor reach planning with direct and indirect value respectively. Any diagnostic tasks are bounded, linked and charged to Chufu. Confirm a live representative case against its evidence, not just its queue label.
- Plan tasks A and B with B blocked by A. Only A is claimable until A closes; no task without criteria, classification or required links is offered. An empty implementation queue with upstream work triggers intake; one with gates or blockers reports why it is empty.
- In the classification report, sort localized labels by their numeric prefix. An unmeasured performance-only enhancement ranks `4-Backlog`; a scope choice that changes cost gives `Clarification needed` and unknown cost without erasing an independently supported priority. No `N/A` priority or display-only rank is written to Beads.
- Exercise the one-way-door rule on the same otherwise-local change: a verified local rollback leaves ordinary risk unchanged, a coordinated restore is at least high, and irreversible effects without verified recovery are extreme. An easy revert must not lower an already extreme architectural risk.
- Open a required decision or risk approval on A. Persist question, owner and deadline; another eligible task progresses in the released slot. Test manual approval, denial and expiry separately: record actor/time and answer or timeout; only approval resumes the waiter, once. Denial parks with a reason; timeout parks and notifies even after restart.

### M1.4 - Deliver one locally verified candidate, including rework (after M1.2-3)

**Build:** Protect the acceptance tests before implementation, run computational checks, verify each criterion and test integrity with a different model, then perform the configured risk/severity review. Preserve findings and approvals against the reviewed change. For both pre-review checks and the local merge gate, run the profile commands **in order, in the candidate worktree**:

```sh
./c.sh -c -d -s -a
./b.sh -a -u
```

Those two commands cover the M1.0 baseline. For the M1.4 **merge** metric the profile also requires evidence that `Chufu_Database` itself linked at this revision; the wrapper's `-u` target does not link the application.

Operator-approved exception for the experiment: strict is the default. An explicitly
enabled run may accept the single pinned `WAL record roundtrip + CRC validation`
skip, with its original reason, source blob and full inventory. Keep it visible as a
skip; do not waive any other failure or retrospectively mark the original baseline green.

**Pass when:**
- Retain base and candidate SHAs, commands, exits, suite selection and totals, analyzer/sanitizer diagnostics, per-criterion verdicts, review and any required approval. The unfiltered unit suite must finish and pass on the **same revision** that built the application. Demonstrate rejection of a filtered or interrupted suite, missing evidence, a changed revision, a weakened protected test, a failed criterion, and a diagnostic even if the wrapper exits zero. A review prediction is not a review verdict.
- Force a pre-review failure, a review rejection and a failed merge check. Pre-review correction stays in place; the latter two route the **same task** to urgent rework with the same worktree, evidence and counters. With correction allowance `N`, allow exactly `N` corrective rounds after the initial attempt, including a test-only correction; the next required correction parks the task in `failed-work`. An infrastructure retry is not a fresh allowance.
- On the passing path, record one accepted task/candidate and advance only the experiment-local ref so later tasks see accepted work. Replaying completion does not advance it again or count a second merge. Never advance or count on partial checks, absent review, or an outstanding required approval.

### M1.5 - Prove interruption, restore and operator recovery (after M1.4; before unattended work)

| Drill in experiment-owned state | Pass condition |
| --- | --- |
| Interrupt the runner and Coordinator **separately** during a step, then specifically after checks finish but before the outcome is reported. Replay the completion event. | Adopt a live session or resume the recorded step. Reuse valid revision-bound evidence. Reconcile claims, dependencies, worktrees, gates, checks, accepted revisions and spend before dispatch. No duplicate tasks, merges or charges; no budget/counter reset. Repeated work is visible as waste; resumed useful work is not. Park genuinely unknowable outcomes with evidence. |
| Set a deliberately low experiment resource cap; simulate a stalled worker, provider outage and expired credentials. | Stop admission before consuming runner/store reserves; expose limiting resource, last progress and blocked IDs. Bounded backoff ends in eligible fallback or a parked item; expired credentials notify the operator. An independent health check notices runner loss. Repair and resume without resetting spending. Do not exhaust the shared host to test this. |
| Take an off-instance backup with open work, uncommitted task changes, a gate and reserved/settled spend. Restore into a separate experiment instance. | Match records, config versions, workspace changes and ledger at the known backup point; identify later actions needing reconciliation. Meet the configured restore-time target before resuming. Under retention pressure discard closed disposable data first; keep outcome/cost summaries and resumable work, or pause and notify. |

### M1.6 - Run and report the experiment (after M1.5)

Implementation and replay commands: [Running M1.6](appendix-b-runbook.md#running-m16).
The bounded devcontainer run is a fixture, not live acceptance. The real
offered snapshot at `757a76f` has 173 source items; live start remains gated
on passing base checks and operator-qualified runtime settings.

Record start time, actual base SHA, input digest and limits; distinguish fixtures/baseline checks from live Chufu work. Run for **at least seven days or until the offered work is exhausted**. Waiting for approval, budget or resources is not exhaustion. Record stop time and reason; label early exhaustion as backlog completion, not a week of uptime.

**Pass when:** An operator can reproduce the report from work records, checks and ledger: elapsed time, unique successful merges, throughput, parked/blocked IDs and reasons, peak work in progress, repeated-work waste, tokens/iterations and attributed spend versus limits. From the starting revision, compare review failures, rework and later defects/reverts with cost and throughput; give counts, denominators and observation windows. State when too few changes or too little follow-up make the result inconclusive. A green run is evidence for the local merge metric, not for sustained quality.

## M2: add conversations while Chufu keeps working

Build against a copy of M1 state after M1.5. **Exercise cutover during active work**, not only against the finished M1.6 report. If the live offer is already exhausted, demonstrate cutover on a replay and label it as such.

| Increment | Deliverable and pass/fail test |
| --- | --- |
| **M2.1 - Ask the Expert** | Store an agent question and expert reply as a thread on the work item; link the originating step and account for the expert call. A later step can retrieve the thread after restart. Replay delivery: no duplicate reply or charge. Expert advice cannot satisfy a human approval. |
| **M2.2 - Human inbox** | Present the existing Beads decisions, ordered by priority and blocking impact, with owner, deadline, choices and consequences. Support a one-action answer or clarification, reminders and escalation. With a controlled clock, remind and escalate once per scheduled event; timeout never approves. Race a Beads answer with an inbox answer: one audited resolution and one resume, visible through both paths. |
| **M2.3 - Live activation** | Before activation record an open M1 gate, an unrelated running task/session, its process version, and the ledger. Activate M2 without restarting that work. The same gate ID appears in the inbox; answering it resumes the original waiter. The unrelated task finishes under its original version, newly admitted work uses M2, and spend changes only by actual intervening usage. Rehearse disabling the new interfaces: existing decisions remain answerable in Beads. |

**Evidence to retain:** the preflight and input manifest, versioned fixture expectations, gate/trace/ledger IDs, candidate check reports, before/after recovery and cutover snapshots, and the dated run report. Keep fixture evidence separate from live outcomes so a scripted rejection, simulated crash or baseline build cannot inflate experiment results.
