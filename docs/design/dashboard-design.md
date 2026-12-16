# Dashboard design

Status: design accepted, no implementation yet. Invariant: this design
precedes implementation. No dashboard code ships until this document is
reviewed.

## Purpose

Read-only local dashboard over the existing Sofa and Diwan read paths. It
shows the ledger, the work-item state and step transcripts to an operator
sitting at the machine. It is an observation surface, never a control
surface.

## Reused read paths

The dashboard adds no new data access. It calls the paths the project already
has and treats them as its only source of truth.

- `report.build` at `src/sofa/report.py:156` — the existing report builder.
  The snapshot reuses it instead of re-querying the store, so the dashboard
  and the printed report can never disagree about the same run.
- `status` at `src/sofa/controller.py:518` — the controller status read.
  It supplies queue occupancy, in-flight slots and cursor positions.
- Ledger schema at `src/diwan/__init__.py:93` — the persisted SQLite schema.
  The dashboard reads it through the same accessor; it never opens the file
  with raw SQL of its own.

No new query, view or index is defined by this design. If a field is not
reachable through these three paths, the dashboard does not show it.

## Routes

Three routes, all `GET`, all read-only.

| Route | Returns | Source |
| --- | --- | --- |
| `/` | the single HTML page; it fetches the two routes below | static asset |
| `/api/snapshot` | JSON: report summary, controller status, item counts | `report.build`, `status` |
| `/transcript` | JSON: one step transcript by id | ledger step records |

The root route is the only HTML route and it holds no data of its own. The
snapshot route is the whole state in one response so the page needs a single
poll. Any other path answers `404`; there is no catch-all and no route that
accepts a body.

## Serving

The server binds `127.0.0.1` and nothing else. There is no host flag, no
`0.0.0.0` fallback and no TLS: the listener is loopback-only by construction,
so the dashboard cannot be reached from another machine. A port already in
use is a startup error, not a reason to bind elsewhere.

Network contract: locality only. This is a loopback listener, not a client:
the server makes no outbound request to any remote host, and a test guard
(`tests/sofa/test_dashboard_no_outbound_guard.py`) flags an added client call
in `src/sofa/dashboard.py`. The claim is bounded on purpose: it is not a
product no-exfiltration guarantee, only a statement about this server's own
code path.

## Threat limits

- **no writes.** Every route is `GET`. The handler rejects other methods with
  `405`, and no code path in the dashboard opens the ledger, the tracker or a
  step file for writing. A read failure is rendered as an error, never
  repaired.
- **no secrets.** The snapshot is built from the same fields the printed
  report already shows. Credentials, provider keys, environment variables and
  sandbox paths are excluded at the projection step, and a field is only
  rendered if it is on that allow-list. Logs carry route and status code, not
  payloads.
- **transcript confinement.** The transcript route resolves an id against the
  ledger and serves only the record the ledger returns for it. It never
  accepts a path, and it never joins a caller-supplied string onto a
  directory. An id that the ledger does not hold — including `../` and
  absolute paths — is `404`. Transcript output is confined to the workspace
  root; anything that resolves outside it is refused.
- **no execution.** The dashboard runs no command and starts no process from
  request data. It reads state and renders it.

## Contract checklist

The elements below are one contract. Dropping any of them is a new design,
not an edit. Each element is stated once, in its own section above, so one
edit cannot leave a stale duplicate behind.

- reused read paths: the three modules listed under "Reused read paths"
- routes: the three rows of the route table above
- serving: the loopback-only binding stated under "Serving"
- threat limits: the four bullets under "Threat limits"

## Non-goals

No mutation, no retry button, no log tailing, no remote access, no auth layer
(loopback-only makes one unnecessary for the stated threat model). Anything
that would need a write path is a separate design.

## Rollback

The dashboard is additive: a new module plus a static asset. Removing the
module restores the prior state, because no persisted format and no existing
read path changes.

## Contract tests

Two guard files pin the checklist above, so a later edit that drops a promised
element fails a test instead of passing silently. The registered guard is
protected: it records the dashboard task's pins; that task did not edit it,
and widening its pins belongs to the protect-tests step. A later criterion
whose mandate covers a missing pin may extend `REQUIRED_NEEDLES` in that same
change, following the C4 precedent. The second guard pins the root route table
row verbatim, because a bare `/` needle would also match `/api/snapshot` and
so pin nothing; that row needle fails the moment the root route is dropped.

- `tests/sofa/test_dashboard_design_guard.py` pins the three module paths, the
  two JSON routes, the loopback binding, and two of the threat limits.
- `tests/sofa/test_dashboard_design_needles_guard.py` pins the remaining route
  table row and the remaining threat-limit bullets.

Each pin is a literal substring of this document; rewording a pinned element
means updating its guard in the same change. Design still precedes
implementation: both guards read this document and nothing else.
