---
schema: 1
id: sofa-2eadbdea2081dbd638407a9ac42fb275
title: Guard non-dict criterion_records container in Delivery.accept
type: task
created: '2026-12-19T23:17:41Z'
author: sofa
source: null
external_ref: sofa:task:sofa-2eadbdea2081dbd638407a9ac42fb275
links:
- type: parent-child
  target: sofa-7cd0b846dd08cd84cd361ba744a63223
attachments: []
---

Add to src/sofa/delivery.py Delivery.accept, right after `records = d.get("criterion_records") or {}`: `need(isinstance(records, Mapping), "criterion records are not a mapping")`. Keep the existing read line byte-identical and the following `records.get("head") == head` / `check_verification(..., records.get("records"))` expression unchanged, so a dict, None or absent field behaves exactly as today and AcceptWiring pin `records = d.get("criterion_records") or {}` still matches inspect.getsource (verified at /source: substring present in whitespace-normalized accept source). Imported Mapping already exists at src/sofa/delivery.py module top. Add one case to tests/sofa/test_delivery_records.py AcceptBehaviour reusing `_accept(exit_code)`: set `criterion_records=["corrupt"]` (truthy non-dict), assert Refused with message naming criterion records, assert not AttributeError. Do not edit existing AcceptWiring/AcceptBehaviour tests; do not touch verify-done branch read `(d.get("criterion_records") or {}).get("records")`, check_verification, criterion_failures or src/sofa/implement.py. Invariants after task: falsy containers still collapse to {} and refuse via existing head-need message; truthy non-dict raises named Refused before .get.
