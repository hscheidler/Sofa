---
name: map-implementation-smells
description: Map function, implementation, and API-usage smells in a bounded system without performing a code review.
---

# Map implementation smells

Inventory symptoms in the assigned scope, not defects or refactoring tasks.
Record revision, boundaries, exclusions, occurrence units, detection methods,
thresholds if used, and inspected coverage before reporting counts.

1. Inspect **duplicated code** (exact and near-duplicate logic, copy-paste
   variants, repeated validation, error-reporting or log-and-throw blocks, and
   repeated wrapper/configuration code), **long function** (including long
   multi-step functions), **long parameter list** (high parameter count),
   **callback hell**, and **excessive nesting** (nesting depth) in
   representative paths. Function length depends on content and levels of
   abstraction; describe the evidence rather than treating length alone as
   proof. Treat step comments, conditional blocks, raw loops, and repeated data
   groups as seams that mark candidate extract-function steps; a block used
   once can still deserve a named abstraction.
2. Inspect **complicated or complex conditional expressions** (long compound
   boolean predicates, nested conditionals, duplicated guards) and **raw loops**:
   hand-written loops that implement a larger algorithm or re-implement standard
   traversal, filter, transform, search, fold, or min/max operations where an
   existing algorithm or collection pipeline would express the intent. Trivial
   loops can be clear and appropriate; judge intent and context.
3. Analyze **cyclomatic complexity/CCN** (cyclomatic complexity number) and
   function length/size where the code or an available analyzer permits. Use
   one stated decision-point definition per scan (for example 1 plus
   `if`/`elif`, loops, `except`/`catch`, `case`/`when`, ternary, and
   short-circuit boolean branches) and record per-function values, the chosen
   definition, tool and version, threshold, and unmeasured functions. Inspect
   high-CCN functions together with nesting depth, length, duplicate branches,
   and complicated expressions as correlated indicators rather than standalone
   proof. Record absent analyzers or unmeasured scope as unexamined coverage.
4. Examine **dead or unreachable code** using available callers and execution
   mechanisms. Record dynamic, generated, external, and reflection-based use
   as unknown when it cannot be ruled out; record a removal candidate rather
   than claiming code is safe to remove.
5. Inspect **premature or speculative generalization**: unused or needless
   parameters, flags, callbacks, generic hooks, templates instantiated with one
   type, or a base class/interface with one implementer without a
   dependency-inversion reason. Check real call sites and planned use before
   reporting it. Also note **data clumps**: repeated parameter groups or
   whitespace-separated variable clusters that point to a missing abstraction.
6. Inspect **magic number or literal**, **global or mutable shared state**
   (globals, module/static caches, singletons, setters, exposed mutable
   collections, and control-flow state), **misleading or stale comment** or a
   comment used as deodorant (names should explain what, comments should
   explain why), and **mysterious name** in context. Check whether state can be
   made local, read-only/immutable, or passed as a value; note construction
   separate from assignment, unnecessary out-parameters, and avoidable repeated
   mutation where a computed value or immutable replacement would clarify
   intent.
7. Examine **misuse-prone API** and **improper localization of literals**
   against real callers and requirements. Check whether the interface makes
   correct use easy and incorrect use difficult, including hidden call order,
   ambiguous flags/argument order, implicit conversions, and resource ownership
   expectations. Inspect language-specific implementation idioms against the
   project's language and conventions: for C++-style code, manual resource
   management without RAII/scoped ownership (raw `new`/`delete`),
   lifecycle/Rule-of-Five special-member gaps, missing `const`/`constexpr` or
   casts that discard constness, weak types and implicit/unsafe conversions,
   redundant or pessimizing moves, and non-canonical operators; in other
   languages inspect the analogous ownership, resource-lifetime, mutability,
   typing, and idiom conventions. Record applicability and evidence rather than
   assuming one language's rules apply everywhere.
8. Record available correlated indicators from tooling with tool/version and
   limitations: compiler warnings, linters, static-analysis warnings,
   sanitizers, profilers, duplication detectors, function-length/CCN reports,
   and coverage/mutation results. Missing or ignored diagnostics and absent
   tools are coverage gaps rather than a clean result. Record performance
   concerns as hypotheses until measurement or a profiler supports them. Where
   migration context is visible, distinguish intentional transitional
   compatibility shims or deprecation scaffolding from accidental duplication
   or speculative code.
9. Report observations grouped by module and category with locations, evidence,
   confidence, method, and partial counts. For each category state whether it
   was inspected, not applicable, or unexamined.

Use the same units and methods when comparing revisions; identify moves,
coverage differences, and unknown matches. Smells are candidates for a
separate review, not proof of a defect. Do not modify the system.
