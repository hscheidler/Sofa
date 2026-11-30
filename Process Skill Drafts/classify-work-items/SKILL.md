---
name: classify-work-items
description: Classify one work item as defect, enhancement, refactoring, or other, and assign severity, priority, and a cost estimate with rationale.
---

# Classify a work item

Classify exactly one issue or task. Do not reproduce, fix, or implement it.
Work discovered while classifying is filed as a new item, not fixed.

In `category-only` mode do steps 1 and 2, report the category, evidence and
ambiguity, then stop. The runner deduplicates before routing. In full mode use
the reproduction or enhancement evidence to do the assessment below. A TODO
heading, suggested priority or proposed fix is input, not a classification.

The process runner injects a Project vocabulary block: severity levels with
their criteria and effects, risk levels with their criteria, and cost bands
with budgets. Classify only within that block, evaluating the item's evidence
against each level's criteria and boundary rules. Never classify from level
names alone. If the block is missing, or a level has no criteria, stop and
report a configuration error instead of choosing a level.

1. Read the work item, its links, and its history. Separate what the reporter
   states, what you can confirm in the code base, and what you infer. Identify
   a described solution to an unspecified problem; classify by the underlying
   problem and record the interpretation.

2. Choose one category:
   - **defect**: observed behavior deviates from expected behavior
   - **enhancement**: a new capability or changed behavior is requested
   - **refactoring**: a behavior-preserving restructuring or quality change
   - **other**: question, support request, spam — state the reason
   Ambiguous items get their best category with the ambiguity recorded.

3. Classify severity from customer impact: what workflow is blocked or
   degraded, how often it occurs, and whether a workaround exists. Match the
   item against each severity level's criteria and boundary rule in the
   Project vocabulary block; record the criteria that matched. Unknown
   frequency or impact stays unknown; do not invent likelihood.

4. Classify risk: the complexity of the change the fix would require —
   touchpoints, components, test coverage, and interaction with other
   components. Higher risk means more verification gates.

5. Estimate implementation cost in the project's bands from scope evidence:
   files or modules affected, tests that must change, and how many related
   tasks share the change. The estimate is a scope reading, not a guess of
   your own effort.

6. Derive priority from customer impact, cost, and risk, in that order of
   weight. State one line of rationale per factor. If a factor is unknown,
   lower confidence instead of assuming a value.

7. Record relationships you can support with evidence: dependency on or
   blocking of other known items, related items, and the work item or step
   run this discovery came from. Link types must match the store's vocabulary.
   Do not create links for suspected but unconfirmed relationships; list them
   as candidates.

Return a structured result: category, severity, risk, cost estimate, priority,
confidence, evidence per factor, rationale, relationship proposals, and
open questions. If a decision needed real trade-offs, emit the expert-request
block per the appended blurb rather than resolving it silently. Report
coverage: what you read and what you could not access. The runner-appended
retrospective and hand-over blocks follow your result.
