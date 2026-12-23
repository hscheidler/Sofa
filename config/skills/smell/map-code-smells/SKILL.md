---
name: map-code-smells
description: Map code smells across a bounded system and optionally compare the map with a prior revision or saved baseline.
---

# Map code smells

Create a smelliness map, not a code review or refactoring plan. A smell is a
symptom, not proof of a defect. Do not change the system.

1. Establish the target revision, scope, exclusions, available catalog,
   detection tools, and budget. Inventory the modules and tests in scope.
   Record generated or external code and anything inaccessible or excluded.
2. Select the applicable focused mapping skills: architecture, object
   responsibilities, object hierarchies, implementation, test reliability,
   and test structure. Assign bounded areas and catalog categories, using
   separate agents when useful. Record unassigned categories and areas.
3. Before collecting counts, define occurrence units, definitions (including
   metric definitions such as cyclomatic complexity and function-length
   thresholds), detection methods, thresholds if used, and sampling. Record
   tool versions and limitations. Use correlated indicators (test coverage
   and mutation results, function length, cyclomatic complexity/CCN, duplication,
   compiler/linter/static-analysis diagnostics) as measured supporting
   evidence rather than standalone proof, and record missing tooling as a
   coverage gap. For concentrations, record blast radius (affected modules,
   callers, or external consumers) where evidence supports it. Distinguish
   intentional transitional migration or compatibility scaffolding from
   accidental duplication or speculative code when migration context is
   visible; mark unknown otherwise. Aggregate and deduplicate only equivalent
   observations; retain distinct smell categories on the same code. Do not
   treat unexamined areas as clean.
4. Produce a map grouped by module and smell category. For every observation
   include location, evidence, occurrence unit, detection method, and confidence
   or uncertainty. Include counts, inspected versus total scope, sampling,
   exclusions, and unchecked categories. Clearly label partial counts; do not
   infer system-wide totals from a sample.
5. If comparing with a saved map or prior revision, use the same scope,
   definitions, units, methods, thresholds, and sampling where possible.
   Match occurrences across moves and renames and report persisting, resolved,
   new, removed-with-code, and unknown cases with evidence. Call a smell
   resolved only when its comparable location was examined and the symptom
   is absent. Explain changed coverage and methodological differences; do not
   claim causation.

Summarize concentrations as possible targets for a separate review, not
actionable defects. Do not silently drop low-confidence observations. Return
the map and metadata; save it only to a user-specified location when requested.
