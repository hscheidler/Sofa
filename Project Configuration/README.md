# Project Configuration — vocabularies

Layered per §Configuration: installation defaults → team → project. These
files are the project layer for Chufu.

Vocabularies (severity, risk, cost bands, priority) are guides: the process
runner injects them into the classify step's prompt as a Project vocabulary
block, so skills classify against criteria, never against level names.

Contract:

- Every level must define `criteria` (observable decision rules), `effect`
  (what the factory does differently at that level), and a `boundary` rule
  for partial matches. A vocabulary with levels lacking criteria fails
  validation and the process is not activated (§Configuration: validated
  before it becomes active).
- `unknown` is always a permissible classification; skills must not force
  a level to fit.
- Display names are configurable (localization): the internal name is the
  stable key; `display` is what the Workbench and trackers show.
- In classification reports, render each categorical field as
  `<ASCII rank>-<localized display>`, using `classification.report_ranks` in
  [the profile](process.mvp.yaml). Sort ascending; never derive the number
  from translated text. Severity, risk and cost show the largest first.
  Work class and disposition use a fixed grouping order, not a value judgment.
  Impact groups the stated workflow outcome (blocked, wrong result, degraded),
  indirect maintenance value, or a prospective benefit. Likelihood describes
  **occurrence in that workflow**, not confidence or a customer incident rate
  inferred from a test; distinguish recurring, rare and single observations.
  Preserve the narrative and population alongside both labels.
- `8-Unknown` means no supported rating; `9-Not applicable` is used only
  where the dimension does not apply. **Priority never uses N/A**. Its
  known ranks are the Beads integers 0–4; `8-Unknown` is a display label,
  not a sixth Beads priority and never a value to write to the native field.
- Return a `disposition` independently of class and priority. **Clarification
  needed** identifies an intent, contract or scope choice that changes a
  rating or whether work exists. State the alternatives, ask the deciding
  question and keep only ratings true across them. **Evidence needed** means
  the intent is known and a check or measurement is missing. **Context only**
  requires a reason, not a rank invented for a non-task. **Assessed** does
  not mean approved. An unmeasured performance enhancement is positively
  classified as backlog by the [priority rule](priority.yaml), not unknown.
- The [risk rubric](risk.yaml) includes reversibility **after use**. A rollback
  requiring coordination, migration or restore is at least **High**; irreversible
  effects without a verified recovery path are **Extreme**. A cheap revert never
  cancels a higher risk from an API, architectural change or missing test coverage.
  Record how prior state would be restored, not just that a commit could be reverted.
- The runner validates: unique names, criteria reference observable facts,
  effects name real ids and every effect key appears in the table below. An
  effect whose value does not resolve fails activation (§Configuration:
  validated before it becomes active).

## Effect keys

Effects are machine-readable on purpose: the runner acts on them, so prose in an
effect is a note the factory cannot validate or measure, and a sensor signal
that only a sentence describes cannot be checked against the change (§Goedel's
Law).

| Key | Value | The runner resolves it against |
|---|---|---|
| `verify_rounds_max` | positive integer: corrective rounds the task may still use | — |
| `review_perspectives` | list of review skill ids | skill bindings in the process profile |
| `review_extra_perspectives` | list of review skill ids added to the above | ditto |
| `reviewers_max` | positive integer: separate reviewer agents | — |
| `verification_sensors` | `default`, `full`, or any other name in the profile's `sensor_sets` | the process profile's steps |
| `acceptance_tests_pre_implementation` | `true|false` | the `define-done` step |
| `plan_reviewed_before_implementation` | `true|false` | the plan is reviewed before `implement` runs |
| `human_gate` | `none` or `required` | the profile's human-gate channel: the task is marked for the gate and waits there; the MVP has no inbox yet, so marking it is the whole effect |
| `priority_floor` | integer 0–4, the Beads scale | Beads *priority* directly. The priority vocabulary's display names are localization only: a floor never names a level, because a project may rename or add levels while Beads' integer scale is fixed |

Combining two vocabularies on one task: caps take the **minimum**, lists take
the **union**, `human_gate` is `required` if either says so, booleans are **or**.
An effect key outside this table is a configuration error, not a comment. A level
may omit a key it does not change; omitting `verification_sensors` means `default`.

