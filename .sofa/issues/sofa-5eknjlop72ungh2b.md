---
schema: 1
id: sofa-5eknjlop72ungh2b
title: Add a scope-check-specific skill so the step stops running classify-work-items
type: chore
created: '2026-12-13T09:49:52Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Add a scope-check-specific skill so the step stops running classify-work-items

The `scope-check` step runs the full classification skill but only asks for `in_scope`, so most of the prompt is
unused.

Retro evidence: "A scope-check-specific skill; this step runs classify-work-items and asks only for in_scope, so
its classification sections are unused."

Fix: give `scope-check` its own skill that asks only for the in/out-of-scope decision and the reason. Acceptance:
the scope-check prompt contains no classification sections.
