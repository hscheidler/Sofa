---
schema: 1
id: sofa-708604808b8bfa4acf5c1eb9cb95da2a
title: 'Acceptance: C1'
type: chore
created: '2026-12-15T02:23:27Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-708604808b8bfa4acf5c1eb9cb95da2a
links: []
attachments: []
---

{"artifact":"tests/sofa/test_research.py","check":"Add InspectResourceLimitGuard::test_prlimit_block_is_pinned. Patch sofa.research.sandbox_command -> lambda source=None, **kw: ['/sentinel/sandbox']; patch sofa.research.subprocess.run with recorder writing b'ok\\n', returns Mock(returncode=0). Call research.inspect(Path('fixture'), {'name':'inspect_source','arguments':json.dumps({'command':'echo hi','then_answer':False})}, time.monotonic()+10). Assert argv[:7] == ['/sentinel/sandbox','/usr/bin/prlimit','--as=536870912','--cpu=5','--nofile=64','--nproc=256',f'--fsize={research.CAP+1}'].","expected":"Order-sensitive equality on the 7-element prefix. Dropped, weakened, reordered or extra limit fails. Green at base. Source: src/sofa/research.py:305-306, CAP at src/sofa/research.py:23.","id":"C1","kind":"executable"}
