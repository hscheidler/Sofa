---
schema: 1
id: sofa-lvwq2jyy44bscfqy
title: 'File a follow-up item: serialize machine-level venv create/repair (e.g. a
  lock…'
type: chore
created: '2026-12-15T17:05:10Z'
author: sofa
source: null
external_ref: sofa:review-finding:cfd90c9604a7b4ad4e52e1f7abb327f09cf3cda858dd50ab3ed4d67323d4ba9f
links:
- type: discovered-from
  target: sofa-f3deb4108756fe85e52bd371f5fb78f6
- type: blocks
  target: sofa-wmvzf7ppvneq54xh
attachments: []
---

Independently found by the review of sofa-f3deb4108756fe85e52bd371f5fb78f6 (pull request #244) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/install/install.py install_gateway (head ~131-158): is_file() check, venv create, probe and pip repair against prefix/lib/sofa/venvs/gateway
scenario: Two sofa installs run concurrently on one host against the same prefix; both see bin/python missing, or one probes/pip-repairs while the other creates or uses the venv.
expected: Creation and repair of the shared machine-level venv are serialized (or concurrent installs of one prefix are documented unsupported) so runs cannot interleave create/probe/pip on the same target.
observed: No lock or atomic claim guards EnvBuilder.create, the probe or the pip repair; a concurrent run can observe or produce a partial venv. This change neither introduces nor worsens the race — its except OSError narrows one TOCTOU window (vanished interpreter now degrades instead of aborting install()).
evidence: Docstring itself calls the venv shared machine-level; diff and cited code show no locking on any path; suite 1007/1007 shows no observed interference under the single-installer test conditions.
suggested fix: File a follow-up item: serialize machine-level venv create/repair (e.g. a lock file beside target) or document single-installer usage; optionally have the venv-create failure path clean a partial target per the operator guidance the code already logs.
