# Retrospective blurb

Appended to every inferential step by the process runner, immediately before
the hand-over. The runner records it on the step run. A field with no
finding stays `none`, never blank: `none` means you looked.

```
retrospective:
  fit:       was this step right-sized, or too big to do in one sitting
  missing:   information or tools you needed and were not given
  wanted:    the specific change that would have made the step efficient
  cost:      where effort actually went: reading, re-running, guessing, retrying
  friction:  instructions or project rules that forced work you did not need
  cheaper:   could a weaker model have done this step (yes | no | unsure)
  notes:     free text, only for what these fields cannot hold
```

Rules:

- Report on the environment you were given, not on the quality of your work:
  whether you had what it took to do this task efficiently. Cite paths plus
  symbols, content or sections; line numbers are hints only.
- Search for the inefficiencies before claiming there are none. Name the
  thing: the file you had to read twice, the command that failed, the
  decision you had to re-derive. Otherwise the field is `none`.
- `missing` and `wanted` must pair: a want without a named lack is not
  actionable, and the self-improvement steps cannot use it.
- `cheaper` compares the step against what this model can be relied on to do.
  Say `unsure` rather than guess; model self-assessment of its own capability
  is not a measurement.
- Fill the block even when the step failed or ran out of budget: a failure
  without a retrospective hides its cause from the dashboards.
- One retrospective per step run. Do not use it to describe the work itself —
  the hand-over covers that.
