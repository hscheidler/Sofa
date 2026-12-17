---
schema: 1
key: conventions
created: '2026-12-12T21:30:00Z'
expires: null
status: active
source: []
links:
- project
- process
- inventory
- build-and-check-commands
supersedes: []
---

How code and tests in this repository are written. Agent-facing index; the enforced rule is the tool config
(pyproject.toml + config/process/process.sofa.yaml project_checks.sofa), which is the authority.

  Layout            src/{sofa,ottoman,diwan,install}; tests/ mirror it; no spaces in any path; config grouped
                    by kind under config/{process,skills,blurbs,workflows,models,gateway}
  Checks            ruff check . ; mypy src/sofa src/ottoman src/diwan ; PYTHONPATH=src python -m unittest
                    discover -s tests -t . -p "test_*.py"   (the three must stay green before a merge)
  Imports           relative within a package; no cross-package shortcuts
  Validation        need(cond, "reason") / Refused for a refusal a caller can act on; a bad input is named,
                    never a bare exception
  Store seam        src/sofa/storage.py _shape presents ottoman records in the shape the workflow reads
  Docstrings        say why, not what; a comment explains the non-obvious and the failure it prevents
  Tests             unittest; a guard test is red before the change and green after; never edit a protected
                    acceptance test (the runner judges integrity from the diff)
  Commits           one logical change; the body explains the defect fixed, not the mechanics
