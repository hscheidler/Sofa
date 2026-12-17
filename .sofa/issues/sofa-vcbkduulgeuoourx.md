---
schema: 1
id: sofa-vcbkduulgeuoourx
title: 'Resolve in sofa-a7zvgqni6lm7bo32: add a bounded timeout (and if needed an…'
type: chore
created: '2026-12-15T17:04:52Z'
author: sofa
source: null
external_ref: sofa:review-finding:ad9b641497369386e7a07f4e07a02eb9edb8dbb83599d070d7fad58ef4047ecb
links:
- type: discovered-from
  target: sofa-f3deb4108756fe85e52bd371f5fb78f6
- type: duplicates
  target: sofa-a7zvgqni6lm7bo32
attachments: []
---

Independently found by the review of sofa-f3deb4108756fe85e52bd371f5fb78f6 (pull request #244) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/install/install.py:148-155 (head; base ~141-142), probe subprocess.run inside install_gateway
scenario: A host has a gateway venv whose bin/python exists but stalls at startup or floods output when asked to import litellm.proxy.proxy_server; the operator runs sofa install --gateway.
expected: The probe subprocess is bounded in time and captured output so a stalled or runaway interpreter cannot hang the install.
observed: subprocess.run([...], capture_output=True) carries no timeout and no output bound; a hung child blocks install() indefinitely while holding the capture pipes. The change wraps the call in except OSError but leaves the argument list unchanged, as the task requires.
evidence: Diff shows only try/except OSError added around the existing call; verifier confirms no timeout added; task text assigns timeout ownership to sofa-a7zvgqni6lm7bo32; guard C5 pins the argv but no bound.
suggested fix: Resolve in sofa-a7zvgqni6lm7bo32: add a bounded timeout (and if needed an output bound) to the probe call there. Deliberately not fixed in this change — the task forbids touching the timeout here.
