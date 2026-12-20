# Dashboard design

Status: partly shipped (M1 read slice and M2 control slice). `build`, `render`, `make_server` and
`serve` ship in `src/sofa/dashboard.py`. The M1 read slice ships the server-rendered common header
with URL-addressable tab pages (`/`, `/status`, `/inputs`, `/in-progress`, `/completed`, `/inbox`,
`/experiments`, `/settings`), per-request snapshot rebuild through a provider callable, the
paged/filterable `/api/items` read API, `/api/snapshot`, `/transcript/<basename>`, and read panels
derived from the current store/controller/ledger projections. The M2 control slice ships the
`/api/control` route, its delegated pause/resume/stop/restart/decide/guidance/retrospective
actions, per-process origin/CSRF token binding, the Inbox decision and In Progress item-control
forms, and the formatting rules (thousands separators, decimal/currency formatting, titles instead
of ids in tables). Chart.js configurable graphs, alarms, experiment/settings projections and the
OpenCode sidebar remain design targets, not shipped code. No line number is cited below, for a
code pointer or for a document pointer: each pointer names a file and a symbol or a section heading.
`tests/sofa/test_dashboard_control_contract_guard.py` pins the delegation targets under "Control
semantics" and the shipped `build` and `serve` symbols in `src/sofa/dashboard.py` as a `def` in
the module this document names — the exact set the Contract tests checklist enumerates below. A
rename of one of those fails a test instead of misdirecting a reader; `render`, `report.build`
and `status` are exercised by their own functional tests, not by that guard, and no anchor here
can go stale against a grep.

## Purpose

A local operator console over the existing Sofa and Diwan read paths. It shows the ledger, the
work-item state and the step transcripts to an operator sitting at the machine, and its planned
action slice lets that operator act on a running agent: inspect, pause, resume, stop, restart,
decide a gate and deliver step-boundary guidance. It is an inspect-and-act console.

## Authority and correction

The console answers the dashboard scope in `docs/design/requirements.md`, §3 "Reporting and
Dashboard", and the Inspector contract in §3c of that same file: look at a running agent and enter
steering guidance, inspect past steps, trigger observer retrospectives, and pause, stop or restart
a running agent. Both are section citations, never line numbers. §3c is pinned by
`tests/sofa/test_dashboard_control_contract_guard.py`, whose `REQUIREMENTS_NEEDLES` matches that
heading and three of its verbs inside `docs/design/requirements.md`, so the citation resolves to
text a check establishes rather than to a line a rewrite can shift.

This document corrects its own earlier claim that the dashboard only observes. The read slice is
the shipped part: `build`, `render`, `make_server` and `serve` in `src/sofa/dashboard.py`, with
the loopback read-only HTTP routes. The action slice is a thin delegation to entry points the
project already has, listed under "Control semantics": one write path per effect, and the console
reimplements neither a pause, a stop, a relaunch nor a decision.

## Assumptions and constraints

- **Local trusted operator, no authentication.** The first implementation binds loopback only and
  assumes one trusted operator at the machine. There is no login, session, role model or remote
  identity. Read routes keep the no-login local model; the M2 control surface adds a per-process
  random control token embedded in served pages and verified on every control call together with
  same-origin `Origin`/`Sec-Fetch-Site` checks, JSON/form content-type restrictions and no CORS
  headers. Remote access, shared installations and hostile local processes are out of scope;
  adding them changes the threat model and is a design change, not a flag.
- **Single operator and single client expectation.** The console is designed for one browser
  viewing one project. The shipped server uses a threading HTTP server so an idle or slow
  connection cannot block another viewer, and handlers hold no shared mutable request state, but
  there is no multi-user editing, presence, conflict resolution or lock between two operators.
- **No state on the server.** The handler keeps no session, no cookie state and no writable
  application database. The shipped server holds one read-only snapshot mapping in memory and one
  per-process CSRF token; read routes only read it. Durable writes belong to delegated entry
  points on the control slice (`src/sofa/dashboard_control.py` and the stores/ledger/controller
  they call), never to handler-owned state.
- **Independent of the Sofa controller.** The console is its own process and can show work-item
  counts, ledger figures and recent runs when the controller is stopped. It distinguishes
  `controller stopped` (`status` returns no controller) from `controller unreachable` (an
  exception), rather than reporting both as stopped. In M2 it delegates stop/launch to the
  controller entry points, so a local console can stop or launch Sofa without embedding the
  controller loop.
- **One project per console.** The minimum viable product serves one project and one state
  directory. Team and global dashboards remain open as stated in requirements §3. Multi-tenant
  credentials, work items and dashboards are out of scope until an authentication/tenancy design
  exists.
- **Platform.** The server and CLI are ordinary Python and use the standard library HTTP server
  and read-only SQLite access; no OS-specific service manager or browser plug-in is required for
  the shipped slice.

## Scale and performance

- The target working set is **hundreds of issues and tasks**. The shipped snapshot reads the store
  once through `store.list()`, reads the ledger once through `report._ledger` and asks the
  controller once for `status`; it renders aggregate counts plus a bounded recent-run list. That
  is intended for hundreds of items.
