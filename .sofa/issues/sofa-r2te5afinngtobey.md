---
schema: 1
id: sofa-r2te5afinngtobey
title: Research prompts lack a repo-relative path map, and multi-command/heredoc shell
  input fails
type: chore
created: '2026-12-15T00:00:57Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-he5s3nig3zwnaxhg
attachments: []
---

# Research prompts lack a repo-relative path map, and multi-command shell/heredoc syntax fails

## Observed

Planning steps lose turns locating files and to tool-syntax friction:

- `ghuzatwh`: "Item's cited paths omit the `src/` prefix; every code fact checked with grep after the miss;
  wanted a repo-relative path index, or state that package `diwan` lives at `src/diwan/`."
- `alrhk470`: "contents of src/sofa/research.py and config/skills not supplied — could not verify CLASSIFIERS
  shape or exact guidance location; wanted source plus config/skills listing."
- `qxu50cfx`: "Multi-command inspect_source strings with `echo ---` plus awk/python heredocs failed twice;
  single-quoted simple chains worked."
- `9npin2xk`: "shell heredoc newline errors cost two retries."
- `zsfk963e`: "shell tool rejected multiline python snippets with heredoc-style quotes; used single-line
  python -c instead."
- `nvo_qhob`: "wanted a project_checks block injected directly in the prompt so build commands need no file read."

## Expected

The research/planning prompt carries the project's repo-relative path map (including package roots such as
`src/sofa`, `src/ottoman`, `src/diwan`), the declared build/check commands, and the location of the skill/config
it may need — so a cited path resolves without guessing. The model-facing `inspect_source`/shell accepts
ordinary multi-command and multiline/heredoc input (or documents and validates the accepted form before it
costs a retry).

## Acceptance

- A research prompt includes a path listing / package-root map and the project's configured check commands.
- A cited `diwan/__init__.py`-style path resolves to its real location from that map.
- `inspect_source` executes a multi-statement or heredoc command without a parse failure, or rejects it with an
  actionable message before sending.
