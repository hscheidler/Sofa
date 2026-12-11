# Sofa

Sofa runs a project's workflow on eligible Beads issues. Each Git project owns
its configuration and its issue database; one controller runs per project.

## Use it in Chufu

In Bash inside the Linux devcontainer:

```bash
unset -f sofa 2>/dev/null       # only if an older experiment defined a shell function
cd /workspaces/b-tree
sofa init .
sofa import-chufu-todo .        # optional; unchanged entries are reused
sofa status .
sofa launch .
```

`init` proposes the **Chufu intake and planning** workflow in this checkout.
Confirm the local OpenAI-compatible API base (default
`http://host.docker.internal:8080/v1`), pick a model from its `/models`
inventory, and confirm the decision owner and step timeout. Discovery sends neither an API key
nor issue text. `launch`, not `init`, authorizes processing with the saved
binding. No separate `bd serve`, gateway virtualenv or manual ledger setup is
needed. To select this workflow in another project or change a model, use
`sofa init . --workflow chufu`. For a database without model work, use
`sofa init . --workflow none`.

The planner takes imported `sofa:q-internal-issues` directly through the
[Chufu planning graphs](Project%20Configuration/process.mvp.yaml); no relabelling
is necessary. Steps request concise answers; OpenCode and the local model
handle response length. Sofa records actual usage and local traces. To replace
a token cap saved by an older wizard, rerun `sofa init . --workflow chufu`. Defects needing
reproduction evidence wait. Planning can produce implementation tasks; it does
**not** enable code delivery, an unapproved hosted model or the separate
[Appendix B experiment](appendix-b-runbook.md).

### From issue to "ready for implementation"

Every issue passes through these steps. Each writes its result to the bead and
moves it on by label (`sofa:next-<step>`):

| Step | Result on the bead |
| --- | --- |
| `separate-defects` | `work_class` and `disposition`; a needed clarification opens a decision gate |
| `dedupe` | `unique` continues; a duplicate is closed with a `duplicates` link and the original's ID (`bd reopen` undoes it); `unresolved` opens a gate |
| `classify` / `classify-indirect` | severity, risk, cost band and priority; `other` items close with their reason |
| `define-done` | `design` and `done_criteria` (executable checks preferred) |
| `plan-tasks` | child task beads with criteria, touchpoints and blocking links; ready tasks get `sofa:q-ready-for-implementation`, tasks needing approval get a gate |

Find the output with `bd list --label sofa:q-ready-for-implementation`. Defects stop at
`reproduce`, which needs operator-supplied reproduction evidence and is not scheduled yet.

The controller serves the step nearest to "ready for implementation" first, so
one issue is carried all the way through before the next enters intake. Intake
(and its extra classifier slots) therefore runs when nothing downstream is
waiting. `dedupe`, the classifiers, `define-done` and `plan-tasks` read the source, so a
duplicate is confirmed against the code, a plan names real files and a criterion names a real check.

`sofa status .` shows the resolved workflow, eligible count, active issues/steps,
log path and health. `sofa shutdown .` stops taking new work, names the active
steps and waits for them. Press **Ctrl-C** while waiting (or use `--force`) to
cancel the remaining worker trees and hold interrupted issues for inspection. Closing the client
does not cancel the drain. Once a shutdown has begun, every other call — `shutdown`,
`launch` or `status` — reports `shutdown in progress` instead of re-driving the
drain or describing a half-shut-down system; a `status` while a launch is starting
reports `launch in progress`. The controller answers `status` from a separate
thread, so a step busy in a `bd` call or an inventory probe no longer looks
unresponsive. `launch` reuses a matching running controller; an unhealthy
controller or one using a different workflow is drained and replaced before a
replacement starts.

A failed step is requeued twice; a third failure holds that issue for
inspection without stopping unrelated work. The local planner records an
interrupted request without a receipt as **usage unknown** and releases its
slot. It never invents token counts or retries already-published work. This
also recovers the old `unreconciled provider request` timeout on the next
launch for a controller-owned, zero-cost local attempt; paid requests and
unrelated ledger holds are not cleared.

