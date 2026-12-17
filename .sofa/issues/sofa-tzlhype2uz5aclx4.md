---
schema: 1
id: sofa-tzlhype2uz5aclx4
title: 'File a separate work item: in install_gateway, when the venv interpreter cannot…'
type: chore
created: '2026-12-15T19:54:46Z'
author: sofa
source: null
external_ref: sofa:review-finding:5b73a7f5f55d501c9ff67091a5c7d1722ee43db20db88a855f06a7afeb63daeb
links:
- type: discovered-from
  target: sofa-20974dc9b9154bd57fc1146880c24bdc
attachments: []
---

Independently found by the review of sofa-20974dc9b9154bd57fc1146880c24bdc (pull request #261) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/install/install.py:143 (creation guard) and the import-probe degrade path; cleanup added only in the create-failure catch at :147-151
scenario: A host already carrying a partial gateway venv left by a pre-fix create failure, with bin/python present but unrunnable (e.g. ENOSPC partway through ensurepip): every subsequent install_gateway run skips creation because the guard sees bin/python, the probe cannot execute the interpreter and degrades to None, so the gateway never installs until the venv directory is deleted by hand. The cleanup added here runs only in the create-failure catch, so damage created before this fix persists.
expected: The installer should self-heal such a state: when the venv interpreter cannot be executed or the venv is unusable, remove the target venv so the next run recreates it, mirroring the new create-failure cleanup.
observed: The guard skips creation whenever bin/python exists; a non-executable or vanished interpreter only logs and returns None (pinned by the existing degrade tests); no path removes a pre-existing non-repairable partial venv.
evidence: Guard `if not python.is_file():` at src/install/install.py:143; probe degrade pinned by tests.install.test_gateway_probe_degrade.GatewayProbeOSErrorDegrades.test_non_executable_venv_python_returns_none and test_vanished_interpreter_returns_none in the head inventory; new shutil.rmtree sits only inside the create-failure catch (C7 placement guard green, duplication mutant killed). Static code reading; no field occurrence measured.
suggested fix: File a separate work item: in install_gateway, when the venv interpreter cannot be executed (probe degrade on an existing partial venv), remove the target venv so the next run recreates it instead of degrading forever; keep the log-and-return-None contract.
