---
schema: 1
key: schema-ottoman
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- component-store
supersedes: []
---

The ottoman store on disk, under .sofa/.

issues/<id>.md        master (stable): YAML front matter {schema, id, title, type, created, author, source,
                      external_ref, links, attachments} + the Markdown body.
issues/<id>.state.json operational state: {schema, id, rev, status (open|in_progress|closed), assignee,
                      lease {actor, token, expires}, priority, labels, updated, closed, metadata, ...}.
                      metadata.sofa is the workflow's own block (source{path,revision,entry_sha256},
                      schema_version, work_class, disposition, assessment, design, done_criteria, plan,
                      planned_tasks, reproduction, next_step, step_runs, last_step_run, delivery, ...).
                      A close records its reason once, on the close event: closed {at, reason}, read by the
                      workflow as the flat close_reason (the field docs/design/work-item-schema.md:16 names).
                      It is never repeated in metadata.
memory/<key>.md       a memory note: front matter {schema, key, created, expires, status, source, links,
                      supersedes} + the note text. links name peer keys, so the notes form a walkable graph.
history/<id>.jsonl    the append-only event log.
attachments/<sha>     content-addressed attachments. tracker.json holds the id prefix. Ids are sofa-<base32>.