If Beads reports `503 db_unavailable` when publishing a saved result, the
worker opens a fresh Beads service and retries publication once. A long model
turn can outlive the managed Dolt proxy; retrying the old connection would
keep targeting its retired port. The step transcript records
`beads.publication_retry`. Neither this retry nor controller recovery calls
the model again. A successful replay is reported as `step.completed`.

An unavailable model is a **controller** problem, not an issue failure. Sofa
checks the configured model before claiming planner work. If it disappears
between the claim and the worker's preflight, Sofa returns the issue without
using a retry and pauses dispatch. Restore the configured model on its server
(or explicitly select another served model), then run `sofa launch .`.

Initial classification **routes** the issue; severity, risk, cost and priority
belong to assessment after deduplication. Classification can inspect the
committed source, tests and Git history at the issue's revision using an offline shell
(`find`, `grep`, `sed`, `awk`, `head`, `tail`, `wc`, `cat`, pipelines, etc.). The source snapshot is mounted
read-only. Redirection to `/dev/null` works without exposing other devices.
Read-only `git log`, `blame`, `show`, `diff`, `grep`, `rev-parse` and `ls-tree` work
against a private copy of only the commits reachable from that revision, mounted read-only
outside `/source`. Other branches, stashes, unreachable objects, remotes, hooks and
the operator's Git config are not in it, and mutating Git commands fail.
The shell has no operator home, live Git database, live working files or
external network. This does not enable implementation or change its write scope.
Command output is capped at 16 KiB and cut at a line boundary. The tool result then
reports `truncated`, the number of `lines` returned and where to resume; the model pages
with `sed -n 'START,ENDp' FILE` and sizes a file or result first with `wc -l` or `grep -c`.
On an existing installation, run `sofa init . --workflow chufu` once to approve
sending source evidence and commit history (messages, author names and emails) to the selected model.

The local server must support OpenAI-style function calls. Sofa executes only
structured `inspect_source` calls, never commands embedded in assistant text.
The last iteration is reserved for the final answer. For
`qwen3.8-flash-next-coder-iq1_m`, `sofa init` proposes **600 seconds per step,
including 240 seconds for the final answer**. Both values are configurable for
the selected model. Each classification request tells the model how much time
is left. Sofa stops offering tools at the reserve, or earlier if another round
as long as the slowest one so far would use it. The final answer can use *all*
remaining time, not just 240 seconds. Research requests and shell commands get
only the remaining research budget. If a provider request times out without a
receipt, Sofa records unknown usage rather than sending another request.

For `internal-intake.separate-defects`, Sofa requests a JSON schema when the
local model inventory identifies Strata as the provider. Other servers keep
the text request. In both cases Sofa validates the final assistant reply, not
its reasoning. A successful HTTP response containing prose instead of the
classification is a metered, failed attempt; see `provider.response` in the
step transcript. Sofa does not guess a category from prose. In the handover
and retrospective, required keys must still be present. Sofa ignores extra keys
and stores blank free-text fields as `none`; the transcript keeps the original
reply. Evidence, a deciding question for clarification, and enumerated values
such as `retrospective.cheaper` cannot be blank.

## Watch the controller and model conversations

To choose log destinations or see each startup check:

```bash
sofa launch . -v --step-logs "$HOME/sofa-logs/steps" \
                 --controller-log "$HOME/sofa-logs/controller.log"
```

Both paths are optional and relative paths use the caller's current directory.
Missing directories are created. Choose a step directory other users cannot
write to and a private, regular controller log (new files use mode `600`).
On a fresh launch, Sofa renames the previous controller log to
`<logfilename>.YYYY-MM-DD` (UTC), adding `.1`, `.2`, etc. if needed. The new
log starts with a `controller.startup` banner: the installed Sofa code's SHA-256
build ID, Linux kernel/distribution and architecture, Python, SQLite, PyYAML,
Git, Beads, Dolt, OpenCode, and `unshare` versions. Unavailable diagnostic
versions are reported as such. Symlinked paths and managed data locations are
refused. A plain launch reuses a matching running controller without rotating its log;
shut it down first to redirect them. A new launch without overrides uses the
defaults. Status remembers the most recent log destinations after shutdown.

