# Beads Formula Assessment

Question: can Sofa's workflow be expressed as a Beads formula, or does it need features Beads
does not have? Answered against Beads' documentation, November 2026 (the repository moved from
`steveyegge/beads` to `gastownhall/beads`).

## Verdict

A formula carries the **shape of one work item's process** — steps, order, fan-in, async waits,
optional steps. It does not carry **the factory's decisions**: branching on values discovered
during the process, budgets, priority policy, scheduling, or the audit trail. Those are the thin
process runner's job, and the runner is what Appendix B says to build anyway.

For the MVP: do not use formulas. Use plain epics with children and dependencies — Beads' own docs
say "a formula is optional — any epic with children is a molecule", and everything valuable about
molecules (`bd ready --mol`, `bd close --continue`, `bd blocked`, `bd mol progress`, gate resume via
`bd ready --gated`) works on an epic without one. The runner materializes the next step when it
decides to. A formula would move the graph into TOML while leaving every decision the runner owns
outside it, and it adds four failure modes of its own (below). Revisit formulas only if the step
graphs become data-driven across projects.

## What Beads gives us

| Feature | Command / field | Used for |
|---|---|---|
| Ready-work query, blocker-aware, sorted | `bd ready --label … --sort priority --claim --json` | Queue drain and atomic claim |
| Queue filtering | `--label`, `--label-any`, `--label-pattern`, `--label-regex`, `--exclude-label`, `--exclude-type`, `-p/--priority`, `--metadata-field`, `--has-metadata-key`, `-a/--assignee`, `-u/--unassigned` | Queues as labels; see Process Definition.md §1 |
| Molecules as step graphs | epic + children, `bd dep add`, `bd ready --mol`, `bd close --continue`, `bd mol bond`, `--ref arm-{{name}}` | One issue = one molecule; steps = children |
| Link types | `blocks`, `parent-child`, `conditional-blocks`, `waits-for`, and non-blocking `related`, `discovered-from`, `replies-to` | `discovered-from` for issues an agent files during a step; `conditional-blocks` for error paths |
| Gates | `human`, `timer`, `gh:run`, `gh:pr`, `bead`; `[steps.gate]` in formulas; `bd gate check` | CI waits, cooldowns, sign-offs — not polling agents |
| Exclusive access | `bd merge-slot create/check/acquire/release`, `metadata.holder`, `metadata.waiters` | The merge queue's serialization is a Beads primitive, not ~200 lines of bespoke code |
| Execution hints | metadata keys `execution_suggested_model`, `execution_reasoning_effort` (`low|medium|high|xhigh`), `execution_agent_type` | Per-step model routing — Beads' own vocabulary, reuse it instead of inventing one |
| Project memory | `bd remember`, `bd recall` | Appendix B's memory usage |
| Summarizing old items | `bd mol squash`, `bd mol burn`, wisps | Requirement 7: history searchable without filling context |
| HTTP work surface | `bd serve` (OpenAPI at `/v0`, claims arbitrated in the SQL server) | The runner talks to one server instead of forking `bd` per call |

## What a formula expresses

```toml
[[steps]]
id = "reproduce"
title = "Reproduce the defect"
needs = ["classify"]

[steps.gate]              # entry-gate: the step waits for the gate before starting
type = "bead"
await_id = "reporter-reply"
timeout = "24h"

[[steps]]
id = "approve-deploy"     # exit-gate: this step is the prep work, the gate blocks after it
type = "gate"
[steps.gate]
type = "human"

[[steps]]
id = "deploy"
needs = ["approve-deploy"]

[[steps]]
id = "deploy"
condition = "{{deploy}} == true"     # omitted from the pour when false

[[steps]]
id = "summarize"
needs = ["fan-out"]
waits_for = "all-children"           # dynamic fan-in on children created at runtime

[[advice]]                           # aspect formulas inject steps cross-cuttingly
target = "*.deploy"
```

Plus bond points for composition, and `type = "gate"` without a `[steps.gate]` block for a hand-
resolved wait.

## What it cannot express

Each line is a requirement in [Requirements.md](Requirements.md) with no Beads counterpart; the
runner must supply it. Numbered as in Process Definition.md §5.

