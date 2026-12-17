# Dashboard design

Status: NOT accepted and partly shipped. `build` and `render` ship in
`src/sofa/dashboard.py`; the HTTP routes and the control contract below are
what this document now fixes. No line number is cited below, for a code pointer
or for a document pointer: each pointer names a file and a symbol or a section
heading. `tests/sofa/test_dashboard_control_contract_guard.py` pins the
delegation targets under "Control semantics" and the shipped `build` and `serve`
symbols in `src/sofa/dashboard.py` as a `def` in the module this document names
— the exact set the Contract tests checklist enumerates below. A rename of one
of those fails a test instead of misdirecting a reader; `render`, `report.build`
and `status` are exercised by their own functional tests, not by that guard, and
no anchor here can go stale against a grep.


# Design gaps
- Assumptions, explicit or implicit from requirements
  - No Authentication, this first implementation just hides itself on the local machine 127.0.0.1
  - Single client only. We don't deal with parallel requests
  - The dashboard is independent of the Sofa process, can shutdown or launch it and can display most information even if Sofa is in shutdown.
  - No state on server
- Scale
  - The system handles hundreds of issues and tasks. That means paginated lists are the main interaction mechanism. It will fail or become very inefficient when we have thousands or millions of tasks.
- Technologies used
  - Web Server
  - Graphics frontend
- User Interface
  - Verify that we are able to produce this data
  - Verify that we can produce the data fast enough to produce a single HTML stream, or if we need asynchronous load after the page has displayed.
  - If the user made changes, what happens on browser back?
  - Sidebar with an agent. It can see what the user is looking at. Typical questions will be "explain to me ...", instructions to file or make changes to issues or workflows.
  - We need multiple screens (tabs), content is incomplete, see requirements for more:
    - Current System Status - Running?, button to launch/shutdown; Alarms; Input Queue Size, In Progress work, Done; Current Agent count; Budget status (list of various budgets, current vs limit); Burndown chart per issue type
    - Inputs - Graph showing the size of each input queue over time. Graph showing the time from submission to ready-for-implementation per queue over time. List of new input issues, filter by queue, type, step. List allows selection of one item, activating an edit button. Edit can change title, body, next-step. ...
    - In Progress - Graph of count of in-progress issues over time. Group by priority, step. ...
    - Completed Work - ...
    - Inbox - List of tasks that require human input ...
    - Experiments - ...
    - Settings
      - See, Inspect, Add, Remove Providers. Inspect or Change provider level budgets.
      - See, Inspect, Add, Remove Models from Providers. Assign, Unassign to/from pools. Inspect or Change model level budgets.
      - See workflow queues, steps, gates. Preferably as a graph.
  - Service
    - How is the server started and stopped? Manually? Automatically by the OS?
    - Sofa is platform independent. Can this service be independent too?
- Development Plan
  - Milestones
    - 1 - General structure of tabs and sidebar. Each tab loads a static HTML with a mockup of its content
    - 2 - Inbox content readonly
    - 3 - Inbox interactions
    - 4 - ...



# What the model wrote

## Purpose

A local operator console over the existing Sofa and Diwan read paths. It shows
the ledger, the work-item state and the step transcripts to an operator sitting
at the machine, and it lets that operator act on a running agent: inspect,
pause, resume, stop, restart, decide a gate and deliver step-boundary guidance.
It is an inspect-and-act console.

## Authority and correction

The console answers the dashboard scope in `docs/design/requirements.md`, §3
"Reporting and Dashboard", and the Inspector contract in §3c of that same file:
look at a running agent and enter steering guidance, inspect past steps, trigger
observer retrospectives, and pause, stop or restart a running agent. Both are
section citations, never line numbers. §3c is pinned by
`tests/sofa/test_dashboard_control_contract_guard.py`, whose
`REQUIREMENTS_NEEDLES` matches that heading and three of its verbs inside
`docs/design/requirements.md`, so the citation resolves to text a check
establishes rather than to a line a rewrite can shift.

This document corrects its own earlier claim that the dashboard only observes.
The read slice is the shipped part: `build` and `render` in
`src/sofa/dashboard.py`. The action slice is a thin delegation to entry
points the project already has, listed under "Control semantics": one write
path per effect, and the console reimplements neither a pause, a stop, a
relaunch nor a decision.

## Reused read paths

The dashboard adds no new data access. It calls the paths the project already
has and treats them as its only source of truth.

