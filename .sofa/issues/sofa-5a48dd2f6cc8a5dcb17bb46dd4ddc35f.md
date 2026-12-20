---
schema: 1
id: sofa-5a48dd2f6cc8a5dcb17bb46dd4ddc35f
title: Force UTF-8 stdin/stdout and NFC before digesting
type: task
created: '2026-12-18T00:34:23Z'
author: sofa
source: null
external_ref: sofa:task:sofa-5a48dd2f6cc8a5dcb17bb46dd4ddc35f
links:
- type: parent-child
  target: sofa-6hb6y7mfqkhnm4wq
- type: blocks
  target: sofa-melksjxgrpdisfck
attachments: []
---

Add `_utf8_streams()`: reconfigure sys.stdin/stdout/stderr with encoding='utf-8', errors='replace' where stream has reconfigure (no-op on StringIO). Call first in main() (project.py:134) before parse_args. Add `_read_stdin()` wrapping sys.stdin.read(); UnicodeDecodeError -> ValueError so existing handler prints actionable text; use at project.py:200. NFC title/description in file_issue before digest (project.py:62-76); `.encode("utf-8")` at project.py:78 and project.py:85. Keep re-digest after store whitespace strip. Do not change --body-file utf-8 read (project.py:198) or report.py text building; stream reconfigure covers report print sites. Add tests/sofa/test_unicode_io.py: subprocess `bin/sofa file` and `report` with PYTHONIOENCODING=cp1252, UTF-8 bytes on stdin; assert exit 0, stored body byte-equal, captured stdout decodes UTF-8. Extend tests/sofa/test_project_file.py for non-ASCII digest.
