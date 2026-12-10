# Appendix B: Chufu experiment runbook

These milestone procedures use isolated experiment stores. They are **not**
prerequisites for `sofa init`, and do not migrate data into a project. For
normal project setup and controller commands, use the [Sofa quickstart](README.md).

## Status

The M1.0 preflight, M1.1 trusted TODO intake, M1.2 metered coordinator,
[M1.3 classification and planning](#running-m13), [M1.4 local delivery](#running-m14)
and [M1.5 recovery drills](#running-m15) are implemented. The [M1.6 experiment
controller and report](#running-m16) have a separate fixture run; the live
Chufu experiment has **not started**.
[Appendix B](Requirements.md#appendix-b-minimum-implementation-to-experiment)
defines two milestones: first classify and work Chufu's trusted TODO backlog with one shared
budget and manual Beads approvals; then add the agent message board and human inbox while
Chufu continues running. A local application build and full unit-suite pass count as a
successful merge in this experiment, not as evidence of sustained quality.

## Running M1.0

From Sofa on the host, use Python 3.10+, the Docker CLI, and the already-running
Chufu devcontainer for the sibling `b-tree` checkout. Install the host dependency
with `python -m pip install -r requirements.txt` if needed. Nothing needs to be
installed in Chufu. The CLI selects the container by workspace label and runs
Linux commands as `vscode` with the mounted devtools.

```powershell
python -m sofa.preflight preview --line 10 --line 32 --line 47
python -m sofa.preflight --operator D:\sofa-settings\chufu.yaml validate
python -m sofa.preflight baseline --output .sofa-runs\baseline-01
python -m unittest discover -s tests -v
```

* **Preview** reads `TODO.md` at the selected commit (`--base HEAD` by default).
  Pass lines inside the desired top-level list entries; the example selects an
  enhancement proposal, a reported defect and a refactor at `c46e692`. A line in
  a nested bullet or continuation selects its containing entry. The output shows
  heading, source span, full text, proposed unclassified record, shared pool and
  possible routes; **it does not classify or import**. Preview and validate have
  no provider, agent, work-store or ledger client. Neither creates a worktree.
* **Validate** checks the profile, bound skills, vocabularies and
  [operator settings](Project%20Configuration/README.md#operator-file-for-the-m10-cli)
  against the container's CPU, available memory and free working disk. Missing
  bindings appear as blockers, not defaults. Exit zero means configuration
  validation passed, not that live dispatch or external services are ready.
* **Baseline** configures with `./c.sh -c -d -s -a`, then runs `./b.sh -a -u`,
  which already builds the unit-test target before running it. It does not
  build the application separately or certify a candidate merge. It fetches the
  selected local commit into a **private** bare repository in the container,
  pins `refs/sofa/experiment`, builds in a detached worktree, and removes the
  worktree on completion. It does not check out, push, or modify Chufu's branch.
  Use a **new** host output directory for each attempt. `manifest.json` is
  updated at check boundaries; it records the base SHA, input/config/skill
  digests, tool versions, configuration blockers and per-command evidence.
  The TODO snapshot, command logs, unit inventory and any sanitizer reports
  stay with the manifest. An incomplete or failed baseline blocks the live
  run; even a green baseline counts as **zero** accepted changes.
* Allow time for a fresh Clang/static-analysis build. For a bounded manual run,
  add e.g. `--timeout 1800` (seconds **per check**); a timeout or missing/partial
  suite is not success. Exit nonzero means a blocker or execution error. An
  interrupted run with a manifest still marked `incomplete` must not be used
  as a passing baseline. The manifest names the private container state; the
  private ref is retained for subsequent experiment work.

## Running M1.1

M1.1 writes **unclassified issues**, not implementation tasks. It requires Beads
1.3.4 with a Dolt SQL server. `bd serve` explicitly rejects the default embedded
backend. The conformance run used `bd init --proxied-server` and Dolt 2.8.0 in
the existing Chufu devcontainer. No SQLite fallback or remote sync was used.
The tools are installed there under
`$HOME/.local/share/sofa/tools/beads-1.3.4-dolt-2.8.0/bin`; they are not part of
the Chufu image or repository.

To stage the current Sofa source from PowerShell without touching Chufu:

```powershell
$id = python -c "from pathlib import Path; from sofa.sandbox import Sandbox; print(Sandbox(Path('..', 'b-tree')).id)"
$src = docker exec --user vscode $id mktemp -d /var/tmp/sofa-src.XXXXXXXX
docker cp .\sofa "${id}:${src}/sofa"
docker cp .\tests "${id}:${src}/tests"
docker exec -it --user vscode --workdir $src $id bash
```

In that shell, the **disposable conformance test** needs no operator settings,
network calls to models, or existing Beads workspace:

```sh
export PATH="$HOME/.local/share/sofa/tools/beads-1.3.4-dolt-2.8.0/bin:$PATH"
python3 -m unittest discover -s tests -p beads_conformance.py -v
```

It reads a frozen Chufu revision, kills an importer after two writes, replays the
excerpt, races two claimants, stops both HTTP and Dolt, and verifies the stored
records after restart. It also exercises whole-snapshot replay. It removes its
own temporary store; it never starts an implementation worker.

For an **operator-owned store**, initialize a fresh private workspace outside the
Chufu checkout. Run these commands inside the container, with `bd` and `dolt` on
PATH as above:

```sh
umask 077
state=$(mktemp -d "$HOME/sofa-m11.XXXXXXXX")
git init -q "$state/work"
(cd "$state/work" && bd --sandbox init --proxied-server --proxied-server-idle-timeout 0 --non-interactive --skip-hooks --skip-agents -p sofa)
bd -C "$state/work" config set types.custom gate
python3 -c 'import secrets; print(secrets.token_hex(32))' > "$state/client-token"
echo "Store and token directory: $state"
(cd -- "$state/work" && exec bd --sandbox serve --addr 127.0.0.1:0 --auth-token-file "$state/client-token")
```

From a second shell in the staged Sofa directory, set `state` to that directory
and `endpoint` to the loopback URL printed by `bd serve`. Pin the input revision;
`--line` selects an entry including its continuations. Replace the four selectors
with `--all` to offer the whole snapshot. No live worker or baseline approval is
implied by importing. Stop the foreground service when finished, then use
`bd -C "$state/work" dolt stop`. Keep the workspace to retain the records.

```sh
python3 -m sofa.intake --workspace "$state/work" --endpoint "$endpoint" \
  --token-file "$state/client-token" --base 757a76f \
  --line 10 --line 32 --line 38 --line 86
```

Each output line identifies a `created` or `reused` bead. A source key includes
the project, file, heading path and original entry title, not its line number or
the snapshot digest. The source revision, original span, heading, section context
and full-text digest are retained; the description holds the full entry. The
native type `chore` is only a storage placeholder: no Sofa work class is assigned.
Repeat imports preserve later labels, ownership and links. Changed supporting
text under the same key or ambiguous identical headings/titles blocks import for
reconciliation; a renamed title or heading is a different source key. Semantic
overlap is not source identity: two independent reports stay separate until
intake explicitly links them.

## Running M1.2

From Sofa on the Windows host, with the existing Chufu container running:

```powershell
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p m12_sandbox.py -v
python -B tests\opencode_conformance.py ..\b-tree
```

The second command stages a validated fixture profile and Python sources in a
temporary directory. It runs **real OpenCode, Git worktrees and Beads/Dolt** in
the container. The provider, LiteLLM spend database and Langfuse ingestion
endpoint are **local fixtures**, not live services. The test runs in a
loopback-only network namespace (`unshare -Urn`). No operator bindings or
API credentials are needed. The fixture prints the run, bead and trace IDs,
actual fixture variant, usage, hand-over and retrospective; it removes its
databases and worktrees on exit. The retained 173-item store is not opened.
The third command separately exercises the real OpenCode transport, including
denied tools, truncated output and timeout handling.

The M1.2 conformance run activates one [coordinator](sofa/runner.py) step, `internal-intake /
separate-defects`. It offers blocker-free work by native priority then age,
reserves before claiming, and runs the pinned category-only skill in a sparse
detached worktree with a private OpenCode session and no tools. It projects
the next cursor (`dedupe` or a pending `human-gate`) into Beads; it does not
execute that cursor, open the M1.3 decision gate or dispatch implementation.
The [gateway bridge](sofa/gateway.py) admits at most one upstream request per
turn. A definitive pre-inference refusal permits an eligible fallback; a
timeout or missing receipt does not. An unexpected actual model or usage is
accounted for but its result cannot advance the step.

The [SQLite ledger](sofa/ledger.py) owns the shared Chufu pool, reservations,
request receipts and completion records. Projection into Langfuse and Beads
can be replayed by run ID without another inference. The sandbox test interrupts
publication both before and after the Beads write; replay leaves one charged
request, one trace and one transition. It also races two offers on the flat-rate
route: one runs and records tokens and an iteration, at zero dollars. To inspect
a **retained** ledger without creating or changing it:

```sh
python3 -m sofa.ledger /path/to/runner/ledger.db
python3 -m sofa.ledger /path/to/runner/ledger.db --run RUN_ID
```

A hard refusal leaves the bead queued and records an alarm. There is no
calendar reset. Only a reported shared-key budget reset that has elapsed, or
an authorized operator action, permits resume. Ordinary manual resume preserves
spend. If an attempt may have reached a provider, reconcile its receipt first;
do not release the reservation, erase the ledger or retry inference to recover.

**Live acceptance is still gated.** The conformance command has no live mode.
Before enabling dispatch, require a passing baseline, operator-approved limits
and six priced variants, a verified mapping of actual deployment IDs to model
versions/options, and a DB-backed LiteLLM key bound to that same spend DB.
The one-turn aliases must have gateway retries, caching and transparent
fallback disabled. Smoke-test the Copilot and local Strata routes and the
self-hosted Langfuse acknowledgement with those operator-owned services first.
The local run does not certify those services or change the baseline skip policy.

### Local Strata gateway

The [LiteLLM deployment](gateway/strata.yaml) exposes the alias `strata`.
It targets `http://localhost:8080/v1` from the **gateway process**. Set the
operator binding `strata_model: qwen3.8-flash-next-coder-iq1_m`; the LiteLLM
deployment ID is `strata-qwen3.8-flash-next-coder-iq1_m`. To try the standalone
route on the Windows host, set a private `LITELLM_MASTER_KEY` for the proxy,
then run:

```powershell
litellm --config .\gateway\strata.yaml --host 127.0.0.1 --port 4000
```

The proxy key authenticates callers to **LiteLLM**, not to **Strata**. Both
model discovery and a synthetic chat completion on Strata succeeded without
an Authorization header. The OpenAI-compatible SDK in LiteLLM uses a literal
placeholder so it never picks up a real OpenAI key for this route. The
host-side proxy smoke test returned the expected deployment and token usage.
This is not authorization to run the Chufu backlog.

Inside the Chufu devcontainer, `localhost` means the container. Its existing
`host.docker.internal` mapping reaches Strata on port 8080. For LiteLLM
**inside Chufu**, use `http://host.docker.internal:8080/v1` as the Strata
deployment's `api_base` in the gateway's config. Credential-free `/v1/models`
discovery from Chufu succeeded after allowing `host.docker.internal` in
Strata's `allowed_hosts`. No inbound container port is needed.

The [OpenCode configuration](sofa/opencode.py) is injected per turn, not
installed globally. OpenCode sees only the `sofa` provider and a pinned
`sofa/route-<hash>` model; its `baseURL` is the runner's one-turn loopback
bridge, **not** port 8080. The bridge selects the LiteLLM deployment and
accounts for the request.

### OpenRouter through LiteLLM

The same [gateway config](gateway/strata.yaml) defines `gemma-4-31b-free`,
pinned to `openrouter/google/gemma-4-31b-it:free` with no paid fallback.
It also exposes DeepSeek V4.1 Flash 1017, Nemotron 3 Ultra (free), and ERNIE
5.5 Flash Preview (free) under their exact OpenRouter model IDs. The latter
two pin zero input/output price; DeepSeek's configured maxima are $0.02 input
and $0.20 output per million tokens. None are automatic planner fallbacks.
Set `OPENROUTER_API_KEY` for the **process that starts LiteLLM**, not for the
OpenCode client. If you launch LiteLLM manually in a container, run this in
the container's Bash terminal, then launch the proxy from that same terminal:

```bash
read -rs -p 'OpenRouter key: ' OPENROUTER_API_KEY && export OPENROUTER_API_KEY
printf '\n'
```

If Docker starts the gateway for you, you don't need to export anything in an
interactive shell. For Chufu, keep a private file at
`%USERPROFILE%\.sofa-openrouter.env` on Windows, with one line:

```dotenv
OPENROUTER_API_KEY=<replacement key>
```

The launcher passes `--env-file "$HOME\.sofa-openrouter.env"` to `docker exec`
**when starting the gateway process**. This explicitly injects the variable
into that process; it does not mount the file inside Chufu or set the variable
for unrelated processes. Treat the file as a secret and keep it out of Git.

If Docker Compose starts the proxy, inject the key into **the LiteLLM service**
using its private `env_file` outside the repo, then recreate just that service.
Setting a variable in a new Windows terminal or `docker exec` shell cannot
change the environment of an already-running proxy. Clients still authenticate
to LiteLLM with their gateway key, **not** the OpenRouter key.

### Start/health checklist

Run these steps in order; each green result is a precondition for the next.

1. In the environment of the process that starts LiteLLM, export
   `OPENROUTER_API_KEY` (the same key-injection rule above: the variable must
   belong to that process, not to the OpenCode client or an unrelated shell).
2. Start LiteLLM at `127.0.0.1:4000` with the gateway config.
3. Check the proxy readiness endpoint:
   `curl -fsS http://127.0.0.1:4000/health/readiness`.
4. Start Strata so it serves `host.docker.internal:8080`.
5. Check model discovery:
   `curl -fsS http://host.docker.internal:8080/v1/models`.
6. Run `sofa status` and expect the `strata` and `litellm` entries to be ok.
7. Map each red entry in `sofa status` back to the step that produced it and
   redo that step before continuing. The steps after it must be re-run too: an
   already-running proxy keeps its old environment, so after re-exporting
   `OPENROUTER_API_KEY` restart LiteLLM and then repeat every later step in
   order.

## Running M1.3

On the host, with Chufu running, run the deterministic planning acceptance:

```powershell
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p m13_sandbox.py -v
```

The second command uses real Beads/Dolt, detached worktrees, the shared Sofa
ledger and budget bridge, with deterministic model responses and a fixture trace
sink in a private loopback network. It imports a mixed excerpt at `757a76f`
into a **temporary store**, checks a representative benchmark request against
the generator at that revision, and restarts Beads/Dolt with a decision pending.
It does not run an implementation worker or modify the retained backlog.

The [planner](sofa/planning.py) consumes the M1.2 category cursor. Dedupe
compares open and recently closed source issues before routing. For a defect,
the runner requires a revision-bound observation from a trusted check
(`scenario`, `environment`, `expected`, `observed`, `source`, `status`,
`diagnostic_gaps`, and either a regression `test_ref` or a non-reproduction
`reason`). A model statement alone is not a reproduction. No commands from a
work item or model response are executed. Diagnostics enter `operations` with
executable criteria and a `discovered-from` link; they share the Chufu pool.

For a performance-only proposal, a supporting observation needs a `measurement`
with `workload`, `metric`, `result` and `reference`; a model's unsupported
measurement claim does not lift backlog priority. A measurement **tool** can
deliver independent value even if the workload never gets faster.

On the operator side, `freeze_planner(settings, capacity, owner=...)` pins
the configured skills, routing, vocabulary, limits and human decision owner.
In Chufu, call `refill(ledger, store, traces, gateway, bundles,
select_routes=..., output_cap=..., checkout=..., state=..., transport=...,
observations=...)` once per coordinator turn. The selector returns eligible
routes from that step's bundle; observations are keyed by source bead ID.
It replays unfinished projections, parks definitively failed runs whose Beads
update was interrupted, services deadlines and runs **at most one** metered upstream step when
there is no eligible implementation task. It returns offers or blockers,
not an implementation dispatch. The M1.2 live activation gates still apply.

With the code staged in Chufu and an explicitly selected Beads workspace:

```sh
control() { python3 -m sofa.decisions --workspace "$state/work" --endpoint "$endpoint" \
  --token-file "$state/client-token" "$@"; }
control status
control report --sort change_risk
control tick
control decide approved --item "$waiter" --gate "$gate" --actor "$owner" --answer "Reviewed the rollback evidence"
```

`status` is read-only. `claim --actor NAME` takes only a validated, native-ready
task. Decisions are operator operations: keep the Beads workspace and token
away from agents. Use `decide`, not a raw `bd gate resolve`: closing a native
gate alone is not an approval. Run `tick` at startup and periodically while
idle (also called by `refill`); expiry records a durable `sofa:notify` item
for the owner, not an email. Denial and expiry park the waiter. Approval
resumes it once, without claiming a worker while the decision is open.

## Running M1.4

From Sofa on the host, with the Chufu devcontainer running:

```powershell
python -m unittest discover -s tests -p m14_sandbox.py -v
```

This is a compiled fixture, not a Chufu backlog merge. It uses an isolated Beads/Dolt
store, two deterministic model identities behind the budget bridge, a real compiler
and a private Git target. It exercises a red pre-review check, a review rejection,
a test-only correction, a red merge check, a weakened sensor, correction exhaustion,
SHA-bound manual approval and completion replay. A successful run prints the path
to its retained JSON report under `.sofa-runs`. That report includes the accepted
base/head, step runs, checks, verdicts, findings, corrections and decisions.

**Real Chufu build probe.** For a bounded, offline attempt using the pinned TODO's
ObjectManager header typo, run the following from Sofa. This needs the retained
baseline evidence and the existing public Catch2 v3.16.0 Git object in the devcontainer.
It does not modify or reclassify the original baseline.

```powershell
$env:PYTHONPATH = (Get-Location).Path
python .\tests\m14_real_probe.py --baseline .sofa-runs\m10-757a76f-suite --output .sofa-runs\m14-probe-new --timeout 900
```

The probe creates a full detached worktree and runs the profile checks against its
real candidate SHA. It never advances the ref, invokes a model, or claims a retained
task. The host output records the private evidence directory and the unchanged ref;
nonzero exit means the checks did not pass. At `757a76f`, the header-comment candidate
configured, but the application failed to compile in `table_window.cpp`. The old unit
baseline therefore cannot be used as a substitute for application-link evidence.

**Intentional skip.** Baseline and delivery remain strict by default. For a new
baseline, `python -m sofa.preflight baseline --allow-crc-skip --output <new-directory>`
opts into exactly one named exception: `WAL record roundtrip + CRC validation`.
The runner checks its registered name, unchanged test source blob and declaration
line, skip site, reason (`CRC disabled for performance`), observed case and complete
inventory/totals. Any other skip or diagnostic still blocks; the skipped case is
reported, not relabelled as passed. Delivery pins this decision for the task.

**Coordinator integration.** On the host, `freeze_delivery(settings, capacity,
owner=..., local_models=[...])` pins the skills, review policy and budgets. In Chufu,
`initialize(state, checkout, full_base_sha)` creates a **new** experiment; for the
pinned Chufu build call `offline_catch(state, checkout / "build/_deps/catch2-src")`
once to import the trusted dependency into its private bare mirror. Construct
[`Delivery`](sofa/delivery.py) with this state, the shared ledger, the M1.3 Beads
store, frozen bundles, metered gateway, trace sink, OpenCode `run_turn`, and a
`select_route(step, reviewer_index)` selector. Source-bearing turns accept only
operator-bound local deployments. One local model under two names is not a second
model; the two free hosted routes are not authorized for this path.

`claim()` selects a native-ready task (including urgent rework). Call
`advance(item)` for **one** transition. At `review-prepare`, the coordinator supplies
`open_review=True` or `False` after reading the prediction; there is no automatic
probability threshold. At `human-gate`, use the M1.3 `decide`/`tick` protocol and
resume only on approval. Optional `approval_paths` globs, `approval_lines` (added
plus deleted lines, inclusive), and risk/severity rules gate the **reviewed SHA**.
Failed checks retain evidence and reuse the workspace; a check timeout is an
incomplete infrastructure attempt, not a new corrective round.

The implementer submits bounded text edits, not shell commands. A protected case
must fail against a named wrong change in a disposable worktree. Candidate checks
use fresh build outputs for each phase, offline Linux namespaces and Landlock; the
runner checks application linking, full-suite inventory and diagnostics on the same
SHA. Accepted deliveries compare-and-swap only `refs/sofa/experiment` in the private
bare repository. `python -m sofa.ledger <ledger-path>` reports distinct accepted
tasks/candidates separately from model runs. No forge push, developer checkout,
production activation or external trace acknowledgement is implied.

## Running M1.5

From Sofa on the host, with the Chufu devcontainer running:

```powershell
python -m unittest discover -s tests -p m15_sandbox.py -v
python -m unittest discover -s tests -p m15_backup_sandbox.py -v
```

These are **fault-injection drills**, not permission to start the week-long run. The
first uses a compiled fixture, private Beads/Dolt, real processes, and deterministic
model responses. It kills only its own processes and changes only experiment caps;
it neither stops the devcontainer nor fills its disk. The second exercises the
off-instance backup and restore boundary. Keep the evidence reports separate from
production outcomes.

For new experiments use the [recovery controller](sofa/recovery.py) around the M1.4
delivery worker. `Recovery.from_profile(worker)` uses the pinned step retry delays
and operator stall deadline. `claim()` reconciles native claims, dependencies,
gates, worktrees, evidence, accepted refs and outstanding receipts before selecting
a task. The coordinator calls `submit(item, event_id, open_review=...)`; use a
stable ID for the **intended transition** and persist it on the caller side. A
separate runner calls `execute(event_id)`. A restarted coordinator resubmits that
same ID, not a new turn. A live runner retains its lock; a restarted runner resumes
the recorded cursor. A delivered event returns its recorded result on replay.
Do not mix this control loop with a second raw delivery or planning dispatcher.
The starting ref and frozen configuration must be known; do not infer them from a
dirty checkout when adopting older state.

The runner records check attempts outside the candidate worktree. Reuse requires
matching task/event, revision, phase, options and intact logs/inventory. A
partial check that has to run again appears in `repeated_checks`; consuming a
completed check or a settled, published model response is not waste. The owner
may inspect a hold without clearing it:

```sh
# In a separate process in the runner's Linux PID namespace
python3 -m sofa.recovery "$state/ledger.db"
python3 -m sofa.ledger "$state/ledger.db"
```

The probe reports IDs, last progress, backoff deadlines, limiting resources and
park reasons. Nonzero status signals a hold, lost runner, or stalled step. A
stalled process is **not** permission to start a second worker. Diagnose it and
stop only the identified experiment-owned process if necessary. For capacity,
the probe checks free CPU, memory and disk against the configured reserves, and
measures the experiment's workspace against its byte cap before admission. Repair
the shortage and call `resume_capacity(owner)`; if re-probing fails the hold
remains. A definitive provider refusal uses the pinned, finite retry sequence;
credentials go directly to a named-owner notification. Once repaired, call
`repair(parked_event, owner)` and submit a **new** event for that same task/round.
Repair does not create a new budget period or erase usage or corrections.

For an unknown provider outcome, inspect the run and request IDs, reconcile
against the authoritative provider receipt, and keep the reservation and task
parked until that is possible. Do not use `not_sent` on a timeout, issue another
inference, or reset the pool to make a blocked run green. Recovering an
outstanding upstream planning projection remains the M1.3 `recover_projections`
operation; the delivery controller refuses competing admission rather than
claiming that planner work. See the [backup and retention configuration](Project%20Configuration/README.md)
before attempting a restore.

## Running M1.6

### Bash: start from inside the Chufu devcontainer

Use a terminal as `vscode` in the **staged Sofa source** (including its skill
directories and project configuration). Chufu itself is `/workspaces/b-tree`;
do not use the project's Beads store for this isolated experiment. No host Docker socket or Windows environment
variables are needed. The following commands use the existing Chufu tools:

```bash
umask 077
export PYTHONPATH="$PWD"
export PATH="$HOME/.local/share/sofa/tools/beads-1.3.4-dolt-2.8.0/bin:$HOME/.opencode/bin:$HOME/devtools/bin:$PATH"
: "${EXPERIMENT_VENV:?Set EXPERIMENT_VENV to a separate Python environment with the experiment dependencies}"
PY="$EXPERIMENT_VENV/bin/python"
I="$HOME/.local/state/sofa/experiments/chufu-m16"
mkdir -p -- "$(dirname "$I")"
experiment() { "$PY" -m sofa.chufu --instance "$I" "$@"; }
read -rp 'Approved soft budget (USD): ' SOFT
read -rp 'Approved hard budget (USD): ' HARD
experiment init --soft "$SOFT" --hard "$HARD"
```

`init` creates a private Git ref, pinned Catch2 mirror, Beads/Dolt workspace,
tokens and one new ledger. It refuses to overwrite an instance. Use the same
shell for the next blocks (on resume, restore only `PYTHONPATH`, `PATH`, `PY`,
`I` and the `experiment` shell function). Start just the private Beads HTTP server.
Beads 1.3.4 `serve` resolves the Git root from its process working directory;
use a subshell to enter the Beads repository without leaving the Sofa shell:

```bash
(
  cd -- "$I/beads" && exec bd --sandbox serve --addr 127.0.0.1:0 \
    --auth-token-file "$I/client-token"
) >"$I/beads-serve.log" 2>&1 &
BD_PID=$!
tail -n +1 -f "$I/beads-serve.log"          # copy its http://127.0.0.1:PORT; Ctrl-C exits tail
read -rp 'Printed Beads origin: ' BEADS
experiment import-todo --beads "$BEADS"
"$PY" -m sofa.ledger "$I/state/ledger.db"
curl --noproxy '*' -fsS http://host.docker.internal:8080/v1/models | "$PY" -m json.tool
```

Import pins the **working** `TODO.md` bytes at the private base, writes
unclassified items and reports `entries`, `created`/`reused` counts and SHA-256.
It does not spend or start the clock. To stop here, `kill "$BD_PID"; wait "$BD_PID"`
and `bd -C "$I/beads" --sandbox dolt stop`. Restart `serve` using the same
instance and note its new port; do not repeat `init`.

**Model and activation inputs.** Set the operator path with a Bash assignment, not
a `read` prompt (which preserves typed quotes and `~` literally). From the staged
Sofa directory, start with the [operator template](operator.example.yaml) unless
you already have populated settings:

```bash
OPERATOR="$I/operator.yaml"
cp -n -- operator.example.yaml "$OPERATOR"  # never overwrite existing settings
nano "$OPERATOR"                           # or use your preferred editor
"$PY" -m sofa.preflight --inside-container --operator "$OPERATOR" validate
```

Fill in every `null` with [approved values](Project%20Configuration/README.md#required-operator-settings);
the budget limits must match this ledger. `validate` never starts models.
If your file lives elsewhere, assign its actual path, e.g.
`OPERATOR="$PWD/Project Configuration/operator.yaml"`. Its `strata_model` identifies the
planner/verifier. A *different actual local model*, not an alias, must serve
implementation. The two servers may use different ports. Neither the OpenRouter
pilot routes nor hosted Copilot models are authorized to receive Chufu source.
Do not proceed with only one local model. The following values are operator
inputs, not defaults to infer from fixture tests:

```bash
read -rp 'Decision owner (human Beads actor, not a model or YAML key): ' OWNER
read -rp 'Second local model ID: ' IMPLEMENTER
read -rp 'Its local API base, ending in /v1: ' IMPLEMENTER_BASE
experiment models --operator "$OPERATOR" --owner "$OWNER" --implementer "$IMPLEMENTER" \
  --implementer-base "$IMPLEMENTER_BASE" --allow-crc-skip
```

`models` verifies both upstream inventories, freezes the bundles and writes
`state/config/litellm.yaml`. It does not start a proxy or infer. This recipe
uses only the specifically approved, blob-pinned WAL CRC exception; omit
`--allow-crc-skip` **everywhere** for strict qualification. Run the two
unchanged-base checks (these can take significant time and disk):

```bash
read -rp 'Approved per-check timeout in seconds: ' SECONDS_LIMIT
"$PY" -m sofa.preflight --inside-container --operator "$OPERATOR" baseline \
  --output "$I/baseline" --timeout "$SECONDS_LIMIT" --allow-crc-skip
BASE_CHECK=$(experiment check-base --timeout "$SECONDS_LIMIT" --allow-crc-skip)
"$PY" -m sofa.experiment prepare --inside-container --checkout /workspaces/b-tree \
  --operator "$OPERATOR" --baseline "$I/baseline/manifest.json" --base-check "$BASE_CHECK" \
  --output "$I/state/config/prepared"
```

Stop on any error; evidence directories are create-once. When repeating
qualification use new output paths. A blocked manifest is **not** a run.
Before starting, quiesce all writers and publish a [cold, acknowledged
off-instance backup](Project%20Configuration/README.md#operator-procedure)
of this instance; arrange recurring backups and retention. A ZIP in the
container, a fake receipt, or a backup of a different ledger is not sufficient.

Start a **private loopback** LiteLLM, not the hosted pilot proxy. Pick an unused
port; continue only after it is ready. The proxy key comes from the instance
file and is present only in the proxy process environment:

```bash
PORT=14732
PROXY="http://127.0.0.1:$PORT"
(cd "$I" && export SOFA_PROXY_KEY="$(cat proxy-key)" NO_PROXY='host.docker.internal,127.0.0.1,localhost' \
  no_proxy='host.docker.internal,127.0.0.1,localhost' && \
  exec "$EXPERIMENT_VENV/bin/litellm" --config state/config/litellm.yaml \
    --host 127.0.0.1 --port "$PORT") >"$I/proxy.log" 2>&1 &
PROXY_PID=$!
```

Provide a **local, authorized Langfuse project** and its keys in the supervisor
shell. Human decisions remain explicit; this launcher additionally requires
human approval for all merges. `run` is a foreground interactive supervisor,
not a daemon. It prompts at coordinator review decisions. Defects lacking
trusted reproduction evidence wait; pass `--observations path.json` to `run`
when such evidence exists.

```bash
read -rp 'Local Langfuse origin (http://127.0.0.1:PORT): ' TRACE
read -rsp 'Langfuse public key: ' LANGFUSE_PUBLIC_KEY; echo
read -rsp 'Langfuse secret key: ' LANGFUSE_SECRET_KEY; echo
export LANGFUSE_PUBLIC_KEY LANGFUSE_SECRET_KEY
experiment start --prepared "$I/state/config/prepared" --beads "$BEADS" --proxy "$PROXY" --langfuse "$TRACE" &&
  experiment run --beads "$BEADS" --proxy "$PROXY" --langfuse "$TRACE"
```

`start` activates once; `run` dispatches. After an interruption use only `run`
with the same instance, bindings and restored services. Inspect the recorded
experiment with `"$PY" -m sofa.experiment report "$I/state/ledger.db"`.

### Host preparation and supervisor API

**Prepare is not start.** From Sofa on the host, capture the *working-file bytes*
of Chufu's `TODO.md`, the actual `HEAD`, all offered source IDs, current host
capacity, effective profile digest and limits. The output must be a new
directory outside Chufu. Preparation never claims work, runs a model, or
starts the clock. It writes the manifest even when validation returns nonzero.

```powershell
python -m sofa.experiment prepare --checkout ..\b-tree --baseline .sofa-runs\m10-757a76f-suite\manifest.json --output .sofa-runs\m16-readiness-new
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p m16_sandbox.py -v
```

For live preparation add `--operator <approved YAML>` and `--base-check
<manifest.json>` from an M1.4 `run_checks(worktree, base, "check-build", ...)`
on the **unchanged base**, alongside a passing M1.0 `--baseline`. A green
fixture, the old strict unit run, or a check on a different candidate SHA cannot
substitute for either. The no-spend preparation at `757a76f` found 173 offered
source entries, no operator bindings supplied, and no qualifying green base
evidence. A refused start is **not** a zero-throughput run or backlog completion.

**Activate only after the live prerequisites are qualified.** Keep the prepared
manifest and snapshot together in operator-owned storage. Stage those files in
the devcontainer. Use a **dedicated new experiment** at that base, private Beads
workspace and fresh shared ledger under `state/ledger.db`, not a pilot ledger
or the developer checkout. Do not run other dispatchers against it. Provision the
real metered gateway, verified local model identities, trace policy and M1.5
off-instance backup/retention schedule first. A current acknowledged point from
`backup.publish` is required for live start and subsequent dispatch; an overdue
point blocks work. A fixture restore is not qualification of the live payload.

Use the operator's M1.3 frozen `planner` bundles and M1.5 `control` instance
(the latter wraps the configured `Delivery` worker). The local `strata_model` in
the planner must differ from the implementer; verification and review also use
independent pinned local deployments. Hosted free routes are not substitutes.
In the trusted Linux supervisor:

```python
from pathlib import Path
from sofa.experiment import Experiment

exp = Experiment(control, planner, Path("/workspaces/b-tree"))
exp.start(Path(prepared_directory), owner=decision_owner)  # once; imports the frozen offer
result = exp.run(poll_seconds=30, review=review_judgement, observations=reproduction_evidence)
```

`review_judgement(task)` returns a coordinator decision, **not** a human
approval or an inferred threshold. Without it the coordinator waits at that
step. Reproduction observations are keyed by source ID. Human decisions still
use `sofa.decisions`. `turn()` drives at most one planner step, claim or delivery
transition. After restart reconstruct `Experiment` on the same instance and
call `run`/`turn`, **not** `start`. `observe()` checkpoints without dispatch.
To stop early, quiesce the supervisor and call `observe(stop="operator reason")`;
this records an operator stop, not milestone acceptance. A terminal checkpoint
fences further admissions. A repair hold is independent of a stop: inspect and
repair its cause before releasing it. Do not clear it by resetting spending.

**Reproduce the report.** Inside Linux, export the recorded point before
discarding detailed evidence. Replaying it needs neither Beads nor a model:

```sh
python3 -m sofa.experiment report "$state/ledger.db"
python3 -m sofa.experiment export "$state/ledger.db" > checkpoint.json
python3 -m sofa.experiment replay checkpoint.json
```

* The stop conditions are **all offered roots and their linked work terminal**
  (a planned parent may remain open once its children finish), or **seven
  supervised days**. Parked items, pending receipts, approvals, unavailable
  resources and budget pauses are not exhaustion. Wall time and supervised
  time are separate; a restart does not credit downtime. Throughput is unique
  accepted merges per elapsed 24 hours, not per busy day.
* An acceptance must join the Beads task and its revision-bound check/build and
  merge manifests to the ledger's accepted base/head/evidence chain and the
  private Git ref. Peak WIP counts simultaneous native claims (including the
  single-slot upstream turns); peak open deliveries also includes gated and
  rework tasks. Each request attempt consumes an iteration; only settled
  receipts contribute tokens and spend, in integer pico-USD. Pending and
  definitively unsent attempts stay visible. Per-run and per-period limits,
  repeat-only waste, and costs of unsuccessful work are included.
* Review failures count **task/head/round**, not reviewer perspectives.
  Corrected and uncorrected cohorts show costs and throughput over the same
  window. To attribute a verified later observation, use `followup LEDGER
  --item ID --head SHA --kind defect|revert|checked --reference EVIDENCE
  --actor NAME`. Replaying that reference does not double count it. Follow-up
  extends quality observation, not the original throughput/spend window.
  No linked observation means *unknown*, not “defect-free.” Green local
  checks alone do not establish sustained quality.

The sandbox command above goes all the way from a dirty **synthetic** TODO
snapshot through metered planning, compiled checks, approval, acceptance and
report replay. Its dated checkpoint is labelled `fixture`; it cannot be
combined with a live outcome. No seven-day result is simulated by that drill.
