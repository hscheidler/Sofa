---
name: identify-duplicates
description: Determine whether a work item duplicates an open or recently closed item; merge its information into the original and close the duplicate with a reason.
---

# Identify duplicate work items

For one work item, decide whether it duplicates an existing item. The only
changes you make are links, comments, and status.

1. Search candidates deterministically first: exact or near-exact error text,
   symbols and file names, stack or crash signatures, and shared labels and
   links. Cover open items and items closed within the configured recent
   window. Record the queries you ran and the size of the searched set.

2. Compare each candidate with the item. A duplicate is the same root problem
   in the same component, where one fix resolves both. Similar symptoms in
   different components, or a shared cause with different required fixes, are
   related or blocking, not duplicates. Choose the link type accordingly.

3. Confirm or reject with evidence. Compare the reported scenario, component,
   and expected behavior of both items. Uncertain cases stay unresolved:
   record the candidate, the evidence for and against, and leave the item
   open: close only when the evidence confirms the duplicate.

4. If confirmed a duplicate:
   - link it to the original as duplicate-of; the original stays open
   - move every distinct detail it holds into the original: reproduction
     steps, environment, version, frequency, attachments, and reporter
     context, each attributed to its source
   - close the duplicate with a one-line reason naming the original
   - for external tracker input, notify the reporter through the adapter;
     for an internal TODO import, record the disposition in the tracker only

5. If not a duplicate, leave the item open and report the candidates checked
   with the reason each was rejected.

Return a structured result: decision (duplicate, not duplicate, unresolved),
original ID, evidence, information merged, link types proposed, and search
coverage with its unknowns. State the search method used so later duplicate
detections are comparable. Merge information only from confirmed duplicates.
