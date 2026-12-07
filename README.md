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

`sofa status .` shows the resolved workflow, eligible count, active issue/step,
log path and health. `sofa shutdown .` stops taking new work, names the active
step and waits for it. Press **Ctrl-C** while waiting (or use `--force`) to
cancel the worker tree and hold its issue for inspection. Closing the client
does not cancel the drain. `launch` reuses a matching running controller.
If the old controller is draining, unhealthy, or using a different workflow,
`launch` waits for it to stop before checking whether a replacement can start.

A failed step is requeued twice; a third failure holds that issue for
inspection without stopping unrelated work. The local planner records an
interrupted request without a receipt as **usage unknown** and releases its
slot. It never invents token counts or retries already-published work. This
also recovers the old `unreconciled provider request` timeout on the next
launch for a controller-owned, zero-cost local attempt; paid requests and
unrelated ledger holds are not cleared.

An unavailable model is a **controller** problem, not an issue failure. Sofa
checks the configured model before claiming planner work. If it disappears
between the claim and the worker's preflight, Sofa returns the issue without
using a retry and pauses dispatch. Restore the configured model on its server
(or explicitly select another served model), then run `sofa launch .`.

Initial classification **routes** the issue; severity, risk, cost and priority
belong to assessment after deduplication. Classification can inspect the
committed source and tests at the issue's revision using an offline shell
(`find`, `grep`, `sed`, `awk`, `cat`, pipelines, etc.). The source snapshot is mounted
read-only. Redirection to `/dev/null` works without exposing other devices.
The shell has no operator home, Git database, live working files or
external network. This does not enable implementation or change its write scope.
On an existing installation, run `sofa init . --workflow chufu` once to approve
sending source evidence to the selected **local** model.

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
step transcript. Sofa does not guess a category from prose.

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
response or tool result by ID. Bridge and OpenCode events record progress, not
another copy of that conversation. Requests are written before inference; a timeout or forced stop can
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

## Install from source

On Linux, run `python3 install.py --prefix "$HOME/devtools"` from the Sofa
source tree using Python 3.10+ with [PyYAML](requirements.txt). Put the
prefix's `bin` on `PATH`. The controller requires Git, Beads/Dolt, `unshare`
with user/PID namespaces, and OpenCode for model workflows. Offline source
inspection requires Bubblewrap (`bwrap`, with `--disable-userns` support),
`prlimit`, `sed`, and an `awk` implementation inside the Linux devcontainer
(Debian packages: `bubblewrap`, `util-linux`, `sed`, and `gawk` or `mawk`).
Launch checks that the isolated shell can run both filters and redirect to `/dev/null`.
If isolation is unavailable, launch reports the failed check;
Sofa never falls back to running a command in the live checkout.

[Requirements](Requirements.md) · [Process definition](Process%20Definition.md) ·
[Implementation plan](Appendix%20B%20Implementation%20Plan.md)