`-v`/`--verbose` sends startup progress to stderr; successful launch JSON
stays on stdout. Failed startup reports the blocking check on stderr and
cleans up its own controller and any project Dolt service it woke, not a
pre-existing service or the external model server.

`sofa status .` reports `log` (controller activity), `step_logs` (attempt files),
and `active_steps[].step_log` (the file to follow now). In the devcontainer:

```bash
status=$(sofa status .)    # still prints JSON when a health check fails
tail -F "$(jq -r .log <<<"$status")"
# In a second terminal, while a step is active:
step=$(sofa status . | jq -r '.active_steps[0].step_log // empty')
if [[ -n $step ]]; then tail -F "$step"; fi
```

The controller logs claims, starts, completions, retries, holds, idle periods,
shutdowns, failures and the returned retrospective. Each new model attempt
has a separate timestamped JSONL transcript. Its first record names the model,
skill, resolved skill file, skill content hash and effective workflow version.
Read `provider.request` for the prompt including harness instructions, and
`provider.response` for the answer, reasoning (if returned), and tool calls.
`tool.result` contains each command's exit status and bounded output. A follow-up
request references the preceding request's unchanged message prefix via
`history_from` and `prefix_messages` (and unchanged tool definitions via
`tools_from`); new messages can reference an assistant
response or tool result by ID. The bridge sends streaming HTTP headers before inference so
OpenCode can wait for a long research turn. `bridge.response` means the bridge wrote the
reply to its local socket, not that OpenCode accepted the result. `bridge.disconnected`
means the client closed the connection during a write; settled provider usage is retained.
Requests are written before inference; a timeout or forced stop can
leave a request without a response. When a planner result is published, its
retrospective is written as one JSON object on a single line beside that exact
transcript: `step-abc.jsonl` gets `step-abc.retro.jsonl`. Retries have their own
transcripts; attempts without a result do not get a retrospective. Restart recovery uses the
original location even if the next launch chooses another directory. Existing
traces are not moved. Non-model command steps log workflow metadata and
stdout/stderr, with no model, skill or retrospective.

By default logs stay in private operator state, not Git. They include full issue text and
model output; treat them as sensitive. Transport headers and the bridge access
URL are not recorded in clear. Sofa does not upload logs or prune old
controller archives, transcripts or retrospectives.

## Where files live

| Location | Contents |
| --- | --- |
| `~/devtools/bin/sofa` | Installed executable; no staging-directory symlink |
| `~/devtools/libexec/sofa/` | CLI implementation and private Python dependencies |
| `~/devtools/share/sofa/` | Workflow templates, skills, model defaults and vocabularies |
| `<project>/.sofa/project.json` | Project settings; can be committed. `init` never stages or commits files. |
| `<project>/.beads/dolt/` | Project-owned Beads issue database |
| `$XDG_STATE_HOME/sofa/projects/<id>/` | Operator-approved endpoint, ledger, worktrees, traces and log; defaults under `~/.local/state` |

In the project config, `workflow` can be `shared:chufu-intake.json` or a JSON
filename relative to `.sofa/`. A custom planning template selects named planning
processes; command workflows reference an installed single-command template by
`action` rather than supplying shell commands. The [whitespace example](examples/check-staged-workflow.json)
is an explicit alternative, never the Chufu default. `skills` maps skill IDs
to files under `.sofa/` or `shared:<skill-id>`; an empty mapping uses installed
skills. `models` can name the approved planner, a local JSON file or
`shared:static.json`. Project settings cannot authorize a new network endpoint.

To register hosted gateway models without changing the live planner, add
`providers` beside `planner` in the model declaration:

```json
{
  "planner": "qwen3.8-flash-next-coder-iq1_m",
  "providers": {
    "openrouter": [
      "deepseek/deepseek-v4.1-flash-1017",
      "nvidia/nemotron-3-ultra-550b-a55b:free",
      "baidu/ernie-5.5-flash-preview:free"
    ]
  }
}
```

