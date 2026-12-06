---
name: classify-work-items
description: Classify one work item as defect, enhancement, refactoring, or other, and assign severity, priority, and a cost estimate with rationale.
---

# Classify a work item

Classify exactly one issue or task. Do not reproduce, fix, or implement it.
Work discovered while classifying is filed as a new item, not fixed.

In `category-only` mode do steps 1 and 2, report the category, evidence and
ambiguity and disposition, then stop. The runner deduplicates before routing. In full mode use
the reproduction or enhancement evidence to do the assessment below. A TODO
heading, suggested priority or proposed fix is input, not a classification.

The process runner injects a Project vocabulary block: the work-class values and
classification dispositions and what each means, severity levels with their criteria and effects, risk levels
with their criteria, cost bands with budgets, and priority levels. This step is
the exception to the rule that skills never read definitions: a classification
that does not know the values it may choose and the criteria that decide them is
a guess no sensor can check, so the block is required here and nowhere else.
Classify only within that block, evaluating the item's evidence against each
level's criteria and boundary rules. Never classify from level names alone. If
the block is missing, or a value or level has no definition or criteria, stop
and report a configuration error instead of choosing.

1. Read the work item, its links, and its history. Separate what the reporter
   states, what you can confirm in the code base, and what you infer. Identify
   a described solution to an unspecified problem; classify by the underlying
   problem and record the interpretation.

2. Choose one work class from the block's definitions, with the evidence and the
   ambiguity that made it uncertain:
    - **defect**: observed behavior deviates from expected behavior
    - **enhancement**: a new capability or changed behavior is requested
    - **refactoring**: a behavior-preserving restructuring or quality change
    - **ktlo**: keeping the lights on — a tool-chain release, a BOM component
      release, a CVE, or a changed API contract of a producer or consumer we
      integrate with. The cause is a label on the item, never part of the class:
      all four are `ktlo`
    - **operations**: work whose product is the factory's own diagnostics
    - **other**: question, support request, spam — state the reason
   The block's definitions win where they differ from this list. A class never
   encodes who filed it: an operator, an agent, an adapter or a scheduled
   producer may file any of these. An ambiguous item gets its best class with
   the ambiguity recorded. Select a separate classification disposition from
   the project vocabulary. If materially different readings need a decision,
   use `clarification-needed`, give the alternatives and the deciding question;
   keep supported fields, report dependent ratings as `unknown`, and do not
   route `other` to closure just because its intent is unclear. If a check
   rather than a decision would settle it, use `evidence-needed`. A clear
   performance proposal phrased as a guardrail is still an enhancement.

3. Classify severity as the combination of two measurements: **impact** — how
   much damage the defect does to the customer's workflow when it occurs, that
   is what is blocked, degraded or wrong, and whether a workaround exists — and
   **likelihood** — how often it occurs: always in normal use, regularly, once
   in a rare path, or unknown. Match the pair against each severity level's
   criteria and boundary rule in the Project vocabulary block; record the
   criteria that matched. One measurement never substitutes for the other, and
   an unknown frequency or impact stays unknown: never invent likelihood.

4. Classify risk: the complexity of the change the fix would require —
   touchpoints, components, test coverage, and interaction with other
   components. Ask the one-way-door question after the change has been used:
   what restores the prior working state, including data and consumers? Record
   the rollback action, evidence and residual effects. Apply the project's
   reversibility floor without reducing any other risk; an unknown recovery
   path is not in itself proof of irreversible effects. Higher risk means
   more verification gates.

5. Estimate implementation cost in the project's bands from scope evidence:
   files or modules affected, tests that must change, and how many related
   tasks share the change. The estimate is a scope reading, not a guess of
   your own effort.

6. Derive priority from customer impact, cost, and risk, in that order of
   weight. State one line of rationale per factor. If a factor is unknown,
   lower confidence instead of assuming a value. Apply the project's backlog
   rule for performance enhancements without supporting measurements. Never
   return N/A for priority. Structured values use stable keys; rank prefixes
   belong only to localized report displays.

7. Record relationships you can support with evidence: dependency on or
   blocking of other known items, related items, and the work item or step
   run this discovery came from. Link types must match the store's vocabulary.
   Do not create links for suspected but unconfirmed relationships; list them
   as candidates.

Return a structured result: work class with its cause label where the class is
`ktlo`, severity level with the impact and likelihood that matched, risk with its
factors, cost estimate, priority with one line of rationale per factor, the
reporter's `source-trust` (confirmed-in-code · reported-only · unknown) separate
from your own `evidence-strength` (confirmed-by-check · static-reasoning ·
hypothesis), evidence per factor, the criteria and boundary rules you applied,
relationship proposals, and open questions. If a decision needed real trade-offs,
emit the expert-request block per the appended blurb rather than resolving it
silently. Report coverage: what you read and what you could not access. The
runner-appended retrospective and hand-over blocks follow your result.
