---
name: review-low-value-candidates
description: Periodically scan the low-value-candidates queue for related items that together clear the measured value threshold, group them into one issue, and close the consumed candidates.
---

# Review low-value candidates

Classification parks items here when the expected benefit does not justify the measured resolution overhead for
the estimated work. This scheduled review step (monthly by default) looks for related candidates that become
valuable as one bounded work order.

1. Read `low_value_candidates` supplied by the runner and the measured overhead/value context. Candidates are
   already assessed; do not assume a candidate is worth doing alone.
2. Group candidates only when they share a component, cause, or touchpoints AND their combined expected benefit
   clearly exceeds the measured overhead of the grouped work. A group must be one coherent complete work order,
   not a parent with subtasks; unrelated candidates stay ungrouped.
3. Return `groups`: each has `title`, `description` (evidence, affected paths, rationale, member candidate ids),
   and `candidates` (ids from the supplied queue). Put no candidate in two groups. `evidence` states what you
   checked. An empty `groups` list is a valid outcome.
4. The runner creates one issue per group in the refactoring intake and closes the consumed candidates with a
   link/reason. Do not include candidates that do not belong to a group.