- The design fails or becomes inefficient at thousands to millions of tasks. **List screens and
  their query APIs are paginated and filtered server-side from the start** (M1), with page/filter
  state kept in the URL: queue, type, step, priority and state are query parameters, not a whole
  list serialized into one response. The current shipped snapshot has no pagination because it
  carries counts and at most the newest few runs, not full lists.
- **Data production must be measured before choosing one HTML stream versus asynchronous loads.**
  The shipped page is one self-contained HTML response built from the snapshot. Future graphs,
  issue lists, transcripts and the settings graph need their own read costs checked: latency,
  payload size and query count per screen. If a single stream cannot stay responsive, the screen
  should load panels asynchronously from narrow JSON routes after the page shell paints. No
  benchmark threshold is settled yet; measuring each panel's read path is an open M1/M3 task.
- The ledger reader trusts bounded result shapes and does not introduce a new cache or index in
  this design. History series and event annotations will need a recorded event/read-model series
  rather than scanning unbounded lists per request.

## Technology choices

- **Server:** Python standard library `http.server` with a loopback `ThreadingHTTPServer` in
  `src/sofa/dashboard.py`. The shipped routes are server-rendered HTML (`/`), JSON
  (`/api/snapshot`) and plain text (`/transcript/<basename>`). There is no external web framework,
  template dependency or asset pipeline in the shipped slice.
- **Pages, tabs and navigation (decided):** no client-side SPA framework. Python renders the
  pages and a common header with a horizontal list of available tabs; the tab count is expected to
  stay small and stable. Each tab is a URL-addressable server-rendered route, so browser Back,
  refresh and direct links work without client routing. JavaScript is limited to the chart
  renderer and sidebar bridge described below; there is no bundler or npm build step.
- **Configurable charts (decided):** Chart.js is the chart renderer on pages with configurable
  charts. It is vendored locally and served by the loopback server (no CDN or external network
  call), loaded only on pages that need charts. Chart.js supplies bar, line, scatter and stacked
  graphs; goal lines and event annotations use the locally vendored annotation plugin (or a small
  local plugin), and every canvas is paired with an accessible summary/table fallback. Plain
  server-rendered SVG is not the target renderer for configurable charts.
- **Sidebar agent (decided architecture):** the sidebar is a browser frontend for an OpenCode
  instance running on the server. The dashboard backend starts and stops one managed OpenCode
  child process for its lifetime; the sidebar is available only while that managed process is
  running. A same-origin panel talks to a server-side agent bridge that owns the session: every
  dashboard page change automatically POSTs a structured context update to the bridge and the
  bridge injects it into the OpenCode session, while assistant replies stream back over
  Server-Sent Events (SSE). The agent may explain, draft issues or propose workflow changes, but
  a delegated write runs only after explicit operator confirmation. The bridge sits outside the
  read-only `src/sofa/dashboard.py` no-outbound handler (its own module and threat model), keeps
  model credentials and session state server-side, and sends only an allow-listed context payload.
- **Data storage:** the existing work-item store and read-only SQLite ledger. No new database,
  queue, search index or server-side cache is part of this design.
- **Browser baseline and accessibility** are not selected yet; the shipped HTML uses plain
  semantic tables and escaped text, and Chart.js canvases must retain equivalent text/table
  fallbacks.

## Reused read paths

The dashboard adds no new data access. It calls the paths the project already has and treats them
as its only source of truth.

- `report._ledger` and `report._table` in `src/sofa/report.py` — the existing read-only SQLite
  ledger accessor and the markdown table helper. The shipped snapshot reads ledger and recent-run
  figures through `report._ledger` and renders text tables through `report._table`. The fuller
  printed-report rollup `report.build` exists in the same module and must be the shared source for
  future budget/work-outcome panels, but the shipped dashboard snapshot does not call it yet; that
  projection gap is listed below.
- `Store.list` and the work-item projection in `src/sofa/storage.py` — the shipped `build` reads
  issues once through `store.list()` and derives queue and step counts from labels/metadata. The
  dashboard never reads the tracker files with raw SQL.
- `status` in `src/sofa/controller.py` — the controller status read, reached through
  `controller.request(repo, "status")`. It supplies controller state and active-step descriptors;
  `None` means stopped and an exception means unreachable.
- Ledger schema in `src/diwan/__init__.py` — the persisted SQLite schema. The dashboard reads it
  through `report._ledger` with a read-only SQLite URI; it never opens the ledger writable or with
  raw SQL of its own.

No new query, view or index is defined by the shipped design. If a field is not reachable through
these paths, the shipped dashboard does not show it; any future panel needing another field must
name its shared read projection first.

## Routes

M1 read routes and APIs use `GET`; `/api/control` is the shipped M2 `POST` target. The read
routes remain read-only; control actions delegate to existing entry points.

