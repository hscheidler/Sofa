# Project Configuration

The scheduling concurrency knobs (`per_project`, `per_queue`, `per_provider`, `per_resource`, `agent_pool`, `max_parallel_requests`) are documented, with their read paths and which of them the controller actually enforces, under [`Process Definition.md` §6 item 4](../Process%20Definition.md). — vocabularies

## Planning order

`scheduling.planning_order` declares the order in which the controller serves
the process steps. The controller reads it from `project_planner.steps`, the
map the planner emits, keyed by a `process.step` name such as
`implement.implement`, and `Controller.ordered_steps` returns it unchanged.
In a profile the key sits under `scheduling`, beside `selection` and
`concurrency`.

Fallback when the key is absent: the controller serves the **planner emission order**
with **no reversal**; an unconfigured profile keeps exactly the order the
planner produced.

The old served order was implicit, keyed on `queue`-presence in a step
rather than on this list: a step that named a `queue` made
`Controller.ordered_steps` serve the planner list in reverse, so the step
that filled a queue came before the step that drained it, and the shipped
lists had to be written backwards to compensate. That reversal is gone; the
lists in [process.mvp.yaml](process.mvp.yaml) and
[process.sofa.yaml](process.sofa.yaml) now reproduce today's **served order**
directly, so declaring the key changes nothing that runs.

Entries are served in the list's own order, first to last, and the lists must
name the steps the shipped processes declare; a profile that adds or drops a
step updates its declared order in the same change.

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

### Planner timing and context window

`config/models/planner-timing.json` maps each gateway model alias to its
`timeout`, `final_answer_reserve_seconds` and `context_tokens`. `context_tokens`
is that alias's context window as a positive integer; it is keyed by alias, so
two variants of one provider carry their own value (a per-variant threshold).
Anything the catalog can route may serve a planner or classifier step, so every
alias in `config/gateway/` must appear here (pinned by
`tests/sofa/test_model_timing.py`).
Planning reads it for the route's model and puts it on the strata route
(`route.context_tokens`). A missing alias, or an entry without a positive
integer `context_tokens`, is refused with the model named before the ledger
admits the run: no run row is written and no budget is reserved. The value is
not part of the route identity (`provider/model/version/options`), so the same
model keeps the same identity.

## M1.5 — cold backup, fenced restore and retention

**Run the drill from Windows, not inside Docker:**

```powershell
python -m unittest discover -s tests -p m15_backup_sandbox.py -v
```

It uses the running Chufu devcontainer via `sofa.sandbox.Sandbox`, with private
user, PID, mount and loopback-only network namespaces for each instance. Only
the pinned Beads 1.3.4/Dolt 2.8.0 executables are exposed from the shared home;
the home and developer checkout are then hidden. The drill creates its own Git
history, managed-local Dolt database, SQLite ledger, HOME and bearer token.
No model runs, real charges, retained experiment writes or external services.

### Operator procedure

1. **Quiesce the entire experiment.** Stop Coordinator, workers, callbacks and
   human writers; leave only the private native store available to the backup
   operator. Hold admissions independently if the supervisor might restart.
   A SQLite lock alone cannot freeze Git and Beads. Use a single trusted
   operator, a private staging directory on the instance, and an independently
   provisioned destination outside its failure domain.
2. `sofa.backup.snapshot(instance, new_stage, prefix=...)` expects
   `instance/beads` (private Beads workspace) and `instance/state` (including
   `ledger.db`, experiment repositories/worktrees, evidence and frozen versions
   under `config`). It verifies the local managed database, refuses an existing
   backup route, and uses **`bd backup init/sync/remove`**, not a live copy of
   `.beads` or a JSONL import. `bd export --all` is comparison evidence only.
   SQLite's backup API includes committed WAL frames and extension tables.
   The copied ledger gets its own `restore:<point>` hold **before** packing.
   The source is checked again for drift. Supply only self-contained,
   credential-free experiment payloads, including all configuration versions
   referenced by open work. Unrecognized state roots (including worker homes),
   symlinks, hardlinks, alternate Git object stores and special files are
   refused, not silently dropped. Do not bypass a refusal by omitting required
   session data: establish a supported recovery path first.