`sofa status .` reports these under `health.planner.registered_providers`;
they are catalog entries, not fallbacks or a claim that the gateway is running.
Registration alone leaves planning and source research on the approved local model.
OpenRouter aliases must exist in the [gateway catalog](gateway/strata.yaml)
installed under `share/sofa/gateway`. Its two `:free` entries above have a
zero price ceiling; DeepSeek 1017 is paid. The gateway reads
`OPENROUTER_API_KEY` from its own environment, never from the project file.

### Pool models for initial classification

The workflow chooses the step; the controller assigns different ready issues to
idle models. The local planner has one slot. To propose another, add a
`classifiers` list beside `planner` and `providers` in the model declaration.
Each entry must already be registered under `providers.openrouter` and have
an installed zero-price deployment with fallback disabled. An omitted or empty
list keeps single-worker behavior. Catalog registration is not approval.

For a project where the operator wants hosted classification, run
`sofa init . --workflow chufu` to review the selected models and bind an
operator-managed local LiteLLM gateway. This gateway must serve the installed
aliases, expose `/v1/models` and return `x-litellm-model-id` on completions.
Sofa does not start it. For an authenticated gateway, place a scoped **LiteLLM
client key** in `classifier-gateway.key` beside the private `operator.json`,
readable only by the operator (mode `600`). Sofa sends it only to the selected
gateway, not to the local planner or OpenCode. The confirmation covers the issue text, metadata and
committed source/test excerpts requested by those models. Changing the list
requires fresh approval; the project file cannot change the gateway endpoint.

Only `internal-intake.separate-defects` uses these additional slots. All
classifiers get the same read-only research tool and must pass the same result
validator. Each attempt pins one issue and one model; a malformed reply is
logged, not published. Other steps remain exclusive and use the local planner.
For progress, `sofa status . | jq '.active_steps[] | {issue, model, step_log}'`
shows each assignment. Compare its transcript with the sibling retrospective
on success. An unavailable pool member is shown under `unavailable_models`
and checked again after a minute; it does not take down a healthy peer.

### Daily free budgets

OpenRouter limits `:free` models per UTC day (50 requests, or 1000 once at least
9 credits have been purchased) across every key on the account. Set the limit
for a pool member beside `classifiers`:

```json
"classifiers": ["nvidia/nemotron-3-ultra-550b-a55b:free"],
"daily_requests": {"nvidia/nemotron-3-ultra-550b-a55b:free": 50}
```

Sofa counts the requests it sent to that model since 00:00 UTC. At the limit it
stops offering the model work until the next 00:00 UTC (`model.budget_exhausted`;
`sofa status` lists it under `unavailable_models`). Sofa can see only its own
requests, so the count is a lower bound; the provider stays authoritative. A 429
whose body says `limit_source: openrouter_free_tier_daily` means the budget is
spent, whoever spent it. Sofa then treats the remaining budget as zero until the
reset time in `X-RateLimit-Reset` and records that in the ledger, so a restart
does not probe again. Any other 429 (per-minute, upstream capacity) keeps the
one-minute retry. Changing `daily_requests` changes the workflow version; drain
and relaunch to apply it.

## Install from source

On Linux, run `python3 src/install/install.py --prefix "$HOME/devtools"` from the Sofa
source tree using Python 3.10+ with [PyYAML](requirements.txt). Put the
prefix's `bin` on `PATH`. The controller requires Git, Beads/Dolt, `unshare`
with user/PID namespaces, and OpenCode for model workflows. Offline source
inspection requires Bubblewrap (`bwrap`, with `--disable-userns` support),
`prlimit`, `sed`, and an `awk` implementation inside the Linux devcontainer
(Debian packages: `bubblewrap`, `util-linux`, `sed`, `git`, and `gawk` or `mawk`).
Launch checks that the isolated shell can run `sed`, `awk` and `git` and redirect to `/dev/null`.
If isolation is unavailable, launch reports the failed check;
Sofa never falls back to running a command in the live checkout.

[Requirements](Requirements.md) · [Process definition](Process%20Definition.md) ·
[Implementation plan](Appendix%20B%20Implementation%20Plan.md)
