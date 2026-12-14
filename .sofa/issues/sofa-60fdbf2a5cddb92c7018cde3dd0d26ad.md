---
schema: 1
id: sofa-60fdbf2a5cddb92c7018cde3dd0d26ad
title: 'Acceptance: C0-repro'
type: chore
created: '2026-12-13T14:15:51Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-60fdbf2a5cddb92c7018cde3dd0d26ad
links: []
attachments: []
---

{"artifact":"src/sofa/project.py:223 (manual reproduction sensor; no prior failing test exists)","check":"In a Git root, run `PYTHONPATH=src python3 -m sofa.project status` with no project argument (the original reproduction); pre-change this exits 2 with argparse `the following arguments are required: project` from `src/sofa/project.py:223`.","expected":"After the change the command never reports `required: project`; omission reaches dispatch and behaves as `status .`.","id":"C0-repro","kind":"executable"}
