# Common Activity Blurbs

Shared instruction fragments for §Common Activities. They are fragments, not
skills: the process runner appends them to every inferential step's prompt
(cross-cutting, §Configuration), after the step skill and the Project
vocabulary block. The active milestone determines which activities exist.

| Blurb | Activity | Injection |
|---|---|---|
| [retrospective.md](retrospective.md) | Retrospective (mandatory, sensor) | every inferential step |
| [hand-over.md](hand-over.md) | Hand-over (mandatory, guide) | every inferential step |
| [ask-the-expert.md](ask-the-expert.md) | Ask the Expert (optional, guide) | from Chufu M2; the Coordinator can also force it on time/token overrun |

Rules:

- In Chufu M1 append only retrospective and hand-over. Tell the agent that the expert-request
  instructions apply only when the expert blurb is supplied. If a necessary decision cannot
  be made from evidence or policy, request a manual Beads decision; never wait for an expert
  thread that does not exist. Ask a Human uses the same durable decision in the M2 inbox.
- Each blurb stays under ~35 lines; focus beats completeness (§context
  constraint). Current drafts are 33/31/35 lines, 4,937 characters ≈ 1.4k
  tokens appended to **every** inferential step. That is the overhead §2d
  measures with and without them; treat trimming as an experiment, not a
  guess about what the models need.
- Field names in the blocks are stable keys the runner parses and aggregates;
  only `notes` and free-text values are for prose. Renaming a field changes
  what the self-improvement steps and dashboards can read.
- Order in a step's output is fixed: step result, then coverage, then the
  retrospective block, then the hand-over block. The hand-over summarises the
  step; the retrospective reports on the harness.
- Runner-side mechanics stay in the runner, not in the blurb: posting the
  retrospective to the step run, posting threads to the work item (Beads
  comments), delivering answers back, deadlines and escalation.
- Ask a Human is not a blurb: it is a gate with inbox, deadline, and
  escalation semantics the runner owns; only the trigger phrase ("post an
  Ask a Human request") may appear in step skills.
- The observer retrospective (§2a, a different model reviewing a completed
  task) is a separate skill, not this blurb — agents are overconfident about
  their own work, so the second view must not share the same first-person
  instructions.

## Evaluate rather than assume

The retrospective phrasing (search for specific inefficiencies before
claiming none, first-person, harness-focused) is calibration from
[ReadingList.md](../ReadingList.md) and has not been validated on this
harness. Measure it in §2c experiments with and without phrasings, like the
review skill drafts do.

Run the same experiment on the other two and record these as defects:

- retrospective: `none` everywhere with real friction present; a block that
  only restates the work; a failed step that skipped the block; `cheaper`
  answered as confidence instead of `unsure`
- hand-over: pronouns or missing ids; an `assumed` claim phrased like a
  verified one; `next` that needs the step's output to act on; decisions
  without the rejected option
- expert-request: a request where configuration settled the choice; a
  request about a fact that a command would settle; an option list with no
  consequences; answers received but not reflected in the decision