| Route | Returns | Source | Status |
| --- | --- | --- | --- |
| `/` | the single HTML page; System Status tab with the common header and escaped snapshot tables | `_html` in `src/sofa/dashboard.py` | shipped read-only |
| `/status`, `/inputs`, `/in-progress`, `/completed`, `/inbox`, `/experiments`, `/settings` | URL-addressable server-rendered tab pages sharing the horizontal tab header; list tabs render filtered/paged item tables and GET filter forms | `_html`, `_render_list_tab` in `src/sofa/dashboard.py` | shipped read-only |
| `/api/snapshot` | `GET` JSON: the snapshot summary from `dashboard.build` (project, issue count, queue counts, step counts, controller state/error, active steps, ledger figures, recent runs) without the full item list | `store.list`, `controller.request`, `report._ledger`, `src/sofa/dashboard.py` | shipped read-only; rebuilt per request when the CLI passes its provider |
| `/api/items` | `GET` JSON: paged/filtered safe item rows; query parameters `page`, `page_size`, `status`, `queue`, `step`, `type`, `priority` | projected item rows from `store.list()` | shipped read-only |
| `/transcript/<basename>` | `GET` plain-text bytes of one step transcript named by a plain basename | `<state_dir>/steps/<basename>` via confined lookup in `src/sofa/dashboard.py` | shipped read-only |
| `/api/control` | `POST` JSON (or the served form encoding, redirecting `303` to the previous local page): the accepted action and the state it produced | controller, ledger and decision entry points under "Control semantics" via `ControlSurface` in `src/sofa/dashboard_control.py` | shipped M2 |

**Freshness rule (implemented for M1):** each page and API request rebuilds the snapshot from the
store, controller and ledger instead of serving one captured launch-time mapping. `serve` and
`make_server` accept either a mapping (tests/static callers) or a zero-argument provider callable;
the CLI passes a provider that opens the read-only `serving()` seam and calls `dashboard.build`, so
each page, `/api/snapshot` and `/api/items` request sees current state without mutable handler
state. `/transcript/<basename>` is the transcript read: it resolves one plain filename directly
under `<state_dir>/steps`, not a caller path and not a ledger id. A ledger-id-addressed transcript
lookup, if needed for Inspector navigation, belongs to a later read projection and is a gap below.

Method and error contract: an unknown path answers `404`; a non-`GET` request to a read route or
a non-`POST` request to `/api/control` answers `405` with an `Allow` header (`GET` for read routes,
`POST` for control), and there is no catch-all. A control request with a bad/missing token or a
foreign `Origin` answers `403`; malformed JSON, missing `action`/`reason` and delegate refusals
answer `400` with `{"ok": false, "error": ...}`. Every validation rejection happens before any
delegate is called.

## Serving

The server binds `127.0.0.1` and nothing else. There is no host flag, no `0.0.0.0` fallback and no
TLS: the listener is loopback-only by construction, so the dashboard cannot be reached from
another machine. A port already in use is a startup error, not a reason to bind elsewhere. An
explicit `--port` chooses the loopback port (zero asks the OS for an ephemeral port); it never
changes the bind address.

Network contract: locality only. This is a loopback listener, not a client: the server makes
no outbound request to any remote host, and two guards
(`tests/sofa/test_dashboard_no_outbound_guard.py`;
`tests/sofa/test_dashboard_sensor_retarget_guard.py`,
`DashboardSensorRetargetGuard.test_the_loopback_contract_is_pinned_statically`) flag an added
client call in `src/sofa/dashboard.py`. The claim is bounded on purpose: it is not a product
no-exfiltration guarantee, only a statement about this server's own code path.

### Service lifecycle

- **Start (decided for the MVP):** `sofa dashboard` serves the loopback page manually; it prints
  the URL and runs until interrupted. `sofa dashboard --json` prints the snapshot and exits
  without starting a listener. No daemon mode or OS autostart is designed.
- **Stop:** `Ctrl-C` closes the listener (`serve` uses `server_close`). The shipped slice has no
  daemon mode, OS service unit, auto-start, port file or background zombie supervisor.
- **Independence and portability:** the process is platform-independent Python and does not need
  the Sofa controller or an OS-specific runtime. OS-service packaging, boot autostart and port
  persistence are out of scope unless the manual CLI requirement changes.

## Threat limits

Each limit is scoped to the HTTP handler in `src/sofa/dashboard.py`. None of them is a claim about
the controller, the ledger or a worker: those own their own writes behind their own guards.

The scoping is what lets the two limits survive the planned control route. The handler never
performs a §3c action itself: `pause`, `resume`, `stop`, `restart` and `decide` are delegated, one
entry point each, as the table under "Control semantics" states, so "no writes" and "no execution"
are true of the handler while the delegate keeps its own durable write behind its own guard. The
reading is stated here rather than left to inference.

### no writes

The handler mutates no store, no ledger and no file. It opens the store, the ledger and the
transcript root for reading only, and a read failure is rendered as an error, never repaired.
`/api/control` writes nothing itself: it calls the entry point named under "Control semantics"
through `ControlSurface` in `src/sofa/dashboard_control.py`, and that entry point performs the
only durable write, under its own guards. A handler that wrote on its own would be a second write
path, and this design refuses one.

