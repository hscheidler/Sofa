---
name: review-api-consumer-fit
description: Review an existing or changed API from real consumers' perspective for usability, task fit, and recurring usage friction.
---

# Review API consumer fit

Review a specified API and a representative set of its actual consumers.
Focus on whether consumers can accomplish their tasks; leave deep contract
evolution and security analysis to their dedicated perspectives.
For a change review, compare base and head for affected consumer tasks and
trace callers beyond the diff; distinguish introduced or exposed problems
from pre-existing or unverified issues.

1. Identify important consumer tasks and known consumers, including unusual
   cases. Record external or otherwise inaccessible consumers as a limitation.
2. Trace representative call sites and compare their access patterns with
   the API: repeated call sequences, excessive round trips, discarded data,
   conversions, boilerplate, workarounds, and undocumented assumptions.
3. Attempt a realistic task from the consumer's viewpoint using the available
   interface and documentation. Assess discovery, predictability, names,
   domain vocabulary, readability, and useful defaults.
4. Check whether common tasks are easy and legitimate complex tasks remain
   possible. Identify repeated mistakes or unused features as leads, not
   proof; observation of actual developers, if available, is stronger
   evidence of usability than guessing from code.

Prioritize by consumer impact and likelihood; record `unknown` when the evidence is silent.
Report each material finding with consumer task, expected and observed
behavior, precise evidence, consequence, confidence, and a fix or next
investigation. End with consumers and tasks sampled, selection limits, and
unreviewed or unavailable evidence. Do not edit the system unless requested.
