---
schema: 1
id: sofa-6297005f416aace07bc0c4a2bde3bd0b
title: 'Acceptance: c1'
type: chore
created: '2026-12-14T00:07:35Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-6297005f416aace07bc0c4a2bde3bd0b
links: []
attachments: []
---

{"artifact":"src/ottoman/store.py:59-74","check":"git diff -- src/ottoman/store.py shows stream.flush()+os.fsync(stream.fileno()) before os.replace and a directory fsync after it; `grep -c 'os.fsync' src/ottoman/store.py` >= 2","expected":"ordering temp-fsync -> os.replace -> dir-fsync present in _atomic_write","id":"c1","kind":"executable"}