### no secrets

The snapshot is built from the same fields the printed report already shows. Credentials, provider
keys, environment variables and sandbox paths are excluded at the projection step, and a field is
only rendered if it is on that allow-list. A refusal reason is rendered as text, never as a
credential. Logs carry route, action and status code, not payloads. The loopback/no-auth assumption
means local browser pages and local processes are trusted; a future sidebar agent or remote mode
must define an explicit allow-list rather than widening this handler's output.

### transcript confinement

The transcript route resolves one plain `<basename>` directly inside `<state_dir>/steps`. It never
accepts a path, never accepts an absolute name, encoded separator, `..`, NUL or directory name,
and refuses a symlink whose target leaves the transcript root. An id or name not proven to be a
regular file inside that root is `404`. The planned control route takes no path either: an action
is a name from the fixed table below, or the request is rejected.

### no execution

The handler runs no command and starts no process from request data. An action is a call to a
named Python entry point, never a shell string and never text a model wrote. Stop, restart and
resume reach the controller and the ledger directly, and a relaunch they trigger is the one
`launch` in `src/sofa/controller.py` performs, not a command assembled from the request body.

## Control semantics

`/api/control` is shipped in M2. It carries one action name in the body (JSON, or the same fields
from the rendered HTML forms with a form-encoded body). An unknown action name, a missing action
or a missing reason is rejected before any delegate is called. Every action delegates, and the
delegate is the only code that changes state. JSON callers authenticate with the
`X-Sofa-Control-Token` header; rendered forms carry the same per-process token in a hidden field
and redirect `303` to the local previous page on success. A foreign or cross-site `Origin`/
`Sec-Fetch-Site` is refused; no CORS headers are sent.

| Action | Delegates to |
| --- | --- |
| `pause` | `pause` in `src/diwan/__init__.py` — the ledger `pause`; the handler passes the operator's reason only |
| `resume` | `resume` in `src/diwan/__init__.py` — the ledger `resume`, called only when `paused_reason` reports `operator pause`, so the console lifts the pause it set and no other |
| `stop` | `stop_controller` in `src/sofa/controller.py` — a graceful drain |
| `restart` | `stop_controller`, then `launch`, both in `src/sofa/controller.py` — drain, then relaunch |
| `decide` | `decide` in `src/sofa/decisions.py` — the operator `decide` entry point; the answer is the operator's own text |
| `guidance` | `record_operator_guidance` in `src/sofa/decisions.py` — records steering guidance on the work item for delivery at the next step boundary |
| `retrospective` | `request_operator_retrospective` in `src/sofa/decisions.py` — records an observer-retrospective request and optional human retrospective for the next step boundary |

The control surface records the console's pause as an `operator pause: <reason>` ledger pause so
`resume` can distinguish it from a budget or reconciliation pause, and `resume` refuses any pause
the console did not set. Steering guidance and observer-retrospective requests are delivered at a
step boundary, not mid-turn: the console records them on the work item
(`metadata.sofa.operator_guidance` / `metadata.sofa.operator_retrospective`, excluded from the
planning-input digest), and `operator_boundary_note` in `src/sofa/runner.py` carries them in the
next step prompt in both the planning and delivery paths. A running turn is never injected with new
text.

A resume the ledger refuses (`unreconciled request`, an active reservation, a pause another actor
set) is returned to the caller as a refusal. The console reports it; it never retries into a guard
to make a refusal disappear.

Restart is a launch, and a launch is a gated action: the console returns what `launch` in
`src/sofa/controller.py` reported, `shutdown in progress` included.

## User interface and screens

The shipped console has a common server-rendered header with a horizontal tab list; every tab is
a URL-addressable Python page, and configurable graph panels use local Chart.js. M2 ships
controller controls on System Status, waiting-decision forms on Inbox, guidance and retrospective
forms on In Progress, and no JavaScript control bridge (forms POST directly to `/api/control`).
All screens below are proposals for M1–M3 unless marked shipped.

- **Formatting and identity (shipped):** numeric table cells are right-aligned with tabular
  figures and thousands separators; decimal values are aligned by right-aligned tabular digits;
  currency uses a `$` prefix with two fractional digits normally and up to four when token-cost
  precision requires; tables show the title and never task or issue ids as visible content
  (ids carry only hidden form fields or API keys).

- **Current System Status** — controller running/stopped/unreachable, launch/shutdown controls
  (M2), alarms, input queue size, in-progress work, done count, current agent count, budget status
  (list of budgets, current vs limit), and a burndown chart per issue type. Shipped read state:
  controller state, active-step list, queue/step counts and aggregate ledger figures only.
- **Inputs** — graph of queue size over time, graph of submission-to-ready-for-implementation time
  per queue, and a new-input list filtered by queue, type and step. Selecting an item activates an
  edit button for title, body and next-step; the edit path is not designed here and would need
  its own audited write delegate.
