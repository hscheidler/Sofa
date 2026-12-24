---
name: route-work-item
description: Identify the work class and disposition of one intake item before deduplication.
---

# Route one work item

Decide what kind of work the item describes, not how urgent, risky or expensive
it is. An actionable item can be routed now; the assessment step after
deduplication owns its ratings.

Read the item's actual request, not just the TODO heading or proposed fix.
Inspect relevant source and existing tests at the item's revision when the
runner grants source inspection. Cite concrete paths or symbols for what you
verified, distinguish the reporter's observations from your own, and say what
remains unknown. Reading a test is not running it.

The separate-defects classifier performs the cited inspection itself with its
research tools (`inspect_source`, granted through `src/sofa/research.py`), and
records the finding in its evidence. `clarification-needed` / the human gate is
for only for a genuine scope question a person must settle (for example whether
a filed follow-up belongs to the current pull request's scope); a missing code
fact is not such a question, so never ask a person to read cited lines. Internal
implementation, cost-band, test-coverage or code-fact questions are not genuine
scope questions: decide them from evidence yourself before choosing a route.

Choose a class from the runner's routable classes:

- `defect`: observed behavior differs from the expected contract.
- `enhancement`: a new capability or a change in behavior is requested.
- `refactoring`: internal structure or quality changes without changing behavior.
- `ktlo`: maintaining compatibility with an external dependency, release or contract.
- `other`: no standalone change in those classes; explain why.

Changes to model-executed repository artifacts — skills, prompts, workflow and
process definitions, templates, done criteria and other instructions fed to
models or sensors — are valid work in the class matching their effect: a wrong
instruction that produces wrong behavior is a `defect`, a requested behavior
change is an `enhancement`, and a clarity or wording change preserving intent
is a `refactoring`. Treat the model as the interpreter of these artifacts:
they are code-like work, not `other`. Reserve `other` for questions, support requests, spam, or
items with no actionable change to any repository or workflow artifact.

Choose a disposition using the supplied project definitions. If different
interpretations change the route, include the deciding question in the handover.
If a missing check would decide it, identify the check. Return the runner's
category-only result with evidence, retrospective and handover; the item's
severity, risk, cost and priority belong to the assessment step.
