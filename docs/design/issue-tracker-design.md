# Sofa issue tracker: a git-native backlog behind an adapter service

Status: **draft for review.** This replaces Beads (a Dolt database) as the store for
Sofa's backlog and project memory.

## 1. Why

Sofa's backlog and memory live in Beads, a Dolt database. Two things are wrong with that:

1. **It cannot be versioned with the project.** A Dolt store is a nested
   version-control database; it cannot be committed to git. The backlog *is* a change
   to the project, and project memory even more so — both should be protected by git.
2. **It has no replication.** The store existed only on one disk. When it was lost, the
   Codeberg forge still held 10 open pull requests whose beads were gone, and the
   dependency graph and parents could not be reconstructed.

The backlog must travel with the project (git), survive loss, and be readable and
editable by agents. Git must be a first-class part of it. The service that fronts it must
be backend-agnostic, so a project can later use Jira, Sentry or anything else by dropping
in an adapter.

## 2. Goals and non-goals

**Goals**

- The issue store is plain text, tracked by git.
- One **workflow-agnostic** API for Sofa over pluggable **adapters**. We build only the
  git-plain-files adapter; Jira/Sentry/... are future adapters.
- The service has **attributes, labels and one opaque metadata JSON blob** — no workflow
  knowledge. The Sofa layer interprets them to model the workflow.
- Durability: operational state survives crashes and is recoverable.
- Several Sofa runners (same project on different platforms) can point at one tracker
  and stay consistent.
- Project memory is a graph of linked text notes.

**Non-goals**

- The ledger (accounting) stays SQLite, unchanged.
- No backwards compatibility with the Beads store (§10).
- Cross-project hand-off (Chufu → Sofa) is **deferred**; not designed here (§10).
- No rich query language; the open set is small (100s).

## 3. Architecture

```
Sofa layer  (workflows: interprets attributes, labels, metadata)
     │  generic API
Tracker service  ── core: ids, leases, cache, history, reconcile
     │  adapter interface
Adapters:  git-plain-files  (built)   │   jira   │   sentry   │   …
```

- **Sofa layer** — owns every workflow meaning.
- **Tracker API** — the generic, workflow-agnostic surface. This is what
  `sofa/beads.py` becomes.
- **Core** — backend-independent behaviour: id delegation, leases, the open-set cache,
  history, reconciliation.
- **Adapters** — map core operations onto a backend. Only **git-plain-files** is built.
  A Jira adapter maps the same operations onto Jira (which owns its own ids and
  concurrency); the API Sofa sees does not change.

