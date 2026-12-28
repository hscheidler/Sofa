---
schema: 1
id: sofa-0a8aa2d58bcb4ddb1600fbe0cb845f56
title: Bind recovery context explicitly and remove ambient ContextVar
type: task
created: '2026-12-27T05:40:28Z'
author: sofa
source: null
external_ref: sofa:task:sofa-0a8aa2d58bcb4ddb1600fbe0cb845f56
links:
- type: parent-child
  target: sofa-qawd6jgf6jav3fdz
- type: blocks
  target: sofa-d69f2347a2c9155cff62e79e678d9910
attachments: []
---

Recovery.execute constructs OperationContext from event id, task item and pin cursor head, passes context explicitly to worker._advance. Remove ContextVar current_operation set/get/reset from recovery and delivery. Add keyword-only context to Delivery.model, advance, _advance. _advance validates active ledger event and context together: no active event permits explicit None; active event requires matching event and item; absent, orphan, stale or mismatched context refuses before side effects. Delivery.model validates task id and delivery head before gateway health, ledger admission or inference; nested calls receive explicit task/context. Migration keeps pin digest and PROJECT_ACTOR admission assertions unchanged. Add original sensor cases to tests/sofa/test_delivery.py, RecoveryBindingTests and DirectDeliveryTests to tests/sofa/test_delivery_operation_context.py, migrate current_operation usage in tests/sofa/test_recovery.py preserving assertions.