1. **Routing on mid-flight values.** A formula's `condition` is evaluated against the *pour's
   variables*, before the process runs, and a step whose dependency was dropped fails validation.
   Sofa branches on severity, risk, reproducibility, duplicate verdicts — values that only exist
   after a step ran. Beads' mechanism for late shape is `bd mol bond` with `--ref`, driven by code.
   The graph extension is the runner's decision, in every case.
2. **Budgets and cost.** No cost, budget, or consumption concept anywhere in the issue model.
3. **Priority policy.** Priority is a fixed integer 0–4; the project's scale is a config mapping
   and the anti-starvation rule is a runner rule (Gap G6).
4. **Concurrency and agent pools.** Limits per project, queue, provider and shared resource; pool
   size between min and max. Nothing schedules.
5. **Triggers.** Interval, calendar, condition, event, manual, push and pull events, idempotence.
   `defer_until`/`due_at` park work; no engine fires it.
6. **Pause and resume.**
7. **Step-run audit.** The audit trail records issue mutations. Prompts, responses, tool calls,
   token counts, cost, duration, outcome and skill version belong to Langfuse, joined by step-run
   id.
8. **Deadline-triggered branches.** `bd gate check` closes a gate when its condition is met; a
   `gh:*` timeout escalates, a `timer` gate has no timeout semantics beyond waiting. "If the
   reporter does not answer in time, continue with the second step" is a branch, and a gate cannot
   carry one (Gap G5) — the runner watches deadlines.
9. **Label inheritance along links.** Nothing propagates `sofa:untrusted` to derived items — the
   security requirement is unmet by the tracker.
10. **Rollback and roll-forward of policy.** Skill and model versions per step run are ours.

## Beads traps found while reading

- **Unknown keys in TOML are dropped silently.** Verify with `bd formula show <formula> --json`
  before pouring. A silent drop is how a gate or a condition disappears.
- **Gas Town issue types need registration.** `merge-request`, `convoy`, `molecule`, `gate`,
  `event`, `agent`, `role`, `rig` are listed in `--help` but rejected until `bd config set
  types.custom` (or `types.custom` in `.beads/config.yaml`) names them; a step type that is neither
  built in nor registered falls back to `task` with a warning. Core types: `bug, task, feature,
  chore, epic, decision, spike, story, milestone` plus system types `message, molecule, gate,
  event`.
- **Gates watch GitHub only.** `gh:run` and `gh:pr` use `gh`. Chufu is on Codeberg: there is no
  adapter, so the CI gate cannot exist there (Appendix B replaces it with build plus `make test`
  in the container).
- **Cross-rig bead gates never resolve on their own** and prefix routing cannot open a proxied
  target rig ([#5861](https://github.com/gastownhall/beads/issues/5861)). Single rig for the MVP,
  so this does not bite now, but multi-project work must not rely on it.
- **A `timer` gate counts from the pour**, not from when its blockers close: an exit-gate timer
  runs alongside its preparation task. Right for a cooldown, wrong for a deadline-after-an-event.
- **`bd close` refuses when the actor is not the assignee** and a completed molecule root stays
  open when pinned or blocked; with `--json` the step's entry names the root or the reason. The
  runner must handle the root-not-closed case, not assume it.
- **Step-completion hooks are not runnable formula actions.** `on_complete.run` is not a formula
  field; the historical example was invalid. Do not plan side effects on step completion.
- **Hooks and auto-commit do not run under `bd serve`**, and an HTTP claim does not fire
  `on_update`. Anything the runner wants on a mutation must be in the runner, not a hook.
- **Untrusted text must never reach a gate's `await_id` or a gate reason verbatim** — gates are
  evaluated against the real world and their reasons are rendered into agent context.

## Consequence for Appendix B

Adopting formulas now would buy a declarative graph file and `bd mol pour`, at the cost of: no
runtime branching, no budgets, no deadline branches, no audit, no routing policy, plus the silent
key-drop failure mode. The thin runner is the same code either way, so the graph definition lives
in the runner's own configuration ([process.mvp.yaml](Project%20Configuration/process.mvp.yaml))
and survives the planned switch to SQLite unchanged, which a formula would not.

Adopt from Beads instead: epics, dependency and link types, labels as queues, gates where a wait is
real, `bd merge-slot` for the merge queue, `execution_*` metadata keys, `bd remember`,
`bd mol squash`, and `bd serve` as the runner's transport.