- **In Progress** — graph of in-progress count over time, grouped by priority and step, with
  per-agent/queue/model state and retry/rate-limit information.
- **Completed Work** — throughput and outcome charts, waste/rework, dollars per issue/workflow/
  task, age, reverts, coverage and intake-to-merge metrics, with item/step drill-down.
- **Inbox** — the operator input screen: open questions and approvals across the project, ordered
  by priority and blocked work, showing situation, choices, consequences, links, owner, deadline,
  reminders/envelopes and one-action answers; this is the dashboard face of requirements §4a and
  is not built yet.
- **Experiments** — running and completed experiments with measures, sample size and result, over
  `src/sofa/experiment_report.py`; no HTTP read path exists yet.
- **Settings** — inspect/add/remove providers; inspect or change provider-level budgets;
  inspect/add/remove models under providers and assign/unassign them to pools; inspect or change
  model-level budgets; view workflow queues, steps and gates, preferably as a graph. No settings
  route or write contract is designed yet.
- **Sidebar agent** — a browser frontend for one dashboard-managed OpenCode child process on the
  server. It answers "explain to me ...", files issues or proposes workflow/issue changes, and
  automatically POSTs a context update whenever the dashboard page changes (tab, selected item,
  filter or visible panel); replies stream over SSE. Proposed writes require explicit operator
  confirmation before a delegated control runs. It is not built and is not part of the shipped
  loopback handler; the bridge still needs its explicit context allow-list and wire schema.

Cross-cutting UI gaps that must be resolved before these screens are designed in detail:

- **Data availability and screen latency.** For every chart/list panel, verify that the data is
  reachable through an existing read path and measure how long a per-request snapshot rebuild
  takes, deciding whether one server-rendered HTML stream carries it or the shell async-loads JSON
  panels after paint. The M1 server now rebuilds the snapshot per request; no panel timings or
  async-loading threshold have been measured yet.
- **Browser Back and navigation state.** Tabs are URL-addressable server-rendered routes, so
  moving between tabs and refreshing naturally use browser navigation. Filter/page parameters are
  also URL state from the start; still define post-mutation history rules so browser Back/refresh
  after edits, gate answers or launches never repeats a non-idempotent POST (use explicit
  redirect/GET boundaries).
- **Pagination and selection (decided).** List screens use server-side page/filter query
  parameters from the start, with page and filter state in the URL even for the current
  hundred-item scale.
- **Control security (shipped in M2).** The loopback listener has no remote authentication and
  assumes one trusted local operator; the control route requires a per-process token plus
  same-origin `Origin`/`Sec-Fetch-Site` checks and sends no CORS headers, so another web page
  cannot drive writes cross-origin. Remote/multi-user authentication remains out of scope.

## Design gaps

These are open decisions or missing capabilities, not silently assumed behavior:

1. **Authentication and remote/multi-client access (not an MVP goal).** The MVP is decided as one
   local project, one trusted loopback operator, no auth/TLS/session; remote access, multi-operator
   identity and concurrent-edit semantics are out of scope unless that assumption changes.
2. **Snapshot freshness (implemented: rebuild per request).** `make_server`/`serve` accept a
   provider callable and the CLI passes one that rebuilds from the store, controller and ledger on
   every page/API request while keeping the handler stateless. The remaining gap is measuring that
   rebuild's latency and deciding when a panel needs async loading.
3. **Scale beyond hundreds of tasks.** List screens are paginated/filtered from the start, but
   historical time-series storage and aggregation for thousands of tasks or long ranges still
   need a separate design; large lists must never be serialized whole into one HTML page.
4. **Vendored Chart.js and offline assets.** Chart.js and its annotation plugin must be pinned,
   vendored locally and served through the loopback server with no CDN or release-time network
   fetch; decide the exact plugin set and per-page loading, and provide equivalent text/table data
   for every canvas. The dashboard handler keeps its no-outbound contract; the frontend has no
   external runtime dependency.
5. **Browser Back, filter state and action replay.** Tab navigation is URL-addressable, but
   filter/selection URL encoding and post-mutation history rules are not fixed yet; form posts and
   control actions need explicit redirect/GET rules, especially stop/restart/launch.
6. **OpenCode sidebar bridge details.** Decided: the dashboard backend owns one managed OpenCode
   child process for its lifetime; browser context updates use POST, assistant replies stream via
   SSE; the agent may propose changes but an operator confirms before a delegated write. Still
   open for M3: the exact context-update schema and debounce/timing rules, how the OpenCode session
   is configured and its model/provider credentials are sourced, session retention on dashboard
   restart, and the bridge's own allow-list/threat model outside `src/sofa/dashboard.py`.
7. **Screens and read projections.** The System Status, Inputs, In Progress, Completed Work,
   Inbox, Experiments and Settings screens are not built; several require fields not reachable
   through the four current read paths (priority counts/ages, review success rate, per-agent and
   model-concurrency state, budget/waste attribution, event series, settings inventory, inbox
   queries). Each needs a named projection first.
