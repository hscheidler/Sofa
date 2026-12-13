---
schema: 1
id: sofa-6hb6y7mfqkhnm4wq
title: Support Unicode in issues and memories
type: enhancement
created: '2026-12-12T21:25:15Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Issue and memory text is operator- and model-authored, so it can carry any script: café, Müller, 日本語, —, →, §. The store already persists it as UTF-8 (`src/ottoman/store.py` writes every master and memory with `encoding="utf-8"` and `_dump_master` uses `allow_unicode=True`), so a create → get → list round-trip of a non-ASCII title, body or memory note is lossless.

The gap is the paths that still use the platform default encoding. On this host `sys.stdout.encoding` and `sys.stdin.encoding` are `cp1252`: `sofa file` reads the body from stdin with `sys.stdin.read()` (`src/sofa/project.py`), so a UTF-8 non-ASCII body is mangled or raises, and anything that prints a title or a note to stdout raises `UnicodeEncodeError`.

Make the encoding explicit at every read and write, and keep one normalization so equal text compares equal:

- read stdin, `--body-file` and `--description` as UTF-8;
- write stdout/stderr (and the report/JSON) as UTF-8;
- normalize issue title/body and memory text to NFC on write and on comparison;
- keep a memory key filesystem-safe (`memory/<key>.md`).

Acceptance: a title, body and memory note containing non-ASCII (café — 日本語 → §) round-trip byte-for-byte through create → get → list and memory put → get; `sofa file` with a non-ASCII body on stdin produces the same issue on a console whose default encoding is not UTF-8; a test pins the round-trip.