**No level turns the build rule off.** The configured checks (`check-build`) and the
task's own done criteria run for every task at every risk and severity level: the
application build and the full unit-test suite must pass on the candidate revision
without a new compiler or analyzer diagnostic. Risk and severity decide how much
review follows and how many corrective rounds are left, never whether a clean build
and passing tests are required — a task that skips that check is a task that can be
called done without evidence, which no level may allow (§Goedel's Law).

Skills read this block through the runner; they never open these files.

The **sandbox and grants** data (`sandbox`, `grant_default`, `grants` in
[process.mvp.yaml](process.mvp.yaml): per-step tool and network grants, the
credential broker, per-platform isolation) encodes [Requirements.md](../Requirements.md)
§6 Security. It is not a vocabulary effect — it is a security rule the runner
enforces, and it is operator-controlled: configuration stored in a project
repository is treated as untrusted and may not name a command, credential source,
or tool endpoint, so it cannot widen a grant or move the broker. The profile states
per-platform isolation explicitly — the Windows host never builds or tests Chufu
natively; `check-build`, `implement` and `merge` run only inside the linux container.

[process.mvp.yaml](process.mvp.yaml) specifies Chufu Milestone 1. Budget policy lives there, not
in the priority vocabulary. All classes draw from the same pool. Severity has separate
`indirect_criteria` for maintenance work. Risk sets the task's **corrective rounds**;
cost band sets a single step's **agent iterations**. Neither resets on rework or recovery
of the same task or step, respectively. Infrastructure `retry.max` includes the first
attempt; there must be exactly `max - 1` delays.

## Required operator settings

`operator.<name>` refers to an operator-controlled installation binding. These values depend
on the subscription, host or recovery objectives; a missing binding is a configuration error,
not zero, infinity, or permission to guess.

| Binding | Required value and validation |
|---|---|
| `soft_limit_usd`, `hard_limit_usd` | Per Chufu budget period, `0 < soft <= hard`; warn at soft, refuse spending beyond hard. An estimate of subscription dollars is not a provider quota; respect the provider's actual limits as well. |
| `budget_classes` | `minimal`, `standard`, `generous`, each with a positive token ceiling and a positive USD reservation for priced models; ceilings are nondecreasing. Strata still has token, iteration and host limits. |
| `copilot_variants`, `strata_model` | Two distinct Copilot variants per tier (cheap, medium, expensive), with provider/model/version/options, positive input/output USD per token for estimated attribution and an output-token ceiling; one named local model. Check actual identities on fallback; if independence from the implementer cannot be met, wait or park rather than self-verify. |
| `gate_timeout`, `stall_timeout`, `step_timeout` | Positive durations; stall timeout cannot exceed step timeout. Beads gate expiry parks and notifies; it does not approve. |
| `recent_closed_window`, `diagnostic_task_limit` | Positive lookback duration for deduplication against closed items and positive maximum number of diagnostic tasks per source issue. |
| `host_limits` | Finite worker CPU quota, memory bytes, workspace/artifact bytes, and minimum free memory and disk bytes reserved for the runner/store. Reject settings incompatible with host capacity. Pause admission and notify before consuming the reserve. |
| `recovery_limits` | Finite retention periods and byte caps for logs/traces, artifacts and backups; positive backup interval, retained recovery window, restore-time target, and a backup destination outside the instance. The window must cover at least one backup interval. Never evict the only recoverable copy of open work to meet a cap. |

## Activation and preview

Validate the **effective** profile before dispatch. Resolve operator values and skill bindings
(including review perspectives), check vocabulary keys and limits, walk each input and failure
route, and reject queues with neither a consumer nor an explicit operator/terminal outcome.
Refuse to start metered work if the ledger or required gateway metering is unavailable.
Preview the route and budget pool for one imported defect, enhancement and refactor, including
duplicate, failed review, exhausted round limit and human-gate approval outcomes. Preview must not
create items, start agents or spend budget. Existing work keeps its validated profile version.

### Operator file for the M1.0 CLI

Pass `--operator PATH` before `validate`, `preview` or `baseline`. The YAML
file is an operator-owned mapping keyed by the binding names above (no
`operator.` prefix). Keep it outside Chufu. No subscription rates or model IDs
are supplied by Sofa. The nested shapes are:

| Binding | Shape |
| --- | --- |
| `budget_classes` | `minimal`, `standard`, `generous`: each has integer `tokens` and numeric `usd`. |
| `copilot_variants` | `cheap`, `medium`, `expensive`: two mappings each. Each has `provider: copilot`, `model`, quoted `version`, `options` (mapping), `input_usd_per_token`, `output_usd_per_token`, `max_output_tokens`. Identity includes options; changing a price is not a different identity. |
| `host_limits` | Numeric `cpu` (cores), integer `memory_bytes`, `workspace_bytes`, `min_free_memory_bytes`, `min_free_disk_bytes`. Workspace includes artifacts; worker allocation plus reserve must fit available capacity. |
| `recovery_limits` | Integer `log_bytes` (logs and traces), `artifact_bytes`, `backup_bytes`; durations `log_retention`, `artifact_retention`, `backup_interval`, `backup_window`, `restore_target`; `backup_destination` as an off-instance `s3`, `ssh` or `https` URI without credentials. M1.0 checks its form, not its reachability or recoverability. |

Duration bindings use a positive integer followed by `s`, `m`, `h` or `d`.
The four scalar timeouts/windows, `diagnostic_task_limit`, `strata_model`,
`soft_limit_usd` and `hard_limit_usd` are also required. The validation command
does not probe paid providers or start workers.
