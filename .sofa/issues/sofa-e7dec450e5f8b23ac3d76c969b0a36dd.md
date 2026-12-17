---
schema: 1
id: sofa-e7dec450e5f8b23ac3d76c969b0a36dd
title: Add executed stamp_bytes value test in new file
type: task
created: '2026-12-15T06:57:24Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e7dec450e5f8b23ac3d76c969b0a36dd
links:
- type: parent-child
  target: sofa-ot22qwcs5cnlbj2y
attachments: []
---

Create tests/sofa/test_stamp_bytes_value.py. Import importlib, unittest, json, shutil, tempfile, pathlib; import diwan.encode, sofa.profile.digest, sofa.project_config ledger_path/state_dir, sofa.project_planner.bindings. Resolve module = importlib.import_module('sofa.project_planner'); STAMP_BYTES = getattr(module, 'stamp_bytes', None). Test class 1 (@unittest.skipUnless(STAMP_BYTES is not None, 'stamp_bytes absent at base 3b7a959')): assert STAMP_BYTES('payload') == 'payload'.encode(); STAMP_BYTES('') == b''; STAMP_BYTES('\u00e9') == '\u00e9'.encode() (ensure_ascii path, src/diwan/__init__.py:27). Test class 2: copy fixture from tests/sofa/test_profile_declared.py:42-58 (temp repo, state_dir/operator.json {model,timeout:600}, ledger_path touch, cfg {models:{planner:'operator-selected'}, skills:{}}, template {profile:'mvp', processes:['implement']}); op,_p,_f,versions,stamp,_d,_r = bindings(...); assert stamp == digest(encode([template, op, versions]).encode()) and also equal to digest(STAMP_BYTES(...)) where stamp_bytes present, via skipUnless; assert len(got)==7 and determinism (two calls equal). Test 3: mutate one versions value to another digest; assert stamp_1 != stamp_2. Do not edit src/sofa/project_planner.py, src/sofa/profile.py, src/diwan/__init__.py, or tests/sofa/test_profile_declared.py. Whole unfiltered suite must pass on this revision.
