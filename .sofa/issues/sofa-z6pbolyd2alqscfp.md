---
schema: 1
id: sofa-z6pbolyd2alqscfp
title: 'File a small separate item: extract a module helper (for example…'
type: chore
created: '2026-12-14T01:14:10Z'
author: sofa
source: null
external_ref: sofa:review-finding:c62def4b8d34d1327869cefc3d7f2207b64faec6367399341fcb4a1f9a6ea400
links:
- type: discovered-from
  target: sofa-9b3a28c821dafdbade2c4e1dcb58662d
attachments: []
---

Independently found by the review of sofa-9b3a28c821dafdbade2c4e1dcb58662d (pull request #117) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/project.py:182-183, :184-188 (chained import-chufu-todo), :190-191, :200-201, :211-212, :228-229
scenario: A maintainer changes the shared project-argument default or help wording and must locate and edit six hand-copied two-line blocks; the import-chufu-todo site is a chained add_parser().add_argument() expression and the odd one out among the named subparsers.
expected: One declaration of the shared shape (a helper or a shared help-text constant) so a wording or default change is a single edit and the six sites cannot fork silently.
observed: Head leaves six near-identical add_argument blocks sharing the literal 'the project root (default: the current directory)'; the change unifies their shape - a readability improvement - but grows the copy count from three (file, report, dashboard) to six.
evidence: Diff context shows the identical block pre-existing at :190-191 (file), :200-201 (report) and :211-212 (dashboard); the diff adds :182-183, :184-188 (chained) and :228-229; tests/sofa/test_project_optional_arg.py (SharedDefaultTests, C5) exists to pin the copies against drift, which itself evidences the drift risk.
suggested fix: File a small separate item: extract a module helper (for example _add_project_argument(parser) or a shared help-text constant) and bind the import-chufu-todo parser to a name instead of chaining; keep the C5 pin so the extraction cannot change parsed values.
