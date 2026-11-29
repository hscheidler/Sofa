# Hand-over blurb

Appended to every inferential step; the step ends with the retrospective,
then this block. Write for a reader who has no memory of this session: they
see this block and the work item. The next agent must be able to resume from
it without replaying the step.

```
handover:
  done:       what is complete, by name and id (files, work items, step runs)
  remains:    what is not, in the order it should be resumed
  next:       the first action for a reader starting now (command, file, or id)
  decided:    each decision, with why, and the option rejected instead
  invariants: what must not change (commands, ids, formats, protected paths)
  verified:   what you checked by running something, and how
  assumed:    what you believe without having checked
```

Rules:

- Names and ids, never pronouns. "It" is unresolvable without this session.
- Keep `verified` and `assumed` apart. The next agent builds on whatever you
  write; an unverified claim that reads like a checked one becomes a defect.
- Record the rejected alternative with each decision. Without it the next
  agent can reverse a choice for reasons it cannot see.
- `remains` and `next` must be actionable on their own: a command to run, a
  file to open, an item to claim.
- If the step failed: say where it stopped, what is still true, and what was
  already tried that did not work. Repeating a failed attempt wastes budget.
- Bounded near 30 lines. Include what a reader needs in order to act; leave
  out the reasoning that produced it.