- `report.build` in `src/sofa/report.py` — the existing report builder.
  The snapshot reuses it instead of re-querying the store, so the dashboard
  and the printed report can never disagree about the same run.
- `status` in `src/sofa/controller.py` — the controller status read.
  It supplies queue occupancy, in-flight slots and cursor positions.
- Ledger schema in `src/diwan/__init__.py` — the persisted SQLite schema.
  The dashboard reads it through the same accessor; it never opens the file
  with raw SQL of its own.

No new query, view or index is defined by this design. If a field is not
reachable through these three paths, the dashboard does not show it.

## Routes

Four routes. Three read with `GET`; one acts with `POST`.

| Route | Returns | Source |
| --- | --- | --- |
| `/` | the single HTML page; it fetches the routes below | static asset (`render`, `src/sofa/dashboard.py`) |
| `/api/snapshot` | `GET` JSON: report summary, controller status, item counts | `report.build`, `status` |
| `/transcript` | `GET` JSON: one step transcript by id | ledger step records |
| `/api/control` | `POST` JSON: the accepted action and the state it produced | controller, ledger and decision entry points |

The root route is the only HTML route and it holds no data of its own. The
snapshot route is the whole state in one response so the page needs a single
poll. `/api/control` is the only route that accepts a body: one named action
and a short reason, and anything else is rejected. A read route rejects a
non-`GET` method and the control route rejects a non-`POST` method with
`405`; an unknown path answers `404`; there is no catch-all.

## Serving

The server binds `127.0.0.1` and nothing else. There is no host flag, no
`0.0.0.0` fallback and no TLS: the listener is loopback-only by construction,
so the dashboard cannot be reached from another machine. A port already in
use is a startup error, not a reason to bind elsewhere.

Network contract: locality only. This is a loopback listener, not a client:
the server makes no outbound request to any remote host, and two guards
(`tests/sofa/test_dashboard_no_outbound_guard.py`;
`tests/sofa/test_dashboard_sensor_retarget_guard.py`,
`DashboardSensorRetargetGuard.test_the_loopback_contract_is_pinned_statically`)
flag an added client call in `src/sofa/dashboard.py`. The claim is bounded on
purpose: it is not a product no-exfiltration guarantee, only a statement about
this server's own code path.

## Threat limits

Each limit is scoped to the HTTP handler in `src/sofa/dashboard.py`. None of
them is a claim about the controller, the ledger or a worker: those own their
own writes behind their own guards.

The scoping is what lets the two limits survive the control route. The handler
never performs a §3c action itself: `pause`, `resume`, `stop`, `restart` and
`decide` are delegated, one entry point each, as the table under "Control
semantics" states, so "no writes" and "no execution" are true of the handler
while the delegate keeps its own durable write behind its own guard. The
reading is stated here rather than left to inference.

### no writes

The handler mutates no store, no ledger and no file. It opens the store, the
ledger and the transcript root for reading only, and a read failure is rendered
as an error, never repaired. `/api/control` writes nothing itself: it calls the
entry point named under "Control semantics", and that entry point performs the
only durable write, under its own guards. A handler that wrote on its own would
be a second write path, and this design refuses one.

### no secrets

The snapshot is built from the same fields the printed report already shows.
Credentials, provider keys, environment variables and sandbox paths are
excluded at the projection step, and a field is only rendered if it is on that
allow-list. A refusal reason is rendered as text, never as a credential. Logs
carry route, action and status code, not payloads.

### transcript confinement

The transcript route resolves an id against the ledger and serves only the
record the ledger returns for it. It never accepts a path, and it never joins a
caller-supplied string onto a directory. An id that the ledger does not hold —
including `../` and absolute paths — is `404`. Transcript output is confined to
the workspace root; anything that resolves outside it is refused. The control
route takes no path either: an action is a name from the fixed table below, or
the request is rejected.

### no execution

The handler runs no command and starts no process from request data. An action
is a call to a named Python entry point, never a shell string and never text a
model wrote. Stop, restart and resume reach the controller and the ledger
directly, and a relaunch they trigger is the one `launch` in
`src/sofa/controller.py` performs, not a command assembled from the request
body.

## Control semantics

`/api/control` carries one action name in the body. An unknown action name, a
missing action or a missing reason is rejected before any delegate is called.
Every action delegates, and the delegate is the only code that changes state.

