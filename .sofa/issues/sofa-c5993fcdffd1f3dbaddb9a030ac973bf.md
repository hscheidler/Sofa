---
schema: 1
id: sofa-c5993fcdffd1f3dbaddb9a030ac973bf
title: Allow optional store.commit knobs in project.json schema
type: task
created: '2026-12-13T09:22:43Z'
author: sofa
source: null
external_ref: sofa:task:sofa-c5993fcdffd1f3dbaddb9a030ac973bf
links:
- type: parent-child
  target: sofa-ryb333yz22or23mn
- type: validates
  target: sofa-72e935acc55ce27111a9683af4c46fed
- type: validates
  target: sofa-d9f58dd0e855bdbfe4c246a4079981c2
- type: validates
  target: sofa-864b3668b9a141b2e971a4e284ddffb6
- type: blocks
  target: sofa-ae440a0050c01fd1dd739e6b7dc9b53c
- type: blocks
  target: sofa-4jdail7jawnexatf
attachments: []
---

src/sofa/project_config.py:178-190 selection(): keep strict top-level set but allow optional 'store', i.e. set(cfg) - {'store'} == {'workflow','skills','models'}. Validate cfg['store'] nested shape: only key 'commit'; commit keys only max_files, max_minutes; both ints (reject bool), max_files 1..1000000, max_minutes 1..1440; unknown nested key refused with ValueError. selection() still returns (cfg, source, shared) — preserve callers src/sofa/project_config.py:233, :387, src/sofa/controller.py:568. store_commit.settings(repo) reads .sofa/project.json 'store'.'commit', applies defaults 100/60 when absent, delegates validation to the same bounds (single validator, no duplicate rule). Absent 'store' keeps today's behaviour for every existing project.json (tests/sofa/controller_conformance.py:77 fixture still valid). Extend SettingsTests in tests/sofa/test_store_commit.py: defaults 100/60, override honoured, unknown key refused, non-int refused, out-of-bounds refused. Do not touch tests/sofa/test_project_file.py.