8. **Service packaging.** Decided for the MVP: manual `sofa dashboard` start and Ctrl-C stop.
   OS service/autostart, single-instance and port persistence, log rotation and launch at boot are
   deferred unless the requirement changes; packaging across Windows/Linux/macOS is not verified.
9. **Route error and concurrency semantics.** The handler answers `405` for the wrong method on a
   known route and `404` for an unknown path; the loopback HTTP server handles connections in
   threads with no shared request state, while write-action concurrency against the controller and
   ledger is delegated and relies on the delegates' own guards.
10. **Alarms, graphs, event annotations and experiment read path.** They require an event/metric
    series and a read route that do not exist; `src/sofa/experiment_report.py` has a computation
    but no HTTP path. They stay in M3 until the series design is written.
11. **Budget attribution and audit rules.** Per-step/per-task/per-issue budget sums, waste cost,
    subscription token distribution and period forecast are not implemented in the dashboard read
    path; the ledger has request/run records but no verified dashboard aggregation for them.
12. **Multi-project/team/global dashboards.** MVP decided as one local project per dashboard and
    one trusted loopback operator without auth; requirements §3 leaves team/global dashboards
    open outside the MVP scope.

## Contract checklist

The elements below are one contract. Dropping any of them is a new design, not an edit. Each
element is stated once, in its own section above, so one edit cannot leave a stale duplicate
behind.

- reused read paths: the modules listed under "Reused read paths"
- routes: the four rows of the route table above
- serving: the loopback-only binding stated under "Serving"
- threat limits: the four headings under "Threat limits"
- control semantics: the delegation table above, one entry point per action

## Rejected alternatives

- A write path inside the handler. It would duplicate the ledger's and the controller's guards,
  and the two copies would drift. Rejected in favour of delegation.
- Wiring the console to the gateway or the sandbox. The gateway is model transport: it has no
  notion of a pause or a gate, and it lives outside the handler's trust boundary. A sidebar agent
  needs its own explicitly designed boundary rather than being smuggled into this handler.
- Free-text steering delivered mid-turn. A running prompt is not a safe injection point and a
  partial turn cannot honour new guidance; delivery at a step boundary keeps one place where
  guidance takes effect.
- Reusing the `/api/snapshot` route for actions. A route that both reads and writes hides the one
  call site that must stay auditable.
- Putting session or editable application state on the dashboard server. It would turn a
  stateless read console into another state store with its own persistence and concurrency rules;
  durable state stays in the project store, controller and ledger, while the OpenCode sidebar
  session lives in its separately bounded bridge/service.
- A client-side SPA framework for tabs. A server-rendered shared header and URL-addressable tab
  pages meet the small, stable tab set without adding a JavaScript build toolchain or client router.
- Server-rendered SVG as the configurable-chart renderer. It lacks the requested interaction and
  configurability; Chart.js is the decided chart layer for those pages.

## Rollback

The read slice and the action slice are independent, so rollback is per slice.
Removing the read routes and `serve` restores the prior CLI-only dashboard (`build`/`render` and
`sofa dashboard --json`), with no persisted format or ledger schema change. Removing the
`/api/control` route, `src/sofa/dashboard_control.py` and its delegation is a separate rollback:
it removes the action surface and leaves the read pages untouched, because every action already
exists as an entry point with its own callers. Removing the module and its assets restores the
prior state for the read pages the same way. Nothing in this design adds a migration or rewrites
store/ledger records.

## Contract tests

Three guard files pin the core checklist above, so a later edit that drops a promised read or
control element fails a test instead of passing silently. The guards are protected; later changes
may extend `REQUIRED_NEEDLES` in a guard file in the same change that adds or changes a promised
literal, following the existing precedent. Assumptions, scale, technology, UI, gap and
development-plan sections are not yet pinned by guard tests and depend on review.

- `tests/sofa/test_dashboard_design_guard.py` pins the three module paths
  (`src/sofa/report.py`, `src/sofa/controller.py`, `src/diwan/__init__.py`), the `/api/snapshot`
  and `/transcript` routes, the loopback binding, the `no outbound` claim under "Serving", and
  the `no writes` and `no secrets` limits.
- `tests/sofa/test_dashboard_design_needles_guard.py` pins the root route table row verbatim,
  because a bare `/` needle would also match `/api/snapshot` and so pin nothing, and the
  `transcript confinement` and `no execution` limits.
- `tests/sofa/test_dashboard_control_contract_guard.py` pins the control contract: `/api/control`
  documented, no read-only contradiction, the §3c Inspector verbs in `docs/design/requirements.md`,
  and the delegation targets named under "Control semantics". Each delegate is also pinned as a
  `def` in the module that must define it — `stop_controller` and `launch` in
  `src/sofa/controller.py`, `pause`, `resume` and `paused_reason` in `src/diwan/__init__.py`,
  `decide` in `src/sofa/decisions.py`, `build` and `serve` in `src/sofa/dashboard.py` — so a
  rename fails a guard here rather than at the T2 implementer.
