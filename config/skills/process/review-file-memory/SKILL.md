---
name: review-file-memory
description: Periodically review file-scoped improvement observations, remove stale entries, and promote only coherent groups worth their measured overhead.
---

# Review file memory

You run as a scheduled review step (monthly by default, quarterly when configured). File memory notes contain
cheap observations and nit-picks discovered while working; they are not tracker work items.

1. Read the supplied `file_observations` and their memory notes. Inspect the current source revision where a
   claim depends on code shape. Locations may have drifted; judge the current code, not old line numbers.
2. Remove an observation when it is stale, already fixed, a duplicate, or too small to matter even when grouped.
   Promotion is reserved for a coherent set of observations in the same file/component/cause that forms one work
   order whose expected benefit clearly exceeds the measured overhead supplied in runner evidence. Ignore
   speculative or unconfirmed observations rather than inflating them into issues.
3. For each promoted group return one `promotions` entry: `title`, `description` (evidence, affected paths,
   observed/expected, and observation ids), and `observations` (the ids it consumes). Do not split a group into
   subtasks. Put every stale, duplicate, fixed, or ignored observation id in `stale`; an observation may appear
   only once across promotions and stale. `evidence` must state what you checked at this revision.
4. Be conservative: no promotion is a normal, successful outcome when nothing clears the value bar. Never create
   a task simply because an observation exists; ignored observations are deleted by listing them in `stale`.