3. `publish(ledger, archive, point, transfer)` places a source hold pending the
   receiver's SHA-256 acknowledgment. The verified header is recorded as a
   `backup-receipt` ledger event; live M1.6 admission checks its point timestamp
   against the configured interval. Host `receive_point` needs an **empty
   private directory**, the complete occupied backup byte count and the
   operator's byte cap. It writes exclusively, flushes and rereads the
   archive, checks the point, and writes `receipt.json` last. A partial ZIP is
   **not** a published backup. In this drill the receiver is a Windows ACL-
   restricted `.sofa-runs\m15-backup-<unique-id>` directory, not a container
   mount. Only after this acknowledgment does the source perform later work;
   `later.json` witnesses it separately. Source processes and mounts exit before
   the host reads the media back. Protect the receipt as well as the archive:
   a digest is an integrity check, not authentication against a compromised host.
4. **Recover at the identical absolute logical path on a fresh instance.**
   `restore(archive, receipt_sha256, instance, new_stage, policy, later=...)`
   requires an absent root and private same-filesystem staging. Do not
   relocate or rewrite Git worktree pointers, Beads workspace metadata,
   `deliveries.repo`, recovery/check keys, evidence directories, manifests or
   seals. Reprovision credentials outside the archive. Native `--force` is
   used only after creating the private target, verifying its managed-local
   endpoint and finding zero exported records. Restore detaches the native
   staging route, compares records, file bytes/modes and sealed ledger state,
   and measures against **the operator's** `restore_target`.
5. **Verified is not authorized to resume.** Read the restore hold and host
   proof. Compare the point with independent later observations (`observe`),
   receipts and operator decisions. Reconcile changed request IDs/costs,
   claims, gates, refs and worktree changes before any dispatch. Missing
   later evidence means **unknown**, not “no change.” A missed time target,
   an unaccounted receipt, or an unknowable outcome stays fenced. Only after
   reconciliation and independent verification may a named operator release
   the specific hold with `Ledger.unhold`; never reset a period, reservation,
   correction counter, or another hold to make the restored state runnable.

### Retention and evidence

Run `retain` cold, passing the complete private host backup inventory (sizes
and last acknowledged point time). Schedule it and a new backup at the
configured interval; these functions are not a scheduler. `raw_copy` registers
only **extra copies** in the dedicated log/artifact spools. The sweep deletes
an individual registered file only on age/byte pressure, with matching digest,
a native **closed** work item, terminal run, persisted outcome and no pending
receipt. It counts protected checks, artifacts and logs against their caps;
it never unlinks original evidence, worktrees, directories, receipts or backup
points. Retaining all points preserves the recovery window conservatively.
If protected data exceeds a cap, a point is overdue, or inventory is unsafe,
inspect the durable `retention`/`retention-sweep:<id>` hold and `notify` ledger
event. Provision capacity or reconcile; a later sweep does not silently lift
an earlier pressure hold. Other systems' storage needs independent accounting.

Measured Windows round trip (point `b9487133f0ea4a2280ef41a2ec45259a`):

| Check | Result |
| --- | --- |
| Off-instance media and restore time | 135,705 bytes; 3.38 s native restore and verification; **4.36 s host end-to-end / 90 s target**. A separate 1 s target with injected provisioning delay missed at 4.52 s and remained held. |
| Known point | 83 original Dolt commits, open manual gate and blocking edge, memory, profile hash, staged/unstaged/untracked Git bytes, executable bit, absolute evidence and SQLite seal matched. A newly provisioned token served the restored store. |
| Synthetic spend | 27,000,000 pico-USD settled, 10,000,000,000 pico-USD reservation and one pending request at the point. Later witness: 34,000,000 pico-USD, changed Beads item and task file. No inference, charge replay, reset or resume. |
| Retention | Nominal 4,096 bytes each for logs/artifacts, 32 MiB backup cap, 1 d raw retention, 1 h interval, 2 d window. An age-only sweep dropped a closed copy; 1-byte caps dropped another, retained open/changed/unknown files and the sole backup, and raised an independent hold. Outcomes and costs remained queryable. |

The printed directory contains `point.zip`, `receipt.json`, the separate
witness and `proof.json`. This exercises a **container/instance failure**, not
loss of the Windows disk, site or operator account. It does not validate a
production `s3`/`ssh`/`https` transport, a timer spanning the full recovery
window, full-size Chufu restore performance, or automatic recovery of live
worker sessions. Qualify the actual media, payload, secrets provisioning and
restore time separately before unattended operation.
