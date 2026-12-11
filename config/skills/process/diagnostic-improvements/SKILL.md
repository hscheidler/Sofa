---
name: diagnostic-improvements
description: Turn diagnostic gaps from a defect that did not reproduce, or reproduced only from reporter-supplied information, into Operations tasks that make the next occurrence detectable, reportable, and diagnosable at the customer.
---

# Diagnostic coverage for the next occurrence

A defect could not be diagnosed from what the system produces on its own.
Decide what the code base would have had to emit so that the *next*
occurrence is detectable, reportable, and diagnosable at the customer, and
file that work in the Operations queue. This step files the work; the tasks
make the code change.

1. Read the item's reproduction record: what was tried, the reason kind, the
   recorded diagnostic gaps, the questions left for the reporter, and which
   reporter-supplied artifacts the reproduction needed. A defect that
   reproduced only because the customer sent a log or a dump counts: the
   factory needed information it does not produce itself.
2. Read what the affected paths already emit: error codes and messages,
   assertions, log sites, metrics, crash handlers. A gap that existing
   diagnostics already cover is recorded as a note, not turned into a task.
3. Read the Operations and Refactoring queues and the open items for this
   component before creating anything. Contract assertions and coverage work
   appear in both, so the factory keeps its queue bounded.
4. For each gap choose the mechanism that would have produced the
   information nearest the cause: error detection that fails earlier, error
   reporting whose message carries the facts a reporter needs, logging where
   the state is still meaningful, operational metrics, or an API contract
   assertion. Earliest checkable point beats last visible symptom. Record for
   each proposal: the location, what it would have shown, and the runtime or
   build cost it adds. A check inside the b-tree's hot path is not free;
   state the cost instead of assuming it is negligible.
5. Make each task testable. Its done criterion must be `executable`: a
   fault condition is constructed in a test and the criterion asserts that
   the new diagnostic fires and reports the right facts. A task needs a test
   that can trigger it; an improvement no test can trigger goes to the
   operations inbox as a note with the reason it cannot be verified.
6. Classify with the Project vocabulary block. These tasks have no direct
   customer value: estimate cost band and risk from what the change touches
   and how often the condition occurs, not from customer impact.
7. File bounded numbers of tasks: the configured maximum per item, related
   proposals batched into one task. Link each to the originating defect with
   the store's discovered-from link type and to the component it belongs to.
   Inherit the untrusted label when the gap came from reporter content.
8. Leave the defect's closure to the process: an unreproducible item is
   closed as unsuccessful by its own process.

Report the proposals with mechanism and location, the tasks created with ids
and their done criteria, the existing diagnostics that already covered a gap,
duplicates found with the reason each was not created again, and coverage of
the code you could and could not read.
