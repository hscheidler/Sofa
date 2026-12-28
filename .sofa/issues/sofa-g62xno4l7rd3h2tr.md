---
schema: 1
id: sofa-g62xno4l7rd3h2tr
title: Report crashes with a raw SQLite traceback when TMPDIR is out of inodes or
  temp files cannot open
type: chore
created: '2026-12-27T22:51:17Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Observed during the 2026-12-27 outage: `/fast` tmpfs exhausted its inode table (3,076,365 / 3,076,365 inodes used), largely from leaked test temp directories. With `TMPDIR=/fast`, `sofa report /workspaces/Sofa` crashed with a raw SQLite traceback instead of reporting the environment failure clearly.

Traceback:
```
  File ".../sofa/report.py", line 745, in build
    ledger = _relabel_cost(_ledger(ledger_path), _upstream_providers())
  File ".../sofa/report.py", line 312, in _ledger
    for r in db.execute("SELECT json_extract(route,'$.provider'), json_extract(route,'$.model'),"
                        " COUNT(*), SUM(input+output), SUM(cost) FROM requests GROUP BY 1,2"
                        " ORDER BY 5 DESC")]
sqlite3.OperationalError: unable to open database file
```

The read-only ledger connection itself opens successfully and simple reads such as `SELECT COUNT(*) FROM requests` work. The failure happens when SQLite needs a temporary file for the `GROUP BY` / `ORDER BY` aggregate and cannot create it in the exhausted TMPDIR. Running with `TMPDIR=/tmp` succeeds.

Expected behavior: `sofa report` should handle this error gracefully. It should surface a clear operator-facing diagnostic naming the SQLite / temporary-directory failure and what to check (disk space/inodes or `TMPDIR`), or degrade the ledger section with a visible error similar to the dashboard's unreadable-ledger path, instead of terminating with an uncaught traceback.

Reproduction: run `TMPDIR=/fast sofa report /workspaces/Sofa` when `/fast` has no free inodes or SQLite cannot create its temporary files.
