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
- The runner validates: unique names, criteria reference observable facts,
  effects name real gates or queues.

Skills read this block through the runner; they never open these files.

`process.mvp.yaml` is the other half of the project layer: queues, steps, process
graphs, gates, budgets and scheduling for the Appendix B build. Same contract
applies — the runner reads it, skills never do, and a value written as
`unresolved` makes the runner refuse to start that process rather than choose
one for it. Every open point it names maps to a gap in
[Process Definition.md](../Process%20Definition.md).
