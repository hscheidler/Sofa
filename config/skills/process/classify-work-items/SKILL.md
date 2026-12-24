---
name: classify-work-items
description: Classify one work item as defect, enhancement, refactoring, or other, and assign severity, priority, and a cost estimate with rationale.
---

# Classify a work item

Classify exactly one issue or task. The product is the classification;
reproduction, fixes and implementation belong to other steps. Work discovered
while classifying is filed as a new item.

This is the full assessment after routing and deduplication. Use the
reproduction or enhancement evidence to do the assessment below. A TODO
heading, suggested priority or proposed fix is input, not a classification.

The process runner injects a Project vocabulary block: the work-class values and
classification dispositions and what each means, severity levels with their criteria and effects, risk levels
with their criteria, cost bands with budgets, and priority levels. This step is
the exception to the rule that skills never read definitions: a classification
that does not know the values it may choose and the criteria that decide them is
a guess no sensor can check, so the block is required here and nowhere else.
Classify only within that block, evaluating the item's evidence against each
level's criteria and boundary rules. If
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
      integrate with. The cause is a label on the item, separate from the class:
      all four are `ktlo`
    - **operations**: work whose product is the factory's own diagnostics
    - **other**: question, support request, spam — state the reason
   Changes to model-executed artifacts (skills, prompts, workflow and process
   definitions, templates, done criteria and other instructions) are changes
   to behavior, not `other`: the model or sensor executes them like code.
   Classify a wrong instruction by its effect as `defect`, a requested behavior
   change as `enhancement`, and a behavior-preserving clarity or wording change
   as `refactoring`. Use `other` only for questions, support requests, spam, or
   items with no actionable change to any repository or workflow artifact.
   The block's definitions win where they differ from this list. Any filer — an
   operator, an agent, an adapter or a scheduled producer — may file any of
   these. An ambiguous item gets its best-supported class with the ambiguity
   and rejected reading recorded in `evidence` or `basis`. Select a separate
   classification disposition from the project vocabulary. Resolve factual,
   code, test-coverage, measurement, cost-band and implementation-design
   questions yourself from the work item, repository, tests, history, project
   memory and project rules; record the alternative you rejected and why, and
   return `assessed` (or `not-worth-it` when the measured-value rule applies)
   with complete ratings. Reserve `clarification-needed` for an operator-owned
   product intent or external scope that no repository evidence or project
   rule can settle; never return it for a question you can reason through. A
   missing check is run with your tools, not left as `evidence-needed`. A
   clear performance proposal phrased as a guardrail is still an enhancement.

3. Classify severity as the combination of two measurements: **impact** — how
   much damage the defect does to the customer's workflow when it occurs, that
   is what is blocked, degraded or wrong, and whether a workaround exists — and
   **likelihood** — how often it occurs: always in normal use, regularly, once
   in a rare path, or unknown. Match the pair against each severity level's
   criteria and boundary rule in the Project vocabulary block; record the
   criteria that matched. Severity needs both measurements, and an unknown
   frequency or impact stays unknown: report `unknown` when the evidence does
   not state it.

4. Classify risk: the complexity of the change the fix would require —
   touchpoints, components, test coverage, and interaction with other
   components. Ask the one-way-door question after the change has been used:
   what restores the prior working state, including data and consumers? Record
   the rollback action, evidence and residual effects. Apply the project's
   reversibility floor without reducing any other risk; an unknown recovery
   path is not in itself proof of irreversible effects. Higher risk means
   more verification gates.

   Rate this task's own change, not its parent design or a sibling task. Each
   task in a batch has its own touchpoints, criteria and tests: never copy a
   sibling's risk basis, rollback text or risk level onto another task. A
   small additive change confined to one component with its tests extended and
   a readily reversible rollback is medium at most even when it adds an internal
   helper, an operator read path, or a route on the local dashboard; high and
   extreme are reserved for externally consumed wire/API or format contracts,
   coordinated migrations, or genuinely thin coverage across several
   components. The project's high/extreme risk routes through the referee
   approval gate, so over-rating a simple task creates an unnecessary referee
   request the evidence does not need.

5. Estimate implementation cost in the project's bands from scope evidence:
   files or modules affected, tests that must change, and how many related
   tasks share the change. The estimate is a scope reading, not a guess of
   your own effort.

6. Derive priority by judgement, not a formula, from customer impact, effort, and
   risk, in that order of weight: high customer impact raises it; higher effort
   lowers it; higher risk lowers it. Weigh the factors against each other and
   choose the level the balance of evidence supports — there is no threshold or
   score that decides it. State one line of rationale per factor. If a factor is
   unknown, reason the closest supported value from the other evidence and
   record what remained uncertain; do not hand the rating to the operator.
   Apply the project's backlog rule for performance enhancements without
   supporting measurements. Every priority is one of the block's levels;
   `unknown` is only the value when no evidence supports any rating. Structured
   values use stable keys; rank prefixes belong only to localized report
   displays.

7. Record relationships you can support with evidence: dependency on or
   blocking of other known items, related items, and the work item or step
   run this discovery came from. Link types must match the store's vocabulary.
   Create links only for relationships you can support with evidence; list the
   rest as candidates.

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
