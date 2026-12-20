---
schema: 1
key: build-and-check-commands
created: '2026-12-13T00:00:00Z'
expires: null
status: active
source: []
links:
- conventions
- inventory
supersedes: []
---

The three commands that must stay green before a merge. The authority is
conventions.md:21-22 (its Checks block); the enforced rule is the tool config
(pyproject.toml + config/process/process.sofa.yaml project_checks.sofa).

  Lint              ruff check .
  Types             mypy src/sofa src/ottoman src/diwan
  Tests             PYTHONPATH=src python -m unittest discover -s tests -t . -p "test_*.py"

Run all three from the repository root, with no narrowed path and no narrower
glob: a partial run (one file, one package) hides the failure the gate exists to
catch. A diagnostic is a defect - fix it, never silence it with a noqa, a
`type: ignore` or a narrowed config. These commands must stay in step with
conventions.md:21-22: when the enforced config changes, change both, because an
agent reads this note and follows it instead of re-deriving the gate.
