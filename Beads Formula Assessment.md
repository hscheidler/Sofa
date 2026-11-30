# Beads Formula Assessment

**Question:** can Sofa's workflow be carried by a Beads formula, or does it need features Beads
does not have?

**Sources:** Beads docs, read November 2026 — `/workflows/formulas`, `/workflows/gates`,
`/workflows/molecules`, `cli-reference/ready`, `cli-reference/merge-slot`, `core-concepts/labels`,
`core-concepts/metadata`. Beads v1.3.4 baseline; repository `gastownhall/beads`.

## Verdict

A formula carries **one work item's step graph and its waits**. Sofa needs that shape, so the
formula vocabulary is worth knowing. It does not carry **the factory**: routing between queues,
branching on values that only exist after a step ran, budgets, scheduling, the audit trail, or the
step→skill/model binding. Those are the runner. The recommendation is therefore: use Beads for
storage, claims, dependency semantics, link types and gates; keep the process graph in the
runner's own configuration ([process.mvp.yaml](Project%20Configuration/process.mvp.yaml)) and not
in formulas. The reasons are below, and the same page lists what Beads gives us so that the runner
stays thin.

## What a formula actually expresses

```toml
formula = "external-defect"
version = 1
type  = "workflow"

[vars.work_item]
required = true

[[steps]]
id = "reproduce"
title = "Reproduce {{work_item}}"
description = "…"
needs = ["classify"]
condition = "{{reproducible}} == true"     # evaluated at POUR time, not at step time

[[steps]]
id = "approve-deploy"
type = "gate"                            # step is the prep task, gate blocks after it
[steps.gate]
type = "human"                           # human | timer | gh:run | gh:pr | bead

[[steps]]
id = "merge-results"
needs = ["fan-out"]
waits_for = "all-children"               # fan-in over children created at runtime
```

Step fields per the docs: `id`, `title`, `description`, `needs`, `condition`, `waits_for`,
`type` (issue type or `"gate"`), `[steps.gate]`, `{{var}}` substitution. Gate fields: `type`,
`await_id`, `timeout`, `repo`. Formula types: `workflow`, `expansion`, `aspect`.
`bd cook` → proto, `bd mol pour` → molecule, `bd mol bond` A B [--type parallel|conditional] →
compound graph, `--ref arm-{{name}}` → dynamic bonding, `--dry-run` → preview.

## Where the formula does not fit

| # | Requirement | Formula gap | What carries it |
|---|---|---|---|
| 1 | §1a–§1j are ten processes over shared queues; an item enters at a queue decided by its class | A formula instantiates one graph; it cannot move an item between graphs | runner: queue label + `bd ready --label=…` |
| 2 | Branching on results: reproducible, duplicate verdict, severity, risk, work class | `condition` is evaluated against pour variables at pour time, before any step ran; a step whose dependency was dropped fails validation after v1.3.2 | runner creates the next issues and `bd dep add`s them; or bonds a sub-molecule at the decision point |
| 3 | Step→skill, model, reasoning effort, sandbox, cost class | formula steps have no model/skill/cost field; `execution_suggested_model`, `execution_reasoning_effort`, `execution_agent_type` are advisory metadata for agents, "capability-tier suggestions, not runtime bindings" | runner config, hints mirrored into `metadata` for observability |
| 4 | Budgets: per project, per queue share, per reporter at intake, per step estimate vs actual, waste | no cost, budget or consumption concept anywhere in the store (the only `Cost` in the docs is a free-text lint section) | ledger in the runner, joined to step runs |
| 5 | Priority: project-specific scale, overrides, starvation prevention | priority is one integer 0–4; `--sort` offers `priority`, `hybrid`, `oldest` but no promotion rule and no per-queue share | `priority.yaml` mapping; no age promotion in M1 |
| 6 | Deadline-triggered branch: "if the reporter does not answer in time, continue with the second step" | gates wait; `timer` closes when the duration elapses and `gh:*` timeouts escalate rather than act; no timeout semantics beyond `timer` | runner watches deadlines, closes the gate and opens the alternate branch (Gap G5) |
| 7 | CI wait | gates watch GitHub only: `gh:run` and `gh:pr` via `gh`. Chufu is on Codeberg: no adapter exists | M1 builds the application and runs all unit tests locally; no hosted CI gate ([Appendix B](Requirements.md)) |
| 8 | Step-run audit: prompts, responses, tool calls, tokens, cost, duration, outcome, skill version, experiment assignment | the audit trail records issue mutations, not model runs; `metadata` can hold the ids | Langfuse traces, joined by step-run id; ids on the bead |
| 9 | Triggers: interval, calendar, condition, event, manual, push/pull, idempotent | none; `due_at`/`defer_until` park work but nothing fires it | runner |
| 10 | Pause a project or the installation; adopt running agents after a restart; concurrency limits per project/queue/provider/resource | nothing schedules; `--claim` is atomic but unbounded | runner |
| 11 | Untrusted-label inheritance along links | nothing propagates labels or metadata | runner |
| 12 | Retries with increasing delays, then the failed-work queue | none | runner |

