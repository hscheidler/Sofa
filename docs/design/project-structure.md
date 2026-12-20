# Sofa project structure

Status: **draft for review.** Reorganises the repository: no spaces in names, a clean
engine/tracker/ledger/installer split, grouped configuration, and a doc taxonomy.

## 1. Why

The tree grew organically. Two things hurt now:

- **Spaces in directory names** (`Project Configuration`, `Process Skill Drafts`, `Common
  Activity Blurbs`, `3rd party`) are inconvenient to type and to quote.
- **One flat `sofa/` package** mixes the workflow engine with the ledger and the issue
  store, which are about to become distinct components (the tracker replaces Beads).

We accept a big-bang change: replacing the tracker breaks everything anyway, so the split
and the tracker replacement are done in one pass rather than move-then-rewrite.

## 2. Goals

- No spaces in any path.
- `src/` layout with separable packages: engine, tracker, ledger, installer.
- `tests/` mirroring `src/`.
- Configuration grouped under `config/`, split by kind.
- Docs split into **design** (contains design, kept in sync) and **reference**
  (informed the design but contains none), plus third-party material.
- The installed launcher lives at `<prefix>/bin/sofa`; the repository holds only its
  template (there is no repository `bin/`).

## 3. Final tree

```
Sofa/
├── README.md  pyproject.toml  requirements.txt  .gitignore  .gitattributes
├── src/
│   ├── sofa/          # workflow engine
│   ├── tracker/       # issue tracker: client + service + adapters
│   ├── ledger/        # accounting ledger
│   └── install/       # installer + launcher template (installed to <prefix>/bin/sofa)
├── tests/
│   ├── sofa/  tracker/  ledger/  install/
├── config/
│   ├── process/       # process definitions and vocabularies
│   ├── skills/
│   │   ├── process/  review/  smell/
│   ├── blurbs/        # common activity blurbs
│   ├── workflows/     # installed workflow templates
│   ├── models/        # model defaults
│   ├── gateway/       # LiteLLM catalog
│   └── operator.example.yaml
└── docs/
    ├── design/        # design documents, kept in sync with the code
    ├── reference/     # informed the design; contains no design
    └── 3rd-party/     # external material (security review)
```

## 4. Mapping (current → new)

**Code**

| Current | New |
|---|---|
| `sofa/*.py` except `ledger.py`, `beads.py` (34 files) | `src/sofa/` |
| `sofa/beads.py` | `src/tracker/` |
| `sofa/ledger.py` | `src/ledger/` |
| `install.py` | `src/install/` |
| `bin/sofa` (launcher template) | `src/install/sofa` |
| `tests/*` (61 files) | `tests/{sofa,tracker,ledger,install}/` |

Test split: `tests/install/` ← `test_install.py`; `tests/tracker/` ←
`beads_conformance.py`, `test_beads_metadata.py`, `test_beads_unlink.py`; `tests/ledger/` ←
(no dedicated test today); `tests/sofa/` ← everything else.

**Configuration**

| Current | New |
|---|---|
| `Project Configuration/` (`process.{mvp,sofa}.yaml`, `estimate-bands.yaml`, `priority.yaml`, `risk.yaml`, `severity.yaml`, `README.md`) | `config/process/` |
| `Process Skill Drafts/`, `Review Skill Drafts/`, `Smell Mapping Skill Drafts/` | `config/skills/{process,review,smell}/` |
| `Common Activity Blurbs/` | `config/blurbs/` |
| `examples/` (workflow JSON) | `config/workflows/` |
| `defaults/` (`static.json`, `planner-timing.json`) | `config/models/` |
| `gateway/strata.yaml` | `config/gateway/` |
| `operator.example.yaml` | `config/operator.example.yaml` |

**Docs**

| Current | New |
|---|---|
| `docs/design/issue-tracker-design.md` | (already here) |
| `docs/design/project-structure.md` | (this file) |
| `Requirements.md` | `docs/design/requirements.md` |
| `Process Definition.md` | `docs/design/process-definition.md` |
| `Work Item Schema.md` | `docs/design/work-item-schema.md` |
| `ReadingList.md` | `docs/reference/reading-list.md` |
| `Code Review.md` | `docs/reference/code-review.md` |
| `Code Smells.md` | `docs/reference/code-smells.md` |
| `3rd party/pr-security-review.md` | `docs/3rd-party/pr-security-review.md` |
| `appendix-b-runbook.md` | **delete** |
| `Appendix B Implementation Plan.md` | **delete** |
| `Beads Formula Assessment.md` | **delete** |

Doc taxonomy: a **design** doc contains design and is kept in sync with the
implementation; a **reference** doc informed the design but contains none (keep for now,
revisit later).

## 5. Migration checklist

The `src/{sofa,tracker,ledger}` split is a **package split, not a rename**: modules import
each other relatively, so moving `beads.py`/`ledger.py` into sibling packages rewrites
imports across the codebase.

- **Imports**: `from .beads import …` → `from tracker… import …`; same for `ledger`; update
  consumers in `src/sofa/`.
- **`src/install/`**: the module list (`SOFA_MODULES`), every source directory name it
  reads (`Project Configuration`, `Process Skill Drafts`, `Review Skill Drafts`, `Smell
  Mapping Skill Drafts`, `Common Activity Blurbs`, `examples`, `defaults`, `gateway`), and
  the launcher template path (`bin/sofa` → `src/install/sofa`).
- **`pyproject.toml`**: `[tool.mypy] files = ["sofa"]` and the ruff target become the new
  package roots.
- **Tests**: the conformance runners and guard tests reference repository paths
  (`REPO_ROOT/"Project Configuration"`, `"install.py"`, `"bin"`, …); update them, and move
  tests into the mirrored subdirectories.
- **Launcher**: `src/install/sofa` computes its prefix from `__file__`; keep that working
  through the install step (installed path `<prefix>/bin/sofa`).
- **Delete** the three obsolete docs.

Done is checkable: `python -m unittest discover -s tests`, the ruff and mypy guards, and
`python src/install/install.py --prefix …` (or its new entry point) all pass.

Run the checks from the repository root with the source tree on the path and the default
discovery settings, so a partial run cannot be mistaken for the full suite:
`PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'`,
`python -m ruff check .`, and `python -m mypy src/sofa src/ottoman src/diwan`. The
`-t .` and `-p 'test_*.py'` arguments are the discovery defaults the full-suite check
relies on; narrowing either one runs a partial suite under the same name.

## 6. Notes

- `tests/` (plural) is kept over `test/` to avoid shadowing Python's stdlib `test` package.
- Skill categories are kept as `config/skills/{process,review,smell}` so the grouping is
  not lost by flattening.
- `Code Review.md` and `Code Smells.md` appear already externalised into the `review-*` and
  `map-*-smells` skills; they are reference for now and are the first candidates to migrate
  into `.sofa/memory/` later.
- No migration is offered from the old layout; it breaks once, deliberately.
