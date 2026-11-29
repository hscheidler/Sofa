# Process step skill drafts

These are drafts, not installed skills. Each directory contains a standalone
`SKILL.md` with agent-skills-style metadata. Install only after checking the
target agent's discovery rules.

These skills drive process steps in [Requirements.md](../Requirements.md):
they classify and route one work item at a time. They assume a work-item
store (see Appendix B: Beads) with link types, priorities, and a status
vocabulary; the project's configuration supplies the vocabulary and bands.

| Step | Skill |
|---|---|
| 1b/1h: separate defects from enhancements; classify, prioritize, estimate | [classify-work-items](classify-work-items/SKILL.md) |
| 1b/1h: identify duplicates | [identify-duplicates](identify-duplicates/SKILL.md) |

Both skills are single-item: batching and queue draining belong to the
process runner, not to the skill. The runner also appends the shared
[Common Activity Blurbs](../Common%20Activity%20Blurbs/README.md) to every
inferential step; step skills do not restate retrospective, hand-over, or
expert-request blocks.

## Evaluate rather than assume

Run both skills with the models and stores actually used on representative
items with known answers: clear defects, enhancements that are really fixes
to unspecified problems, refactoring requests, near-duplicates that are not
duplicates, and ambiguous items. Record wrong categories, wrong link types,
invented likelihoods, missed duplicates, and closed-on-guess decisions as
defects in the skill. Cost, context size, and wall-clock time belong to the
same experiment. See [2c. A/B Experiments for Skill Changes](../Requirements.md).
