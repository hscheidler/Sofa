---
schema: 1
id: sofa-25a30aea3fabce6a174a31c4f7d56a53
title: 'Acceptance: C1-probe-permission-degrades'
type: chore
created: '2026-12-15T11:35:12Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-25a30aea3fabce6a174a31c4f7d56a53
links: []
attachments: []
---

{"artifact":"tests/install/test_gateway_probe_degrade.py","check":"PYTHONPATH=src python -m unittest tests.install.test_gateway_probe_degrade.GatewayProbeOSErrorDegrades.test_non_executable_venv_python_returns_none","expected":"install_gateway returns None on PermissionError from probe; test goes red before change","id":"C1-probe-permission-degrades","kind":"executable"}