- `tests/sofa/test_dashboard_coverage_matrix_guard.py` pins the matrix headings, disposition
  vocabulary and phases; `tests/sofa/test_dashboard_no_outbound_guard.py` pins the loopback/no-
  egress sentence; `tests/sofa/test_dashboard_sensor_retarget_guard.py` and
  `tests/sofa/test_dashboard_docstring_guard.py` pin the shipped serving/read-only code claims.
- `tests/sofa/test_dashboard_design_contract_claim.py` pins the `REQUIRED_NEEDLES` extension
  convention named in this section.

Each pin is a literal substring of this document; rewording a pinned element means updating its
guard in the same change.

## Coverage matrix

Every statement in `docs/design/requirements.md` §3 and every bullet under §3a, §3b, §3c, §3d and
§3e, plus the related Workbench requirements used by the proposed screens, carries exactly one
disposition: **met** by this design or by a shipped read path, **deferred** with a reason and a
named owner, or **corrected** — the requirement as written does not fit this console, and the
named scope replaces it. No bullet is silently dropped.

| Requirement | Disposition | Owner and reason |
| --- | --- | --- |
| §3 configurable graphs: bar, line, scatter, stacked or absolute | deferred | M3 metrics work item; the read panels land first, configurable graphs after them |
| §3 goal lines and thresholds on graphs | deferred | M3 metrics work item; depends on the graph layer above |
| §3 long-term graphs show configurable events | deferred | events are not recorded in the ledger, so there is no event series to annotate; owner: M3 metrics work item |
| §3 per-project dashboards; team or global level open | met | one console per project/state directory; the team and global level stays open as the requirement states |
| §3 events on graphs: model changes, skill version changes, experiment start and end | deferred | same missing event series as the annotations row; owner: M3 metrics work item |
| §3 filter by process, step, skill, model and time range; drill down to items and step runs | deferred | the shipped snapshot has only aggregate counts plus confined transcript files; filterable item lists, time ranges and graph drill-down need a read projection owned by M1/M3 |
| §3 alarms: severity, configurable channels, silencing, automatic issue (requirements line 374) | corrected | the automatic issue open conflicts with the handler's `no writes` limit; the alarm worker owns the issue, not the HTTP handler, and channels/silencing belong to M3 |
| §3 budget per task step; issue and task sums; waste; subscription cost distributed by tokens; period estimate | deferred | `report._ledger` reads request/run/cost rows, but the shipped snapshot and printed report expose only aggregate spend/failures by provider/model; per-step/task/issue attribution, subscription distribution and period forecast need an M3 read projection |
| §3a count per priority | deferred | shipped snapshot counts by queue and step only; per-priority counts need an M1 read panel over the store projection |
| §3a estimated cost per priority | deferred | needs priority attribution of ledger requests; owner: M3 metrics work item |
| §3a age of waiting issues and tasks | deferred | no age aggregation or history series exists in the shipped read path; owner: M3 metrics work item (M1 may show current age if a projection is added) |
| §3a blocked work: dependency, gate or human, with waiting time | deferred | `report.build` has internal blocked/human-gate counts, but the dashboard snapshot does not project per-item blockers or waiting time; owner: M1/M3 |
| §3b budget use | met | shipped snapshot exposes ledger spend, done, failed, retries and failure classes from the read-only ledger reader |
| §3b success rate of code reviews | deferred | no review-outcome aggregate is verified in the shipped read path; owner: M3 metrics work item over ledger/decision records |
| §3b running agents per project, queue and model, with concurrency limits, retries and rate-limit status | deferred | shipped snapshot lists active-step issue/log paths and controller state only; per-queue/model cuts, limits, retry-in-progress and rate-limit status need a controller-status projection owned by M1/M2 |
| §3b budget forecast: spend rate against budget remaining | deferred | needs a spend-rate series over a period; no recorded rate field is verified; owner: M3 metrics work item |
| §3b bottleneck (Theory of Constraints) | deferred | a bottleneck verdict needs queue wait time measured over a period; the ledger records no such series, so the read panels show single-point age only; owner: M3 metrics work item |
| §3c look at a running agent and enter steering guidance | corrected | inspection is met by active-step descriptors and `/transcript/<basename>`; M2 records guidance on the item through `record_operator_guidance` and carries it at the next step boundary; mid-turn injection remains the steering gap |
| §3c inspect past steps | met | shipped `/transcript/<basename>` serves one confined plain-text step transcript from `<state_dir>/steps`; active-step descriptors name the log path |
| §3c trigger observer retrospectives, leave a human retrospective | met | M2 ships the `retrospective` control action (`request_operator_retrospective`) and carries the request plus optional human retrospective in the next step prompt; a separately scheduled observer step remains M3 |
| §3c pause, stop or restart a running agent | met | M2 ships `/api/control` with delegated `pause`, `resume`, `stop` and `restart` actions and controller controls on the System Status tab |
| §3d tasks and issues per priority per hour, day, week, month | deferred | no historical rollup exists in the shipped read paths; owner: M3 metrics work item |
| §3d waste reporting at issue level | deferred | report has failed/transient counts but no issue-level rework/waste cost projection; owner: M3 metrics work item |
| §3d dollars per issue, workflow and task | deferred | ledger cost is read only by provider/model; per-issue/workflow/task attribution needs an M3 projection |
| §3d age of issue per period | deferred | issue open/close timestamps exist, but no period-age series is computed or exposed; owner: M3 metrics work item |
| §3d bad changes: reverts | deferred | no revert field is recorded and verified; owner: M3 metrics work item |
| §3d unit test coverage | deferred | no recorded coverage field is verified; owner: M3 metrics work item |
| §3d time from intake to merge, and the share of merged changes that later needed a fix | deferred | no verified field pair for intake time and later fix; owner: M3 metrics work item |
| §3e running and completed experiments with measures, sample size and result | deferred | `src/sofa/experiment_report.py` computes the summary from a frozen checkpoint, but no HTTP read path serves it yet; owner: M3 metrics work item |
| §4a Inbox for operator input: ordered questions/approvals, consequences, owners, deadlines, reminders, channels, recorded answers | corrected | M2 ships waiting-decision rows and one-action `decide` through `/api/control`; consequences/blocked-work ordering, reminders/escalation, multi-channel adapters and richer inbox projections remain M3 |
| §4b Explore the system in a model conversation; sidebar agent | deferred | decided as a browser frontend for one dashboard-managed OpenCode child process, POST page-context updates with SSE replies, and operator-confirmed delegated writes; context schema and bridge threat model remain open; owner: M3 |

