---
schema: 1
id: sofa-a9a73a439b7ce11ebcd2c97bcc87065d
title: 'Acceptance: c2-skill-caveat'
type: chore
created: '2026-12-15T17:31:27Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a9a73a439b7ce11ebcd2c97bcc87065d
links: []
attachments: []
---

{"artifact":"config/skills/process/define-done/SKILL.md:49-56","check":"PYTHONPATH=src python -c \"from pathlib import Path; t=' '.join(Path('config/skills/process/define-done/SKILL.md').read_text().split()); assert 'revision' in t and ('candidate tree' in t or 'not yet executed' in t)\"","expected":"exit 0: SKILL.md step 4 tells an author a sha pin records intent and the check runs against the candidate tree until execution is wired","id":"c2-skill-caveat","kind":"executable"}
