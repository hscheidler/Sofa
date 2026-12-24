# Smell mapping skill drafts

These are uninstalled drafts for a **separate smell-mapping command**, not
code-review instructions. Start with [map-code-smells](map-code-smells/SKILL.md)
for a system or bounded area; it coordinates the focused mapping perspectives
below. The categories and refactoring guidance come from
[code-smells.md](../../../docs/reference/code-smells.md).

| Mapping perspective | Skill |
|---|---|
| Architecture and modules | [map-architecture-smells](map-architecture-smells/SKILL.md) |
| Class responsibilities and collaboration | [map-object-responsibility-smells](map-object-responsibility-smells/SKILL.md) |
| Hierarchies and indirection | [map-object-hierarchy-smells](map-object-hierarchy-smells/SKILL.md) |
| Functions and implementation | [map-implementation-smells](map-implementation-smells/SKILL.md) |
| Test behavior and reliability | [map-test-reliability-smells](map-test-reliability-smells/SKILL.md) |
| Test structure and maintainability | [map-test-structure-smells](map-test-structure-smells/SKILL.md) |

The map inventories observable symptoms and uncertainty, including correlated
maintainability signals such as behavior coverage, compiler/static-analysis
warnings, cyclomatic complexity (CCN), function length, duplication, and
coupling when measured with a recorded tool and scope. Metrics are indicators,
not proof of quality. It may help choose targets for a separate code review,
but it does not assert that a smell is a defect or prescribe a refactoring.
Refactoring is a small behavior-preserving change that improves maintainability;
the review produces actionable issues, and is a different command that need
not be run when generating a map.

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

## Skill wording

A skill states the behaviour to produce, not the behaviour to avoid: naming a
forbidden concept activates it, so a prohibition is kept only where the model has
a default toward the act or the act is a safety or ownership boundary, and it is
always paired with the positive alternative. The guideline and its research base
are in [Process Skill Drafts/README.md](../Process%20Skill%20Drafts/README.md#negative-direction).
