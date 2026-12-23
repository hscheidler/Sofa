---
schema: 1
id: sofa-44c7aeef1fb8dc0dfb5f6d0da39b62fe
title: Add ref_written marker txn and replay branches in Delivery.accept
type: task
created: '2026-12-22T23:27:47Z'
author: sofa
source: null
external_ref: sofa:task:sofa-44c7aeef1fb8dc0dfb5f6d0da39b62fe
links:
- type: parent-child
  target: sofa-2anmvpmxlwralm43
- type: blocks
  target: sofa-syatfwooxry5xrk3
attachments: []
---

Edit src/sofa/delivery.py Delivery.accept. Keep txn1 'INSERT ... "prepared"' and CAS need(git rev-parse REF)==base when no row. Add txn2 before ref touch: "UPDATE deliveries SET state='ref_written' WHERE item=? AND state='prepared'". Keep txn3 guarded update-ref then "UPDATE ... state='accepted'". Replay branch on existing row: 'accepted' return; 'ref_written' -> ref==base do guarded update-ref, ref==head skip ref, else Refused('half-committed acceptance: ' + item/base/head); 'prepared' keeps current path (legacy prepared+ref==head completes). Signature, None return, existing refusal strings unchanged. New fault-injection module tests/sofa/test_delivery_accept_crash.py class AcceptCrashReplay, patch sofa.delivery.git so update-ref raises CalledProcessError; assert distinguishable crash point and replay completion.