| Action | Delegates to |
| --- | --- |
| `pause` | `pause` in `src/diwan/__init__.py` — the ledger `pause`; the handler passes the operator's reason only |
| `resume` | `resume` in `src/diwan/__init__.py` — the ledger `resume`, called only when `paused_reason` reports `operator pause`, so the console lifts the pause it set and no other |
| `stop` | `stop_controller` in `src/sofa/controller.py` — a graceful drain |
| `restart` | `stop_controller`, then `launch`, both in `src/sofa/controller.py` — drain, then relaunch |
| `decide` | `decide` in `src/sofa/decisions.py` — the operator `decide` entry point; the answer is the operator's own text |

Steering guidance and observer-retrospective requests are delivered at a step
boundary, not mid-turn: the console records them for the resumed step, and the
step prompt carries them. A running turn is never injected with new text.

A resume the ledger refuses (`unreconciled request`, an active reservation, a
pause another actor set) is returned to the caller as a refusal. The console
reports it; it never retries into a guard to make a refusal disappear.

Restart is a launch, and a launch is a gated action: the console returns what
`launch` in `src/sofa/controller.py` reported, `shutdown in progress`
included.

## Contract checklist

The elements below are one contract. Dropping any of them is a new design,
not an edit. Each element is stated once, in its own section above, so one
edit cannot leave a stale duplicate behind.

- reused read paths: the three modules listed under "Reused read paths"
- routes: the four rows of the route table above
- serving: the loopback-only binding stated under "Serving"
- threat limits: the four headings under "Threat limits"
- control semantics: the delegation table above, one entry point per action

## Rejected alternatives

- A write path inside the handler. It would duplicate the ledger's and the
  controller's guards, and the two copies would drift. Rejected in favour of
  delegation.
- Wiring the console to the gateway or the sandbox. The gateway is model
  transport: it has no notion of a pause or a gate, and it lives outside the
  handler's trust boundary.
- Free-text steering delivered mid-turn. A running prompt is not a safe
  injection point and a partial turn cannot honour new guidance; delivery at a
  step boundary keeps one place where guidance takes effect.
- Reusing the `/api/snapshot` route for actions. A route that both reads and
  writes hides the one call site that must stay auditable.

## Rollback

Two independent slices, so rollback is per slice. Removing the `/api/control`
route and its delegation removes the action surface and leaves the shipped read
pages untouched: no persisted format and no ledger schema changes, because
every action already exists as an entry point with its own callers. Removing
the module and its static asset restores the prior state for the read pages the
same way.

## Contract tests

Three guard files pin the checklist above, so a later edit that drops a
promised element fails a test instead of passing silently. The guards are
protected: this task does not edit them, and widening their pins belongs to the
protect-tests step. A later criterion whose mandate covers a missing pin may
extend `REQUIRED_NEEDLES` in that same change, following the C4 precedent.

- `tests/sofa/test_dashboard_design_guard.py` pins the three module paths
  (`src/sofa/report.py`, `src/sofa/controller.py`, `src/diwan/__init__.py`),
  the `/api/snapshot` and `/transcript` routes, the loopback binding, the
  `no outbound` claim under "Serving", and the `no writes` and `no secrets`
  limits.
- `tests/sofa/test_dashboard_design_needles_guard.py` pins the root route table
  row verbatim, because a bare `/` needle would also match `/api/snapshot` and
  so pin nothing, and the `transcript confinement` and `no execution` limits.
- `tests/sofa/test_dashboard_control_contract_guard.py` pins the control
  contract: `/api/control` documented, no read-only contradiction, the §3c
  Inspector verbs in `docs/design/requirements.md`, and the delegation targets
  named under "Control semantics". Each delegate is also pinned as a `def` in
  the module that must define it — `stop_controller` and `launch` in
  `src/sofa/controller.py`, `pause`, `resume` and `paused_reason` in
  `src/diwan/__init__.py`, `decide` in `src/sofa/decisions.py`, `build` and
  `serve` in `src/sofa/dashboard.py` — so a rename fails a guard here rather
  than at the T2 implementer.

Each pin is a literal substring of this document; rewording a pinned element
means updating its guard in the same change.

## TODO — owned by follow-up task T2

Coverage matrix and delivery phases are not written here yet. T2 fills both.
The matrix maps each of the four routes and each control action to the test
that exercises it; the phases split the shipped read slice (`build` and
`render` in `src/sofa/dashboard.py`) from the control slice. Until T2 lands,
the routes and actions above carry no coverage claim.
