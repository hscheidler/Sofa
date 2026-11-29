# Smell mapping skill drafts

These are uninstalled drafts for a **separate smell-mapping command**, not
code-review instructions. Start with [map-code-smells](map-code-smells/SKILL.md)
for a system or bounded area; it coordinates the focused mapping perspectives
below. The categories come from [Code Smells.md](../Code%20Smells.md).

| Mapping perspective | Skill |
|---|---|
| Architecture and modules | [map-architecture-smells](map-architecture-smells/SKILL.md) |
| Class responsibilities and collaboration | [map-object-responsibility-smells](map-object-responsibility-smells/SKILL.md) |
| Hierarchies and indirection | [map-object-hierarchy-smells](map-object-hierarchy-smells/SKILL.md) |
| Functions and implementation | [map-implementation-smells](map-implementation-smells/SKILL.md) |
| Test behavior and reliability | [map-test-reliability-smells](map-test-reliability-smells/SKILL.md) |
| Test structure and maintainability | [map-test-structure-smells](map-test-structure-smells/SKILL.md) |

The map inventories observable symptoms and uncertainty. It may help choose
targets for a separate code review, but it does not assert that a smell is a
defect or prescribe a refactoring. The review produces actionable issues; it
is a different command and need not be run when generating a map.

## Repeated maps

For comparison, retain each report and use the same scope, smell definitions,
occurrence units, detection methods, thresholds, and sampling strategy where
possible. Record the revision, exclusions, evidence, and coverage for each
run. If any of these differ, identify the resulting limitations rather than
presenting counts as directly comparable.

Match occurrences across revisions, including moves or renames, and report
persisting, resolved, new, removed-with-code, and unknown cases. Call a smell
resolved only when its comparable location was examined and the symptom is
absent. A lower count is an indicator for investigation, not proof of improved
design or of causation. Removed or unexamined code can also reduce observed
counts. Save a baseline in a user-specified location when persistence is
requested.
