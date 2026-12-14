---
name: scope-check
description: Decide whether a work item is inside the project's scope, with the reason and the evidence the decision rests on.
---

# Scope-check one work item

Decide one question: is this work item inside the project's scope? Answer
`in_scope` with `reason` and `evidence`. Rating severity, risk, cost and priority
is not this step's job; the classify step owns those.

## Input

- The item: its title, description and source.
- `item.problem`: the problem statement the understand-problem step returned.
- The project's purpose, as the item text and `item.problem` state it. This step's
  bundle carries no project memory, so the decision rests on those two inputs. A
  request that serves the project's purpose is in scope.

## Decide

Return exactly:

- `in_scope`: boolean.
- `reason`: one short paragraph saying why the item is, or is not, in scope.
- `evidence`: the item text or the problem statement the decision rests on.

No other key is returned. Severity, likelihood, change risk, cost band and
priority belong to the classify step, not here.

In scope: the work changes behaviour this project owns, or removes a defect from
it. Out of scope: the work belongs to another project or product, or needs a
scope this project has not adopted.

## Out of scope

An internal item: name the scope change the product owner has to decide, in
`reason`. The runner raises a human gate with that text; the item does not move
until the owner answers.

An external item: close it with an explanation the reporter can act on — what is
out of scope, and where the request belongs instead.

## Boundaries

- Do not propose a solution, a design or an estimate.
- Do not classify severity, likelihood, change risk, cost or priority.
- Do not widen the project's scope yourself; only name the change to ask for.
