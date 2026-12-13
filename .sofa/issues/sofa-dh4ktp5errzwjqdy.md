---
schema: 1
id: sofa-dh4ktp5errzwjqdy
title: Size the ledger from the operator budget binding at sofa init
type: chore
created: '2026-12-12T12:01:35Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

sofa init creates the project ledger with a hardcoded pool: project_config.py:431 Ledger.create(db, 1, 1). The operator records a real budget binding in operator.json (soft_limit_usd / hard_limit_usd, here 20/20), but init ignores it, so a freshly initialised project admits work against a $1 pool (only zero-cost static routes) until someone edits the ledger. Sizing the pool from the operator budget binding at init is required for a fresh self-hosted project to run without manual repair. Cover install/init with a test that a fresh database carries the configured soft and hard limits.