Transport is a local service (loopback HTTP + a CLI) so runners and humans share one
writer. A **tracker** is one namespace (one project's backlog); the service may host
several.

## 4. Data model and schema evolution

An issue is a record with:

| Part | Meaning | Owner |
|---|---|---|
| `id` | opaque unique handle | the adapter (§7) |
| **attributes** | named typed fields (e.g. `status`, `assignee`, `priority`, `type`) | shape by schema, values by Sofa |
| **labels** | free-form strings (queues, cursors, flags) | Sofa |
| **metadata** | one opaque JSON blob | Sofa |
| **links** | typed edges to other issues | Sofa writes, service stores |
| **history** | append-only change log | the service |

The service never interprets `metadata`, never defines a label's meaning, and never knows
what a "step" is.

**Schema, and how it evolves.** The tracker declares its schema in `.sofa/tracker.json`:
attribute definitions (name, type, value range, required), and link-type definitions
(name, allowed endpoints, cardinality). Evolution is deliberately boring:

- **Add an attribute / link type** — always safe; old records simply lack it.
- **Change a value range** (e.g. `priority`) — a constraint change, not a data change.
  Validation is **soft by default**: an out-of-range value is flagged, never dropped or
  rewritten. (Strict mode can reject new writes.)
- **Remove an attribute / link type** — mark it deprecated; existing values are retained
  and still round-trip. Nothing is deleted from history.
- **Unknown attributes and link types are preserved**, so a newer client and an older
  service (or the Jira adapter) never lose data.

**Metadata: append versus update.** The service must combine metadata from more than one
source (a read-modify-write by a worker, a reconcile against a file, an operator edit)
without losing appends. The rule is one place:

- Objects merge recursively.
- **Arrays union** (append semantics, de-duplicated by element identity) — this is what
  makes `step_runs` accum ulative rather than last-writer-wins.
- Scalars overwrite, newest `rev` wins.
- `null` removes a key (JSON-merge-patch style).

Clients may send a full replacement or a merge patch; both go through this rule, so the
service always knows which of two edits is an append and which is an update.

## 5. Storage layout and the two schemas

### 5.1 Layout

Everything lives in a dot-folder; it is service-written, not hand-authored (though the
master `.md` is diffable if a human wants to look).

```
<project>/.sofa/
  project.json                 # existing project configuration
  tracker.json                 # tracker identity + schema + settings
  issues/<id>.md               # Stammdaten (master data)          — tracked
  issues/<id>.state.json       # Bewegungsdaten snapshot           — tracked, refreshed at commit
  memory/<key>.md              # project memory note               — tracked
  attachments/<sha256>.<ext>   # binary attachments                — tracked (large → LFS/external)
```

Master data is stable, so it is the diff-friendly record. Operational data changes on
every step, so it is snapshotted rather than written live (§6).

### 5.2 Stammdaten — `<id>.md`

```yaml
schema: 1
id: sofa-9c1f7a3e5b2d4806
title: "sofa init installs the toolchain into --prefix"
type: chore
created: 2026-12-11T08:00:00Z
author: hscheidler
source: { tracker: chufu, id: chufu-4a55, revision: 6ce7091, path: TODO.md }
external_ref: null            # e.g. "codeberg:#57"
links:
  - {type: depends-on, target: sofa-1b22}
  - {type: discovered-from, target: chufu-4a55}
attachments:
  - {name: crash.log, sha256: 5f2a…, size: 40213}
---

The issue body, Markdown. Stable content only.
```

### 5.3 Bewegungsdaten — `<id>.state.json`

```json
{
  "schema": 1,
  "id": "sofa-9c1f7a3e5b2d4806",
  "rev": 42,
  "status": "open",
  "assignee": null,
  "lease": null,
  "priority": 2,
  "labels": ["sofa:q-internal-issues", "sofa:next-separate-defects"],
  "updated": "2026-12-11T08:05:00Z",
  "closed": null,
  "metadata": { "sofa": { "…": "opaque" } }
}
```

`rev` rises per accepted change. `lease` is the active claim (§8). `tracker.json` carries
the schema and settings; `memory/<key>.md` carries a memory note:

```yaml
schema: 1
key: chufu-architecture
created: 2026-12-05T…
expires: null                 # optional; see 5.5
status: active                # active | superseded | archived
source: [sofa-1b22]
links: [chufu-build, ledger-theory]
supersedes: []
---
Free text. Links are the graph edges; no formatting language.
```

### 5.4 Attachments

A defect needs a screenshot, a logfile or a crashdump. Attachments are binary, and binary
belongs in git only when it rarely changes and is not merged — which holds here.

- Stored **content-addressed**: `attachments/<sha256>.<ext>`, referenced from the issue's
  `attachments` list, so duplicates collapse and the reference is verifiable.
- The service moves bytes and returns a handle; it never interprets the content.
- **All attachment files go through git-LFS** — they are immutable, which suits
  content-addressing, and no second system is introduced. The API stays `attach/get/list`.

### 5.5 Do memories expire?

Optionally, yes. A memory note may carry `expires` (a timestamp) and a `status`. Expired
notes are **excluded from default recall but retained in git and history** — never
deleted. A note is superseded by linking `supersedes` to it rather than editing it, so the
graph keeps its provenance. Facts that should not decay leave `expires` null.

## 6. Durability, snapshots and reconciliation

Operational state is high-churn and must survive crashes; it must not need a hook or a
wrapper; and it must be reconstructible from the text files.

- **SQLite (live)** holds the operational working set, the open-set cache and history.
- **Files (durable)** hold master data always, and an operational **snapshot** on a cadence.

**There is no git hook to rely on.** No hook runs "no matter what calls git": `pre-commit`
fires only for clients that run hooks, libgit2/JGit-based GUIs bypass it, `--no-verify`
skips it, and hooks are neither installed nor versioned by default. So snapshots are not
tied to commits, and not to a wrapper or an instruction in a README.

**The service owns the tracker's git, in its own working tree.** Writing tracked files
straight into the project's main checkout is not viable: it leaves the tree dirty, and that
concretely breaks Sofa's own `git merge --ff-only origin/main`
(`promote.refresh_main()`). So the tracker lives in a working tree the service owns — a
dedicated branch (`sofa/tracker`) checked out in its own worktree, or a companion repo —
and the service is its **sole writer**: it writes snapshots there on a **configurable
cadence** and commits and pushes them itself, independent of what anyone else does with
git. The project's main checkout stays clean. "Versioned with the project" means the same
repository and remote.

- **A snapshot is an update in place** to each touched `<id>.state.json` — same path, one
  file per issue, a git *modification*, not a new entity.
- **Cadence** (interval and/or change count) is the knob: it trades work-lost-on-a-disk-
  failure against write/push overhead. The service commits after writing, so history
  advances even if no human ever commits.
- **Recovery**: rebuild SQLite from the last pushed snapshot; only changes since the last
  snapshot are lost.

**Foreign writes.** The files are plain text and accessible, so a human *can* edit them,
and we cannot prevent it — we only discourage it. The service records the **content hash
(git blob id) of every file it reads or writes**, and compares the on-disk hash before it
touches a file. A mismatch means the file changed under its feet — a hand edit, or another
clone's push — and triggers reconcile instead of a blind overwrite.

**Reconciliation.** git and SQLite can drift (the service was down; another environment
pushed; a human edited the tree). `reconcile` compares, per issue, file `rev` with SQLite
`rev`:

| Situation | Action |
|---|---|
| file `rev` > SQLite `rev` | load the file |
| SQLite `rev` > file `rev` | refresh the snapshot |
| both moved | field-level merge: master data takes the file, operational conflicts flagged, never silently dropped; `metadata` merges by §4 |
| present on one side only | create the missing side (or tombstone) |

Reconcile runs at startup, before snapshotting, and on demand.

## 7. Identity and ids

- **Ids come from the adapter.** The core calls `adapter.new_id()`; the adapter uses its
  own backend (a counter, a UUID, Jira's key). **Sofa treats ids as opaque strings and
  never parses them.**
- The git-plain-files adapter generates a **readable prefix + opaque suffix**
  (`sofa-<base32 random>`), unpredictable rather than sequential, collision-checked
  against the cache and the tree. No counter is required.
- The forge mapping uses the id verbatim: branch `sofa/task-<id>`, PR body
  `` Work item `<id>` ``.

## 8. Concurrency, leases and lost updates

**Claiming needs no compare-and-swap.** With one writer and SQLite transactions, a claim
is a single transaction: pick a ready issue, set `assignee` and `lease`, commit. No CAS.

**Lost updates are handled where they occur, not everywhere.**

- `metadata` merges by §4, so two appends do not clobber each other.
- Where the workflow needs it, an update carries **guard predicates** (`if_status`,
  `if_assignee`) — the existing conditional-update idea. This is your "sanity check before
  write"; it is the primary tool.
- A full optimistic check (`If-Match: rev`) is *available* but not required.

**A claim is a lease.** `claim` sets `lease = {actor, token, expires}`; the worker
`heartbeat`s to extend it; `release`/`complete` ends it. A lease past `expires` is
reclaimed by a reaper, so **an issue that is never released cannot be stranded** — it
returns to its queue, flagged `needs-attention`, and recovery handles it exactly as it
handles a crashed worker today.

**Make it hard to use wrong.** `create`/`update` accept a client idempotency key, so a
retried request after a crash does not duplicate or double-apply. `release` requires the
lease token, so a worker cannot release another's claim. Schema violations are flagged, not
silently dropped.

## 9. Memories

Memories are notes in `memory/<key>.md`, versioned by git. The service indexes them for
lookup and link traversal; `links` and `supersedes` are the edges, so the result is a
graph — a wiki with no formatting language. Expiry is §5.5.

## 10. Cross-project integration (deferred)

Not designed yet. The eventual shape is **producer writes, consumer reads its own tracker**:
the Chufu retrospective files an issue into the Sofa tracker with `discovered-from`
provenance; Sofa's intake is unchanged. Not needed now, and the mechanism must not be
precluded — a tracker is a namespace, so the target can be selected later without changing
the API. Two Sofas for one project share the tracker service (one writer).

## 11. Migration and backwards compatibility

- **No compatibility with Beads.**
- **Reconcile the open forge work**: for each open pull request, create an issue from the
  branch name (`sofa/task-<id>`), the PR title and its base/head.
- **Unrecoverable**: the dependency graph and the parents. Those issues come back flat;
  the graph rebuilds as work proceeds.

## 12. API

Concrete, derived from today's `beads.py` + `native()` usage — not a sketch. Ids are
opaque; `{t}` is the tracker.

**Issues**

| Operation | Signature | Notes |
|---|---|---|
| new id | `adapter.new_id()` | adapter-owned, no structure promised |
| create | `create(attrs, body, labels, metadata, links, idem_key) -> record` | idempotent per `idem_key` |
| get | `get(id) -> record` | |
| update | `update(id, set=…, add_labels=…, remove_labels=…, metadata=…, guard=…) -> record` | metadata merges (§4); `guard` = the sanity check |
| close / reopen | `close(id, reason)` · `reopen(id)` | |
| list | `list(filter) -> [record]` | filter by label(s), attribute equality/range, status |
| count | `count(filter)` | |
| claim / heartbeat / release | `claim(actor, filter, ttl) -> lease` · `heartbeat(token)` · `release(token)` | lease semantics §8 |
| history | `history(id)` | |

**Links**: `link(from, to, type)` · `unlink(from, to, type)` · `links(id)`.

**Memory**: `memory_get(key)` · `memory_put(key, note)` · `memory_search(filter)` ·
`memory_links(key)`.

**Attachments**: `attach(issue, bytes, name) -> handle` · `attachment(handle)` · list.

**Maintenance**: `snapshot()` (materialise `state.json`, stage) · `reconcile()` · `health()`.

This is what `sofa/beads.py` becomes; the ~40 `native(...)` call sites collapse into
`update` / `list` / `claim` / `link`. Gates are not a service concept: a gate is an issue
with a `type` attribute and a `blocks` link, interpreted by the Sofa layer.

## 13. Decisions taken, and what is still open

**Settled from your comments**

1. **SQLite placement** — two independent datasets; same or separate files is an
   implementation detail, easily changed later. Start separate, one service.
2. **Snapshots** — no git hook (none is universal). The service owns the tracker's working
   tree, writes snapshots on a configurable cadence, and commits/pushes them itself, so the
   project's main checkout stays clean and nothing depends on how anyone else invokes git.
3. **Id scheme** — opaque suffix, readable prefix; the **adapter** owns generation, Sofa
   never assumes structure (Jira supplies its own).
4. **Cross-project** — deferred (no API path needed now, none precluded).
5. **Adapters** — expose `new_id()`; ids opaque to Sofa.
6. **Layout** — under `.sofa/`; attachments content-addressed through git-LFS; memory
   expiry optional (§5.4–5.5).
7. **Concurrency** — transactional claim + lease; guards for sanity; CAS optional.
8. **Foreign writers** — discouraged, not prevented; detected by the recorded per-file
   content hash; reconcile resolves the inconsistency.

**Still open**

1. **The tracker's home**: a dedicated branch in the project repo vs a companion repo.
   Recommendation — a dedicated branch (`sofa/tracker`) in the project repo: same clone,
   same remote, git protects it, checked out only in the service's own worktree so the main
   checkout is untouched. Confirm, and I will fold the choice through the doc.
