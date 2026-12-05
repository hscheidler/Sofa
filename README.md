# Sofa — Software Factory

A software factory for lights-out agentic programming: it fixes defects and builds
features through spec-driven development. Input comes from other systems (issue
trackers, requirement databases); once a change is merged into the production
code base, other systems (CI, deployment, operations) take over.

The specification drives everything in this repository. See
[Requirements.md](Requirements.md), including Appendix A (candidate open source
components) and Appendix B (minimum implementation to experiment).

## Repository layout

| Path | Content |
| --- | --- |
| [Requirements.md](Requirements.md) | The specification: goals, tenets, processes, coordinator, security |
| [Code Review.md](Code%20Review.md) | Guidelines for bounded, comprehensive reviews of existing systems |
| [Code Smells.md](Code%20Smells.md) | Code smell catalog with strong/weak symptom labels |
| [ReadingList.md](ReadingList.md) | Field research: practitioners, research papers, and what they mean for the requirements |
| [Work Item Schema.md](Work%20Item%20Schema.md) | Metadata schema: Beads' pre-defined fields, the Sofa extension block, data kept outside the tracker |
| [Process Definition.md](Process%20Definition.md) | The concrete process: queue registry, step registry, step graphs for §1a–§1j and §2a–§2d, gates, budgets, runner responsibilities, gaps |
| [Beads Formula Assessment.md](Beads%20Formula%20Assessment.md) | Whether a Beads formula can carry the workflow: what it expresses, what the runner must supply, Beads' traps |
| [Project Configuration/](Project%20Configuration/README.md) | Vocabularies (severity, risk, cost bands, priority) where every level defines observable criteria and its effect |
| [Review Skill Drafts/](Review%20Skill%20Drafts/README.md) | Draft review skills: focused review perspectives (uninstalled drafts) |
| [Smell Mapping Skill Drafts/](Smell%20Mapping%20Skill%20Drafts/README.md) | Draft skills for mapping code smells (uninstalled drafts) |
| [Process Skill Drafts/](Process%20Skill%20Drafts/README.md) | Draft skills for the process steps: classify, route, define done, plan, protect sensors, implement, verify |
| [Common Activity Blurbs/](Common%20Activity%20Blurbs/README.md) | Shared instruction fragments appended to every inferential step |
| [3rd party/](3rd%20party/) | Third-party notes and examples, e.g. [pr-security-review.md](3rd%20party/pr-security-review.md): gathered ideas and reference material, **not an active input** — no process step or skill reads them |

## Status

The M1.0 preflight and M1.1 trusted TODO intake are implemented. Dispatch, classification
and model integrations are not.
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
bd -C "$state/work" --sandbox init --proxied-server --non-interactive --skip-hooks --skip-agents -p sofa
bd -C "$state/work" config set types.custom gate
python3 -c 'import secrets; print(secrets.token_hex(32))' > "$state/client-token"
echo "Store and token directory: $state"
bd -C "$state/work" --sandbox serve --addr 127.0.0.1:0 --auth-token-file "$state/client-token"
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