## What Beads gives us — keep, do not rebuild

| Feature | Use |
|---|---|
| Epic + children = molecule; steps flow through `bd ready` | one Sofa issue = one molecule; tasks and plan steps are its children |
| `blocks`, `parent-child`, `conditional-blocks`, `waits-for` blocking; `related`, `discovered-from`, `replies-to` non-blocking | `conditional-blocks` is the error-handling path (§1f loop-back); `discovered-from` is how an agent files an issue it found during a step (§1h) |
| `bd ready --label … --label-any … --label-pattern 'sofa:q-*' --exclude-label … --metadata-field k=v --has-metadata-key … --sort priority|hybrid|oldest --limit -n --unassigned --claim --json` | queue drain and atomic claim in one step |
| `bd ready --mol <id>`, `--gated`, `--parent` | resume the right molecule after a gate closed |
| `bd blocked`, `bd dep tree`, `bd mol show --parallel`, `bd mol progress` | the dashboard's blocked-work and throughput views |
| `bd close <id> --continue`, `--reason`; closing the last step closes the root when the root is a poured molecule or a `template` epic, otherwise `bd epic close-eligible` | step sequencing without the runner guessing the next step. Note: `bd close` refuses when actor ≠ assignee; with `--json` the entry names the root or the reason |
| `bd gate create/add-waiter/check/resolve`, `[steps.gate]` | interview loops, cooldowns, human sign-off — waits, not polling agents |
| `bd merge-slot create/check/acquire/release`, `metadata.holder`, priority-ordered `metadata.waiters` | the merge queue's exclusive-access primitive; build rebase-onto-target, re-verify and bisect on top of it (Appendix A updated) |
| `bd remember` / recall | project memory (§7), used by Appendix B |
| wisps, `bd mol squash`, `bd mol burn`, `template` label | ephemeral bookkeeping, and history summarized instead of filling context |
| `bd serve` (OpenAPI at `/v0`, claims arbitrated in the SQL server, token-file auth, loopback) | one transport for the runner instead of forking `bd` per call. Note: hooks and the per-command auto-commit do **not** run under `bd serve` |
| `metadata` as arbitrary JSON | the Sofa extension block, kept out of core fields (Beads' own project charter says prefer metadata over new native fields) |

## Traps found while reading

- **Custom issue types need registration.** `merge-request`, `convoy`, `molecule`, `gate`, `event`,
  `agent`, `role`, `rig` are advertised in `--help` but rejected until
  `bd config set types.custom` names them (issue #1727); a formula step type that is neither
  built in nor registered falls back to `task` with a warning. Core types: `bug, task, feature,
  chore, epic, decision, spike, story, milestone` plus system types `message, molecule, gate,
  event`.
- **Cross-rig bead gates never resolve on their own**, and prefix routing cannot open a proxied
  target rig (issue #5861). Multi-project work must not rely on either.
- **A `timer` gate counts from when the molecule is poured**, not from when its blockers close. An
  exit-gate timer runs *alongside* its task. Fine for a cooldown, wrong for a deadline-after-event.
- **`waits_for = "all-children"` / `"any-children"` need `needs`** naming the spawner; a bare gate
  with neither is rejected at cook time.
- **Steps run in parallel unless `needs` says otherwise**, and a numbered title does not create
  sequence. Dependency direction reads "B needs A": `bd dep add B A`.
- **`metadata` values are not propagated by any link**, and `--metadata-field` matches
  top-level string fields only — hence the queue-as-label decision in
  [Process Definition.md](Process%20Definition.md).

## Consequence for Appendix B

Adopt from Beads in M1: the store, epic/child structure, link types, labels as queues,
manual decision gates, `bd remember` and `bd serve` as transport. The local build/test
merge metric does not require `bd merge-slot`; that primitive is for the later merge queue.

Build in the runner: the process graph, queue draining, budget ledger, priority mapping and
starvation, deadline-triggered branches, retries and the failed-work queue, step→skill/model
binding, agent pools and concurrency limits, triggers, pause/resume, audit join, untrusted-label
inheritance. That is the "thin bespoke process runner" of Appendix B, and its duties are
enumerated in [Process Definition.md §5](Process%20Definition.md).

Do not adopt formulas now: they would carry neither the queue level nor the mid-flight branching,
and every reason to keep the graph outside Beads is also a reason to keep it in the runner's own
config — where the MVP can read it, and where switching to SQLite per Appendix B does not force a
rewrite. Reconsider only if graphs become shared across projects, where `bd cook` +
`bd mol bond --ref` could then carry fan-out.
