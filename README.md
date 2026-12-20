<!-- Copyright (C) 2026 Hannes Scheidler
     SPDX-License-Identifier: Apache-2.0
     Licensed under the Apache License, Version 2.0 (the "License");
     you may not use this file except in compliance with the License.
     You may obtain a copy of the License at
         http://www.apache.org/licenses/LICENSE-2.0
     Unless required by applicable law or agreed to in writing, software
     distributed under the License is distributed on an "AS IS" BASIS,
     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
     See the License for the specific language governing permissions and
     limitations under the License.
-->

# Sofa

Sofa is the Lights-out Software Factory: a software factory for lights-out agentic programming, configurable for multiple teams and projects. It fixes defects and builds features through Specification driven development. Its input comes from other systems (e.g. issue trackers, requirement databases). Other systems (CI, deployment, operations, customer service, etc.) take over once a code change is merged into the production code base.

Note: This project is pre-alpha. It works for me, your mileage will vary.

## Difference to other software factories

- Human review gates are optional, configure the workflow according to the risk profile of your project. Spec-driven development depending on reviews of design documents and PRs is just as easy as full automation.
- The system classifies all work items to prioritize for a balance of customer value and code quality.
- Cost and budget awareness picks the most cost-efficient model for each task.
- Self-inspection identifies friction and automatically fixes itself.

## What this project does

Sofa is a software factory for agentic programming. It carries a work item from
an issue tracker through classification, deduplication, design, definition of
done and task planning, then implements and verifies each task and merges the
result. Models make the inferential decisions; a thin process runner makes the
deterministic ones - claims, worktrees, checks, gates, budgets and the ledger.

[![Sofa workflow overview](docs/design/workflow-overview.svg)](docs/design/workflow-overview.svg)

The [requirements](docs/design/requirements.md) state what the factory must do,
and the [process definition](docs/design/process-definition.md) gives the
concrete form: the queues, the step registry, the graphs, the gates and the
budgets.

Sofa also measures its own code quality. The scheduled quality scan writes the
[current quality heatmap report](https://hscheidler.codeberg.page/Sofa/.sofa/quality/report.html)
([source](.sofa/quality/report.html)), showing per-component scores, smell
families and changes since the previous scan; the report is committed with the
live store and served as rendered HTML through Codeberg Pages. Regenerate it on
demand with `sofa quality report --format=html`. 

## Why it is useful

- **One loop from issue to merged change.** Intake, triage, planning,
  implementation, verification and review are configured steps, so an operator
  does not drive each one by hand. 
- **Verification is not optional.** The project's own checks, a per-criterion
  verification and an adversarial review run under a different model than the
  implementer, and a test that encodes "done" cannot be edited by the agent it
  verifies.
- **Effort follows risk.** A trivial change skips reviewers and gates; a risky
  one waits for a human gate, and the budget is spent on the most valuable work
  first.
- **Nothing is silently dropped.** Work discovered during a step is filed as a
  new work item linked to its origin, and every refusal, pause and metered
  request leaves a record.
- **Self-improving.** The system inspects itself to identify friction and cost
  and automatically improve itself. Our latest [code quality report](https://hscheidler.codeberg.page/Sofa/.sofa/quality/report.html).

## Getting started

Sofa installs from a source checkout on Linux, with Python 3.10+ and PyYAML.
The controller needs Git, `unshare` with user/PID namespaces, and OpenCode for
model workflows; offline source inspection additionally needs Bubblewrap with
`--disable-userns`, `prlimit`, `sed` and `awk`.

```bash
python3 src/install/install.py --prefix "$HOME/devtools"
```

Put the prefix's `bin` on `PATH`, then, in the project to run:

```bash
sofa init .
sofa launch .
sofa status .
```

`sofa init .` proposes a workflow, confirms the local OpenAI-compatible API
base, picks a model from its `/models` inventory and records the decision owner
and the step timeout, including 240 seconds for the final answer. `sofa launch .`
authorises processing with that saved
binding, and `sofa status .` reports the workflow, the eligible count, the
active steps, the log path and health. The first-run walkthrough, the log and
transcript locations, the file layout and the classifier pool models are kept in
the [operations runbook](docs/design/process-definition.md#8-operations-runbook).

## Contributing

Every change reaches the code base the same way, whoever writes it:

- File the work as a work item in `.sofa/issues/`; the pipeline classifies,
  deduplicates, designs and plans it, and the plan's tasks carry their own done
  criteria as executable checks where possible.
- Tests are sensors, not the thing to change: never edit an assertion, delete a
  test, add a skip or widen a tolerance to make a check pass - fix the code, and
  report a check that cannot pass without weakening it.
- Run the project's checks before proposing a change: `python -m ruff check .`,
  `python -m mypy src/sofa src/ottoman src/diwan`, and
  `PYTHONPATH=src python -m unittest discover -s tests -t . -p "test_*.py"`.
- Delivery - push, pull request, merge - belongs to the merge step, not to the
  change that implements the work.

The [project structure](docs/design/project-structure.md) document says where
code, tests and configuration live.

## Support

- **A step failed.** Start with `sofa status .`, which names the health, the log
  and any active step, then read the controller log and that step's transcript.
- **Pause and inspect.** `sofa shutdown .` stops taking new work and names the
  active steps; Ctrl-C while waiting (or `--force`) cancels the remaining worker
  trees and holds interrupted issues for inspection.
- **File what you found.** A defect, an improvement or a diagnostic gap found
  while working is filed as a new work item linked to the task and step run it
  came from, never fixed silently and never dropped.
- **Open questions.** Design gaps are listed under "Gaps exposed by writing this
  down" in the [process definition](docs/design/process-definition.md).

## Who maintains Sofa

Sofa is maintaining itself. It gives itself feedback about friction and generates tasks for itself.
Since that is not yet trustworthy, I'm guiding the design of major features.

## Install from source

On Linux, run `python3 src/install/install.py --prefix "$HOME/devtools"` from the Sofa
source tree using Python 3.10+ with [PyYAML](requirements.txt). Put the
prefix's `bin` on `PATH`. The controller requires Git, `unshare`
with user/PID namespaces, and OpenCode for model workflows. Offline source
inspection requires Bubblewrap (`bwrap`, with `--disable-userns` support),
`prlimit`, `sed`, and an `awk` implementation inside the Linux devcontainer
(Debian packages: `bubblewrap`, `util-linux`, `sed`, `git`, and `gawk` or `mawk`).
Launch checks that the isolated shell can run `sed`, `awk` and `git` and redirect to `/dev/null`.
If isolation is unavailable, launch reports the failed check;
Sofa never falls back to running a command in the live checkout.

[Requirements](docs/design/requirements.md) · [Process definition](docs/design/process-definition.md) ·
[Project structure](docs/design/project-structure.md)