A met row names the read path or delegate that carries it; a deferred row names its owner; a
corrected row names the scope that replaces the requirement. The guard files under "Contract
tests" pin the core literals this document promises.

## Development plan

The UI can be built in small independent steps; each step must leave the shipped read slice
working:

- **Stage 0 (shipped):** `build`/`render` snapshot, loopback `make_server`/`serve`, server-rendered
  common header with URL-addressable tab pages, per-request snapshot rebuilding, `/api/snapshot`,
  paged/filterable `/api/items`, read panels over the current projections, and
  `/transcript/<basename>`.
- **Stage 1 — UI structure:** replace the initial real-data tab views with fuller mockups where
  projections are still missing, and add the sidebar shell that POSTs context to the
  dashboard-managed OpenCode bridge on tab/page changes while replies stream over SSE.
- **Stage 2 — Inbox read-only:** render open questions and approvals from existing decision/store
  projections with links and consequences, no mutation controls yet.
- **Stage 3 — Inbox interactions (shipped in M2):** delegate-backed waiting-decision answers through
  `/api/control`, with the recorded decision audit trail owned by `decisions.decide`.
- **Stage 4 — Remaining screens:** System Status, Inputs, In Progress, Completed Work, Experiments
  and Settings in priority order, each after its read projection and pagination/latency check;
  graphs and event series stay in M3. System Status and In Progress now carry the M2 control
  forms; the remaining screens' read projections are still M3 work.

## Delivery phases

Three phases, each its own work item with its own risk assessment. The M1 read-only slice
(`build`, `render`, `make_server`, `serve`, the tab pages, per-request rebuild, `/api/snapshot`,
`/api/items`, `/transcript/<basename>` in `src/sofa/dashboard.py`) and the M2 control slice
(`/api/control`, delegation, origin/CSRF binding, Inbox/In Progress controls and operator notes)
ship. The M1 slice shipped no control code; M2 now adds the control route while leaving the
read-only handler boundary intact.

- **M1 — read-only panels.** The URL-addressable tab pages and their error semantics, per-request
  snapshot rebuild, paginated/filterable `/api/items` and tab lists with URL state, the loopback
  listener, and the read panels for system status, inputs, in-progress work, completed work, inbox
  and step transcripts. Risk: medium — several files in one component, no public API and no
  persisted format change.
- **M2 — control routes (shipped).** `/api/control` with the delegation table above, the gate
  decision, explicit origin/CSRF protection for the local control surface, and the step-boundary
  delivery of guidance and observer-retrospective requests. Risk: high — caller-visible behaviour
  and a coordinated rollback with the controller; the human gate applies. The handler delegates
  through `ControlSurface` in `src/sofa/dashboard_control.py`; rendered forms use plain POSTs and
  `303` redirects, so no client JavaScript bridge is needed for controls.
- **M3 — metrics, experiments and assistant.** Configurable Chart.js graphs with goal lines and
  event annotations, alarms with their own worker, budget attribution/forecast series, the
  experiment read path over `src/sofa/experiment_report.py`, the browser sidebar frontend to the
  dashboard-managed OpenCode child (POST context updates, SSE replies, confirmed delegated
  writes), and the deferred §3d series. Risk: high — new components and a new event series.

M2 is shipped as described above; M3 remains planned so a reader sees the intended order. The
per-agent steering gap named in the matrix stays a gap until a later phase states how guidance
reaches a running turn.
