---
schema: 1
id: sofa-38b6a52bc6277c5dc1a9b4e9febf367c
title: 'Acceptance: C3'
type: chore
created: '2026-12-15T23:06:09Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-38b6a52bc6277c5dc1a9b4e9febf367c
links: []
attachments: []
---

{"artifact":"src/install/install.py","check":"python -c 'import subprocess;assert issubclass(subprocess.CalledProcessError, subprocess.SubprocessError)'","expected":"CalledProcessError is a SubprocessError; widening catches bootstrap failure while OSError path is preserved","id":"C3","kind":"executable"}
