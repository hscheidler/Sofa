---
name: review-file-memory
description: Periodically review file-scoped improvement observations, remove stale entries, and promote only coherent groups worth their measured overhead.
---

# Review file memory

You run as a scheduled review step (monthly by default, quarterly when configured). File memory notes contain
cheap observations and nit-picks discovered while working; they are not tracker work items.

1. Read the supplied `file_observations` and their memory notes. Inspect the current source revision where a
   claim depends on code shape. Locations may have drifted; judge the current code, not old line numbers.
2. Remove an observation only when it is stale, already fixed, a duplicate, or not worth doing even when
   grouped. Promotion is reserved for a coherent set of observations in the same file/component/cause that
   forms one work order whose expected benefit clearly exceeds the measured overhead supplied in runner
   evidence. This is a selective review: leave observations you neither promote nor find clearly stale in
   memory for a later review; do not promote speculative or unconfirmed observations just to address them.
3. For each promoted group return one `promotions` entry: `title`, `description` (evidence, affected paths,
   observed/expected, and observation ids), and `observations` (the ids it consumes). Do not split a group into
   subtasks. Put only genuinely stale, duplicate, fixed, or not-worth-doing observation ids in `stale`; an
   observation may appear only once across promotions and stale, and observations omitted from both lists stay
   in memory. `evidence` must state what you checked at this revision.
4. Be conservative: no promotion and an empty `stale` list are normal, successful outcomes when nothing clears
   the value bar or needs removal. Never create a task simply because an observation exists. Promoted and stale
   observations are removed as entries, but their memory note file stays even when it becomes empty.
