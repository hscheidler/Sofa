---
schema: 1
id: sofa-omaer24plpef7iga
title: 'File its own work item (not part of this pull request): introduce a NamedTuple…'
type: chore
created: '2026-12-13T21:42:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:53f81e4546499788d4a92e19a0b30181af0fcfc5cb54df779e7acbf6d63c5a9c
links:
- type: discovered-from
  target: sofa-57f67c10b6e2aeb34506ee5243837643
- type: blocks
  target: sofa-pdhlnzdg7iygdhc3
attachments: []
---

Independently found by the review of sofa-57f67c10b6e2aeb34506ee5243837643 (pull request #105) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_planner.py:60 (bindings() return), :64 and :369 ([:5] unpack sites), src/sofa/implement.py:1461 ([:5] unpack site), tests/sofa/test_profile_declared.py BindingsDeclaredResolvedTest (positional 7-name unpack)
scenario: A maintainer reads a bindings() call site, e.g. project_planner.py:64 'op, p, files, versions, stamp = bindings(repo, cfg, template)[:5]', and must open bindings() to learn that the return is a 7-tuple and which five positions the slice keeps; when a future field is added or a same-typed field is reordered among the first five positions, the [:5] slices and positional unpacks misbind names silently, and every arity change touches four sites (three callers plus the guard test).
expected: Call sites bind bindings() fields by name against a self-describing contract (a NamedTuple or equivalent typed record, or a documented return order), so added or reordered fields cannot silently misbind and a reader does not need the function body to know the layout.
observed: On head, bindings() returns an unlabeled 7-tuple with the digest expression inline as the fifth element (project_planner.py:60); the three callers truncate positionally with [:5]; the new guard test unpacks all seven positionally. The positional-tuple design with the inline digest already exists on base 9aa84a4 as a 5-tuple; this change only lengthens it as the task directed, so the design defect is pre-existing and unrelated to this pull request and is filed separately, never part of this pull request.
evidence: Static read of the diff base 9aa84a4..dce2cd5: return at project_planner.py:60, slices at :64 and :369 and implement.py:1461, positional unpack in tests/sofa/test_profile_declared.py; no docstring or type alias names the tuple order; mypy exit 0 over src/sofa shows the current sites are consistent, which bounds this defect to future maintenance, not current behavior.
suggested fix: File its own work item (not part of this pull request): introduce a NamedTuple record for the bindings() return with named fields op, profile, files, versions, stamp, declared, resolved, migrate the four call sites to attribute access or full named unpack, and keep the stamp subexpression digest(encode([template, op, versions]).encode()) byte-identical during that refactor; mypy and the dc-8 guard must stay green.
