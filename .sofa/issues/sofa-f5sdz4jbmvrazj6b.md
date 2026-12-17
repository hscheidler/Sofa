---
schema: 1
id: sofa-f5sdz4jbmvrazj6b
title: 'File a diagnostic item: reproduce install_gateway with EnvBuilder pip bootstrap…'
type: chore
created: '2026-12-15T19:55:07Z'
author: sofa
source: null
external_ref: sofa:review-finding:fb3d0bbf118974b04d09b06ecedc136c8c5fda9188fd7c7d9038cf116ce50451
links:
- type: discovered-from
  target: sofa-20974dc9b9154bd57fc1146880c24bdc
attachments: []
---

Independently found by the review of sofa-20974dc9b9154bd57fc1146880c24bdc (pull request #261) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/install/install.py:146-147 - create-failure clause `except OSError as exc:` around venv.EnvBuilder(with_pip=True).create(target)
scenario: A host installs the gateway; EnvBuilder(with_pip=True).create gets through directory/python setup and the pip bootstrap child exits nonzero (e.g. disk fills while installing bundled pip, mirroring the same ENOSPC family this change fixes for OSError); venv raises subprocess.CalledProcessError instead of OSError.
expected: Per the function's own documented contract (docstring: every failure path - venv create, the import probe, or the pip install - is logged and returns None, so a damaged host never aborts the otherwise offline install), the failure is logged and install_gateway returns None.
observed: The catch admits only OSError; subprocess.CalledProcessError (SubprocessError, not OSError) propagates out of install_gateway, aborting install() with a traceback and leaving the half-built venv on disk with no cleanup - the same partial-venv residue this change removes for the OSError case. This reachability is unchanged by the diff (the rmtree addition sits inside the existing catch and never sees this exception), so it is pre-existing on main and must not hold this pull request.
evidence: Diff context (unchanged lines) shows `try: venv.EnvBuilder(with_pip=True).create(target)` guarded only by `except OSError as exc:`; CPython venv.EnvBuilder._setup_pip runs the bootstrap via subprocess.check_output, whose nonzero child exit raises CalledProcessError. Static reasoning on stdlib semantics plus the diff context; no reproduction executed and install() was not read beyond the diff, so an outer catch in install() cannot be ruled out from supplied evidence.
suggested fix: File a diagnostic item: reproduce install_gateway with EnvBuilder pip bootstrap forced to a nonzero child exit, confirm CalledProcessError escapes, then widen the create catch to `except (OSError, subprocess.SubprocessError)` so bootstrap failures log and return None like every other path - the existing rmtree cleanup inside the catch then also covers that residue.
