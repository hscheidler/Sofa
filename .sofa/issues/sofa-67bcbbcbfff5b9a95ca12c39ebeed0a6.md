---
schema: 1
id: sofa-67bcbbcbfff5b9a95ca12c39ebeed0a6
title: 'Guard reconcile() master read: name unreadable master, continue scan'
type: task
created: '2026-12-15T12:16:05Z'
author: sofa
source: null
external_ref: sofa:task:sofa-67bcbbcbfff5b9a95ca12c39ebeed0a6
links:
- type: discovered-from
  target: sofa-3myw6zsxzpgq56zp
attachments: []
---

src/ottoman/store.py:417 reconcile() loop head: `front, _ = _split_master(path.read_text(encoding="utf-8"))` unguarded. Raise exits before store.py:427, drift rows lost. Wrap read+parse in try/except (ValueError, OSError); append f"unreadable master: {path.name}"; continue. ValueError covers UnicodeDecodeError and IssueError (model.py:6). Message prefix separates 'unreadable' from 'drifted' — no log or metric needed, reconcile returns the list. Cost: one try per master, no extra IO; read already dominates. Does not cover yaml.YAMLError: see task 2.
