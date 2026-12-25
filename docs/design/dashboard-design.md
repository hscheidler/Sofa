# Dashboard design

Status: shipped through M3. `build`, `render`, `make_server` and `serve` ship in
`src/sofa/dashboard.py`. The M1 read slice ships the server-rendered common header with
URL-addressable tab pages (`/`, `/status`, `/inputs`, `/in-progress`, `/completed`, `/inbox`,
`/experiments`, `/settings`), per-request snapshot rebuild through a provider callable, the
paged/filterable `/api/items` read API, `/api/snapshot`, `/transcript/<basename>`, and read panels
derived from the current store/controller/ledger projections. The M2 control slice ships the
`/api/control` route, its delegated start/stop/update/pause/resume/restart/decide/guidance/
retrospective/set-budget actions, per-process origin/CSRF token binding, the Inbox decision and In
Progress item-control forms, and the formatting rules (thousands separators, decimal/currency formatting,
titles instead of ids in tables). The M3 slice ships the dark responsive console theme, locally
vendored Chart.js with a local goal-line/event-annotation plugin and accessible data-table
fallbacks, ledger series and budget attribution/forecast cards, alarm and quality-review panels,
the experiment read path over `experiment_report.summarize`, settings/budget inventory, and the
dashboard-managed OpenCode Assistant sidebar bridge with context updates, SSE replies and
confirmed control proposals. No line number is cited below, for a code pointer or for a document pointer:
each pointer names a file and a symbol or a section heading.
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
decide a gate, deliver step-boundary guidance and edit the ledger pool budget inline. It is an
inspect-and-act console.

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
- **No state on the server.** The handler keeps no session and no writable application database.
  The browser sets only a local `sofa_timezone` cookie so timestamps render in the operator's
  timezone and sends that timezone in the Assistant context; the shipped server holds one
  read-only snapshot mapping in memory and one per-process CSRF token. Durable writes belong to
  delegated entry points on the control slice (`src/sofa/dashboard_control.py` and the
  stores/ledger/controller they call), never to handler-owned state. The serving CLI writes one
  process-status record (`dashboard.json` plus a lock file under the private project state
  directory) for `sofa status` and single-instance enforcement; it is process metadata, not
  application state.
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
- **Configurable charts (shipped in M3):** Chart.js is the chart renderer on pages with
  configurable charts. Version 4.4.7 is vendored locally at `src/sofa/assets/chart.umd.min.js`
  and served by the loopback server at `/assets/chart.umd.min.js` (no CDN or external network
  call); `src/sofa/assets/dashboard.js` loads it only for pages with canvases. Chart.js supplies
  bar, line, scatter and stacked graphs; goal lines and event annotations use the small local
  `sofaOverlays` plugin in `dashboard.js` (configurable per chart through `overlays.goalLines`
  and `overlays.events`), every chart has a type selector, and every canvas is paired with an
  accessible data-table fallback. Assets are loaded at the end of the body in order (not deferred),
  and `dashboard.js` retries a dynamically loaded Chart.js asset and re-renders on `pageshow`, so
  a first page load does not show the fallback while the asset is still loading. Inputs renders
  one-week daily intake line charts for queues and work types. Plain server-rendered SVG is not
  the target renderer for configurable charts.
- **Sidebar agent (shipped in M3 as Assistant):** the sidebar is a browser frontend for an
  OpenCode session managed by the server-side bridge in `src/sofa/dashboard_agent.py`, outside the
  read-only handler. `OpenCodeRunner` tracks the managed OpenCode CLI child, reuses one session
  id until the operator resets it, enables OpenCode's automatic compaction
  (`compaction: {"auto": True}`), and takes its default model route from the registry's `assistant` pool
  (`openrouter/deepseek/deepseek-v4.1-flash-1214`, declared by `assistant_pool` in
  `config/models/models.yaml` and resolved through `model_pools.resolve`); the provider is injected
  into OpenCode from the operator gateway env file or environment key. The assistant has full
  project access (`permission: {"*": "allow"}`, launched with `--auto`) so it can read, edit, write
  and run shell commands, tests and git operations in the checkout like an operator coding session;
  `SOFA_DASHBOARD_AGENT_MODEL` overrides the route and `SOFA_DASHBOARD_AGENT_TIMEOUT` overrides the
  default 3600-second turn timeout. It passes the model name to the UI; its header
  shows that model name (the green status dot alone signals live connection) and bubbles carry
  only message text without user name or date. OpenCode error events (for example a provider
  free-usage limit) surface their message instead of a generic exit-status error. The bridge
  starts/stops with the server lifetime and reports missing-binary state as text. A same-origin
  panel talks to the bridge: every page load/filter change POSTs an allow-listed context update
  (`tab`, `path`, `title`, `filters`, `visible`, `selected`, `timezone`, bounded values;
  secret-like keys are dropped), assistant messages stream over Server-Sent Events at
  `/api/agent/events`, and the agent may propose a control action only as a pending card. A
  delegated write runs only through `/api/agent/confirm` after explicit operator confirmation.
  `POST /api/agent/reset` (the panel's New session button) stops any in-flight turn, clears the
  conversation/proposals/context, and starts a fresh OpenCode session id; `reset` SSE updates
  other open panels. The bridge keeps model credentials and session state server-side and sends
  no credentials to the browser. The panel is always present in the layout (no top-bar toggle
  button). A **New issue** card sits below the Assistant in the sidebar on every tab: its form takes
  a required title and description, requires the control token, and submits `/api/control`
  `create-issue`; the delegate calls `project.file_issue`, creating a trusted internal issue for
  intake (or recording a duplicate occurrence on the existing issue) without leaving the page.
- **Data storage:** the existing work-item store and read-only SQLite ledger. No new database,
  queue, search index or table is added; settlement records the provider-reported request cost in
  an additive nullable `requests.reported_cost` column (older ledgers are migrated with an
  `ALTER TABLE` that tolerates an already-present column, and old readers ignore it). The
  dashboard keeps bounded in-process memoized read projections keyed by the ledger main/WAL file
  stat (and the ledger_dashboard projection cache); no writable application state or durable cache
  is stored.
- **Browser baseline and accessibility:** the shipped console uses a responsive dark theme with
  semantic landmarks, horizontal tabs, keyboard-usable forms, plain tables and escaped text;
  every Chart.js canvas has an equivalent text/table fallback. No browser version matrix is
  pinned yet.

## Reused read paths

The dashboard adds no new data access. It calls the paths the project already has and treats them
as its only source of truth.

- `report._ledger`, `report.ledger_dashboard` and `report._table` in `src/sofa/report.py` — the
  existing read-only SQLite ledger accessor, the M3 narrow read-only projections (daily series,
  step/item attribution, provider costs, recent events, pool state) and the markdown table helper.
  The shipped snapshot reads ledger and recent-run figures through `report._ledger`, reads M3
  metrics through `report.ledger_dashboard`, and renders text tables through `report._table`. The
  fuller printed-report rollup `report.build` exists in the same module; future dashboard panels
  should continue to prefer it where its projection matches.
- `summarize` in `src/sofa/experiment_report.py` — the experiment checkpoint summarizer used by
  the Experiments tab; checkpoints are discovered under `.sofa/experiments/` or
  `.sofa/experiment.json` and damaged files are shown as error rows.
- `cached` in `src/sofa/provider_budget.py` and the quality state under `.sofa/quality/` — the
  last provider budget (refreshed at dashboard and controller startup, including OpenRouter account
  credits when the key sets no limit) and the daily quality-review summary are read without
  per-request network access. Provider-budget blocker messages name the provider (`provider openrouter
  budget-exhausted`) and distinguish a Sofa ledger hard-limit pause (`sofa ledger
  budget-exhausted`, with spend/limit and the provider's separate credit) from a provider budget
  fault; controller fault logs carry the provider field.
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
| `/assets/<name>` | `GET` local static asset from the fixed allow-list (`dashboard.css`, `dashboard.js`, `chart.umd.min.js`) | `src/sofa/assets/` via confined lookup in `src/sofa/dashboard.py` | shipped M3 |
| `/api/agent/state` | `GET` JSON: sidebar messages, proposals, context and busy/closed state | `DashboardAgent` in `src/sofa/dashboard_agent.py` | shipped M3 |
| `/api/agent/events` | `GET` Server-Sent Events: sidebar state, message, proposal, context and status events | `DashboardAgent` SSE stream in `src/sofa/dashboard_agent.py` | shipped M3 |
| `/api/agent/context`, `/api/agent/message`, `/api/agent/confirm`, `/api/agent/reset` | `POST` JSON with the control token: allow-listed page context update, operator message, explicit proposal confirmation/rejection, or fresh-session reset that clears the conversation | `DashboardAgent` in `src/sofa/dashboard_agent.py`; confirmed proposals delegate through `ControlSurface` | shipped M3 |

**Freshness rule (implemented for M1):** each page and API request rebuilds the snapshot from the
store, controller and ledger instead of serving one captured launch-time mapping. `serve` and
`make_server` accept either a mapping (tests/static callers) or a zero-argument provider callable;
the CLI passes a provider that opens the read-only `serving()` seam and calls `dashboard.build`, so
each page, `/api/snapshot` and `/api/items` request sees current state without mutable handler
state. `/transcript/<basename>` is the transcript read: it resolves one plain filename directly
under `<state_dir>/steps`, not a caller path and not a ledger id. A ledger-id-addressed transcript
lookup, if needed for Inspector navigation, belongs to a later read projection and is a gap below.

Method and error contract: an unknown path answers `404`; a non-`GET` request to a read route or
a non-`POST` request to `/api/control` or an agent write route answers `405` with an `Allow`
header (`GET` for read routes, `POST` for control/agent writes), and there is no catch-all. A
control or agent request with a bad/missing token or a foreign `Origin` answers `403`; malformed
JSON, missing `action`/`reason` and delegate refusals answer `400` with
`{"ok": false, "error": ...}`. Every validation rejection happens before any delegate is called.
The sidebar bridge is optional; when no agent is configured its routes answer `503` while the
rest of the console remains available.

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

- **Start (stable port):** `sofa dashboard` serves the loopback page manually on the stable
  project port `8787` by default (override with `--port` only when needed); it prints the URL and
  runs until interrupted. `sofa dashboard --json` prints the snapshot and exits without starting
  a listener. No daemon mode or OS autostart is designed.
- **Status and single instance:** the serving process writes its pid, port, URL and start time to
  `dashboard.json` in the private project state directory and holds `dashboard.lock`; `sofa status`
  includes a `dashboard` block (`state`, `pid`, `port`, `url`, `started_at`). A second launch for
  the same project is refused with the running pid/URL instead of racing the port or picking a
  random port; a stale record from a dead process is ignored. The lock releases automatically if
  the process dies.
- **Stop:** `Ctrl-C` closes the listener (`serve` uses `server_close`) and removes the state
  record. The shipped slice has no daemon mode, OS service unit, auto-start or background zombie
  supervisor.
- **Independence and portability:** the process is platform-independent Python and does not need
  the Sofa controller or an OS-specific runtime. OS-service packaging, boot autostart and port
  persistence beyond the stable default are out of scope unless the manual CLI requirement changes.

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
named Python entry point, never a shell string and never text a model wrote. Start, stop, update,
restart and resume reach the controller and the ledger directly, and a launch they trigger is the
one `launch` in `src/sofa/controller.py` performs, not a command assembled from the request body.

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
| `start` | `launch` in `src/sofa/controller.py` — start a stopped controller |
| `stop` | `stop_controller` in `src/sofa/controller.py` — a graceful drain |
| `update` | `stop_controller` in `src/sofa/controller.py`, deploy sync/install in `src/sofa/deploy.py`, then `launch` in `src/sofa/controller.py` — drain, deploy the latest build, start the controller, and re-exec the dashboard process so it serves the freshly installed code |
| `restart-dashboard` | re-exec the current dashboard process after the response is sent — picks up newly installed code without stopping the controller |
| `pause` | `pause` in `src/diwan/__init__.py` — the ledger `pause`; the handler passes the operator's reason only |
| `resume` | `resume` in `src/diwan/__init__.py` — the ledger `resume`, called only when `paused_reason` reports `operator pause`, so the console lifts the pause it set and no other |
| `restart` | `stop_controller`, then `launch`, both in `src/sofa/controller.py` — drain, then relaunch |
| `decide` | `decide` in `src/sofa/decisions.py` — the operator `decide` entry point; the answer is the operator's own text |
| `guidance` | `record_operator_guidance` in `src/sofa/decisions.py` — records steering guidance on the work item for delivery at the next step boundary |
| `retrospective` | `request_operator_retrospective` in `src/sofa/decisions.py` — records an observer-retrospective request and optional human retrospective for the next step boundary |
| `create-issue` | `create_issue` in `src/sofa/dashboard_control.py`, calling `file_issue` in `src/sofa/project.py` — files one trusted internal issue for intake from the sidebar card's required title and description, reusing an existing issue when the text already matches |
| `set-budget` | `set_budget` in `src/diwan/__init__.py` — sets the project pool soft/hard budget from a positive USD amount, records a budget event, and clears a stale ledger `budget-exhausted` pause when the new hard limit covers settled spend; provider, unreconciled-request and operator pauses stay intact |
| `set-pool-parallel-tasks` | `set_parallel_tasks` in `src/sofa/pool_settings.py` — persists one editable model pool's configured Sofa task parallelism in the operator binding, bounded by the provider's `max_parallel_requests`; the assistant pool is fixed at one task |
| `set-gateway-optimizer` | `set_optimizer` in `src/sofa/gateway_optimizer.py` — persists `gateway_optimizer` (`speed` or `cost`) in the project's `.sofa/project.json` |

`create-issue` requires nonempty `title` and `description` instead of a `reason`; the other control
actions keep their existing validation. The New issue card is rendered in the sidebar below the
Assistant on every tab, so creating an issue is available from the console without visiting another
page.

The System Status controls expose only the lifecycle choices an operator needs: the Controller
controls card lays two matching Start/Stop and Update sub-cards horizontally side by side with
aligned headings and full-width one-line optional Reason inputs that fill the remaining horizontal
space. Start/Stop controls the controller only; the dashboard process stays up. Reasons are optional
for Start/Stop/Update/restart-dashboard. Pause/resume and restart remain accepted by
`/api/control` for API compatibility, while the console UI no longer shows them. `update` resolves the shipped installer
through `src/sofa/deploy.py` (the importable top-level module or the checkout's
`src/install/install.py` fallback) and ships `install.py` beside the installed library. A graceful
stop reports `state: draining` in `sofa status` while workers drain, then `state: stopped`; the
console shows `controller draining` in the top bar instead of hiding the shutdown in progress.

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

The shipped console has a dark responsive glass theme in `src/sofa/assets/dashboard.css`, a
common server-rendered header with a horizontal tab list and a persistent controller-status
signal visible on every tab, URL-addressable Python tab pages, configurable Chart.js panels with
local goal lines/event markers and accessible data tables, and a persistent Sofa Assistant
sidebar. The console fills the available viewport width without a fixed page max-width, and the
assistant column expands with wide windows (`clamp(430px, 38vw, 820px)`) so long replies stay in a
readable aspect ratio. M2 ships controller controls on System Status, waiting-decision forms on Inbox,
guidance and retrospective forms on In Progress, and plain POST controls (forms POST directly to
`/api/control`). M3 ships all read panels below plus the sidebar bridge; future write-capable
screen edits (settings mutation, inline item editing, alarm worker channels) remain out of scope
for this slice. Enumeration filters are dropdown selections, never free-text boxes.

- **Formatting, sorting and time (shipped):** numeric table cells are right-aligned with tabular
  figures and thousands separators; decimal values are aligned by right-aligned tabular digits;
  currency uses a `$` prefix with two fractional digits normally and up to four when token-cost
  precision requires; tables show the title and never task or issue ids as visible content
  (ids carry only hidden form fields or API keys). Data-table headers are sort links: the current
  column shows an arrow/`aria-sort`, clicking it toggles ascending/descending, and clicking
  another header sorts by that column. Timestamps render in browser-local time: `dashboard.js`
  reads `Intl.DateTimeFormat().resolvedOptions().timeZone`, stores it in `sofa_timezone`, sends it
  to the Assistant context, and localizes every `<time data-timestamp=...>` element.

- **Current System Status (shipped):** controller running/draining/stopped/unreachable chip in
  the top bar on every tab, metric cards for work items, in-progress/waiting, done/failed runs,
  ledger spend, remaining provider budget and runway, open alarms, code-review progress and
  throughput; Controller controls card split horizontally between aligned Start/Stop and Update
  sub-cards, with full-width one-line optional Reason fields and horizontal actions (drain, deploy
  latest build, start — no pause/resume); daily spend/outcome chart with burn goal line and ledger event markers;
  queue/step charts; provider mix chart; Active steps table with title/type/step only (no
  transcript); recent runs with titles; alarms card; live snapshot tables. The former
  hero/Live Operations box is removed; navigation is in the tab header.
- **Inputs (shipped):** dropdown enumeration filters for queue/step/type/priority (no status
  filter; only open items appear here), one-week daily intake line charts for queues and work
  types, filtered/paged input list sorted by the system's execution order (priority, started
  issue, age, attempts; sortable headers override), actual next step shown, and a snapshot of
  input queues. Priority values render consistently as `0-urgent`, `1-high`, `2-normal`,
  `3-low`, `4-backlog` in charts, tables and filter options while sorting numerically by the
  rank prefix. The `waiting` column shows the count of open tasks blocked by that item (tasks
  waiting for it to finish), not a boolean self-waiting flag. Inline item editing is deferred to
  its own audited write delegate.
- **In Progress (shipped):** step/type/priority/model dropdown filters (no always-single status or
  queue filter), priority/step charts, filtered/paged in-progress list without status or queue
  columns, with the configured upstream model shown instead of historical gateway aliases (for
  example `subquadratic/subq-savant-1.5` and `deepseek/deepseek-v4.1-flash-1214`, never `strata`),
  clickable table rows opening an item-detail popup with title, description, metadata, previous-step
  comments, history, next step and linked items; the popup's guidance section adds operator
  comments/instructions for the next step boundary, updates priority, reopens a closed item, and can
  request an observer retrospective (delivered at the next step boundary), plus active-step visibility.
- **Completed Work (shipped):** outcome summary matching `sofa report`'s closing-reason counts
  (`abandoned`, `done`, `duplicate`, `fixed-directly`, `not-a-defect`, `not-reproducible`, `other`,
  `superseded`) and recomputed for the selected hierarchy and time window; outcome chips are
  filter-shortcut links (clicking one toggles the closing-reason filter); a hierarchy toggle
  switches between issue-level entries (the report's source issues) and tasks/chores, and a time
  dropdown filters closed work to the last hour, last day or last week; dropdown filters cover
  closing reason/type/priority only (no queue/step/status), with a completed table showing title,
  priority, local closed time, closing-reason category plus raw detail, parent issue and parent
  task progress (`completed/total done, left`) and sortable headers. Spend charts show the last
  seven days as daily stacked bars segmented by model (per model and per workflow step), plus a
  daily spend/outcome line chart, throughput, waste/retry counts, spend per closed run, age
  summary and item-level cost rows; revert/coverage/follow-up series still lack a recorded field
  and remain deferred below.
- **Inbox (shipped single decision inbox):** one card per waiting decision ordered by deadline;
  each card summarises Current situation, Problem to solve, Question, keeps a compact relative
  deadline (`7days`), and shows a Recommendation with justification and its source badge
  (`Referee` when referee history exists, otherwise the recorded assessment suggestion). Cards
  have Approve/Deny/Revise forms delegated through `/api/control` with no actor input or owner
  column (local single-operator console); approving without an actor resolves the decision's
  owner inside the delegate. The duplicate waiting-items list is removed. Richer blocked-work
  ordering, reminders/escalation and multi-channel delivery remain deferred.
- **Experiments (shipped read path):** checkpoint summaries over `experiment_report.summarize`
  showing measures, accepted merges, spend, unfinished/parked counts, quality cohorts and
  sample-size/run detail, with damaged checkpoints reported as error cards.
- **Settings (shipped; ledger budget and gateway optimizer editable):** paths/project table including the normalized git remote URL; a `gateway optimizer` dropdown in Paths and project with `speed` (default) and `cost`, submitting `/api/control` `set-gateway-optimizer` to persist the project setting used for OpenRouter request routing;
  a dedicated Provider and pool budgets card with provider/pool, budget, current spend, remaining
  budget, remaining time and state columns for each registered provider and the Sofa ledger pool:
  the local `strata` provider is shown with an unlimited/unmetered budget, unlimited remaining
  budget, zero current spend and `unmetered` state; the Sofa ledger pool state shows `—` when not
  paused and the pause reason when paused; a separate Model pools card listing each
  registry pool (planner/controller checks, classification/decision/implementation/verification,
  Assistant) with provider before configured model, model names without the provider prefix
  (historical aliases resolve to their actual upstream models, e.g.
  `subquadratic/subq-savant-1.5` and `deepseek/deepseek-v4.1-flash-1214`, in both configured
  model and member lists), fixed-decimal decimal-aligned list-price costs per million
  input/output tokens, the compact `max Task` column (tooltip: maximum parallel requests based on
  provider limits), and the compact `Task` column (tooltip: configured parallel tasks in Sofa;
  inline editable for multi-task pools and fixed at 1 for the assistant pool);
  provider spend chart/table with billing-provider labels, the actual model for every model
  that contributed during the current month (registry `model_history` matches settled route rates
  for retargeted ids such as `strata`, keeping local unmetered entries like
  `strata · qwen4-35b-a3b-compact` at $0 and historical hosted entries such as
  `openrouter · qwen/qwen4-35b-a3b` separate instead of calling the shared id an OpenRouter model),
  current-month requests/tokens/fixed-decimal cost columns using provider-reported
  request cost when the ledger recorded it (falling back to the declared-rate cost for older rows),
  and no line-chart option on the categorical provider/model chart. The Sofa ledger pool budget
  is an inline editable field: clicking its `$80.00` value opens a `$` input with inline cancel
  (`✕`) and OK (`✓`) buttons, submitting `/api/control` `set-budget` and reloading the updated
  budget, remaining budget and state. Chart cards align with the other cards (no user-agent
  figure margins). The project configuration inventory is removed. Mutation of provider budgets,
  models and workflow graphs still has no write contract.
- **Assistant sidebar (shipped M3 bridge + UI):** the always-visible Sofa Assistant browser panel
  for the server-managed OpenCode session in `src/sofa/dashboard_agent.py`. It answers operator
  questions using the registry `assistant` pool route
  (`openrouter/deepseek/deepseek-v4.1-flash-1214`), receives automatic allow-listed page-context
  updates on load/filter changes, streams replies over SSE, shows the active model name beside a
  green connection dot, renders bubbles without user names or dates, and puts proposed control
  actions in confirmation cards; only an explicit confirmation delegates a write through
  `ControlSurface`. Proposal actions are allow-listed and rejected proposals make no call. The
  assistant has full workspace access through the OpenCode tools (`read`/`write`/`edit`/`bash`/
  `glob`/`grep`/`list` and the rest), so it can inspect the repository and carry out coding,
  testing and git work directly, while dashboard control actions still use confirmation cards.
  OpenCode's per-request `step_finish` cost and token events are recorded through the ledger as
  settled assistant requests under the `dashboard-assistant` item, so assistant usage appears in
  Provider spend, model attribution and ledger pool spend. OpenCode automatic compaction bounds a
  long-running session using OpenCode's own mechanism; the New session button resets the
  conversation and starts a fresh OpenCode session id.
  OpenCode error events surface their actual message. It is named Assistant rather than Copilot to
  avoid trademark confusion.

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
- **Pagination and selection (shipped).** List screens use server-side page/filter query
  parameters, with page and filter state in the URL even for the current hundred-item scale.
  Pagers show arrow links for previous/next (disabled spans at the ends) around a numbered window
  of at most 10 pages with the current page near the center (`< 15 16 17 18 19 20 21 22 23 24 >`
  for page 20 of 25); the current page is marked `aria-current="page"`. A "Show <select> items
  per page" popup selects 10 (default), 25, 50 or 100 items per page, resets to page 1, and
  preserves active filters, sort and hierarchy parameters.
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
   every page/API request while keeping the handler stateless. The M3 ledger projections use
   bounded narrow reads and an in-process stat-keyed read cache (main+WAL) to keep responsive
   refreshes; async panel loading is not needed for the current scale.
3. **Scale beyond hundreds of tasks.** List screens are paginated/filtered from the start, but
   historical time-series storage and aggregation for thousands of tasks or long ranges still
   need a separate design; large lists are never serialized whole into one HTML page. Recent
   series read a bounded run tail; a dedicated series store remains M4+ if needed.
4. **Vendored Chart.js and offline assets (shipped).** Chart.js 4.4.7 is pinned locally at
   `src/sofa/assets/chart.umd.min.js`; `dashboard.js` supplies the small local goal-line/event
   overlay plugin, per-chart type controls and text/table fallbacks. Local CSS/JS/assets are
   copied by `install.py`; the handler keeps its no-outbound contract and the frontend has no
   external runtime dependency.
5. **Browser Back, filter state and action replay.** Tab and filter state are URL-addressable;
   rendered control forms answer `303` to the local previous page so refresh/Back do not replay
   writes, while JSON API callers receive `200`. Non-idempotent agent proposals stay pending
   until an explicit confirmation call.
6. **OpenCode Assistant sidebar bridge (shipped M3).** `src/sofa/dashboard_agent.py` owns the
   allow-listed context schema (`tab`, `path`, `title`, `filters`, `visible`, `selected`, bounded
   values), SSE event stream, managed OpenCode runner/session tracking, and confirmation-only
   proposal execution. Its default model is the registry assistant pool route, whose provider key
   is read server-side from the dashboard environment or the operator gateway env file; still
   open: session retention across dashboard restarts and multi-client session sharing.
7. **Screens and read projections (shipped read panels).** System Status, Inputs, In Progress,
   Completed Work, Inbox, Experiments and Settings render M3 projections. Fields still not
   recorded remain deferred: per-agent/model concurrency state, review success-rate series,
   revert/coverage/follow-up history, queue-wait age series, and alarm channel delivery.
8. **Service packaging.** Decided for the MVP: manual `sofa dashboard` start on the stable project
   port and Ctrl-C stop, with single-instance enforcement and the dashboard status record under
   the private project state directory. OS service/autostart, port persistence beyond the stable
   default, log rotation and launch at boot are deferred unless the requirement changes; packaging
   across Windows/Linux/macOS is not verified.
9. **Route error and concurrency semantics.** The handler answers `405` for the wrong method on a
   known route and `404` for an unknown path; the loopback HTTP server handles connections in
   threads with no shared request state, while write-action concurrency against the controller and
   ledger is delegated and relies on the delegates' own guards.
10. **Alarms, graphs, event annotations and experiment read path (shipped read panels).** The
    dashboard reads alarm work items and ledger events for markers, and summarizes experiment
    checkpoints through `experiment_report.summarize`; the separate alarm channel worker with
    delivery/silencing policy remains a later component.
11. **Budget attribution and audit rules (shipped read projections).** Per-step and per-item
    ledger spend, provider/model cost, daily burn and budget runway are projected read-only via
    `report.ledger_dashboard`; subscription token distribution across periods and forecast curves
    remain deferred to a recorded period-series design.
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

The read slice, the action slice and the M3 presentation/agent slice are independent, so rollback
is per slice. Removing the read routes and `serve` restores the prior CLI-only dashboard
(`build`/`render` and `sofa dashboard --json`), with no persisted format change.
Removing the `/api/control` route, `src/sofa/dashboard_control.py` and its delegation is a
separate rollback: it removes the action surface and leaves the read pages untouched, because
every action already exists as an entry point with its own callers. Removing
`src/sofa/dashboard_agent.py`, the `/api/agent/*` routes and the sidebar panel returns the read
pages to a no-sidebar console; removing `src/sofa/assets/*`, `src/sofa/dashboard_m3.py` and the
M3 rendering falls back to the M2 tables. The additive nullable `requests.reported_cost` column
is ignored by older readers; no destructive migration or ledger-record rewrite is required.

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
| §3 configurable graphs: bar, line, scatter, stacked or absolute | met | M3 ships local Chart.js charts with a per-chart type selector (line/bar/doughnut) and data-table fallbacks; scatter/stacked variants remain supported by the same Chart.js layer as data panels add them |
| §3 goal lines and thresholds on graphs | met | local `sofaOverlays` plugin draws configurable goal lines per chart (daily burn goal line on the spend chart) |
| §3 long-term graphs show configurable events | corrected | M3 annotates ledger events (alarm/budget/operator/model-held/resumed) as dated markers on the recent series; long-term event/read-model series storage remains deferred |
| §3 per-project dashboards; team or global level open | met | one console per project/state directory; the team and global level stays open as the requirement states |
| §3 events on graphs: model changes, skill version changes, experiment start and end | deferred | same missing event series as the annotations row; owner: M3 metrics work item |
| §3 filter by process, step, skill, model and time range; drill down to items and step runs | deferred | the shipped snapshot has only aggregate counts plus confined transcript files; filterable item lists, time ranges and graph drill-down need a read projection owned by M1/M3 |
| §3 alarms: severity, configurable channels, silencing, automatic issue (requirements line 374) | corrected | the automatic issue open conflicts with the handler's `no writes` limit; the existing alarm/controller path owns issue creation, and M3 ships a read-only severity/silence/alarm panel; configurable channel delivery remains deferred |
| §3 budget per task step; issue and task sums; waste; subscription cost distributed by tokens; period estimate | corrected | M3 ships read-only daily series, per-step and per-item ledger spend, provider/model cost, waste/retry counts and budget runway forecast via `report.ledger_dashboard`; subscription token distribution across periods and a multi-period forecast curve remain deferred |
| §3a count per priority | met | M3 metrics project item counts by priority and render a priority chart on In Progress; queue/step counts remain on Status |
| §3a estimated cost per priority | deferred | M3 ships per-step/per-item and provider cost; priority attribution of ledger requests is not recorded, owner: M4 metrics work item |
| §3a age of waiting issues and tasks | corrected | M3 projects current open-item average/maximum age; periodic age history over time remains deferred |
| §3a blocked work: dependency, gate or human, with waiting time | corrected | Inbox projects waiting decisions and waiting items; dependency-blocked per-item waiting-time history still has no recorded series |
| §3b budget use | met | shipped snapshot exposes ledger spend, done, failed, retries and failure classes from the read-only ledger reader |
| §3b success rate of code reviews | deferred | no review-outcome aggregate is verified in the shipped read path; owner: M3 metrics work item over ledger/decision records |
| §3b running agents per project, queue and model, with concurrency limits, retries and rate-limit status | deferred | shipped snapshot lists active-step issue/log paths and controller state only; per-queue/model cuts, limits, retry-in-progress and rate-limit status need a controller-status projection owned by M1/M2 |
| §3b budget forecast: spend rate against budget remaining | deferred | needs a spend-rate series over a period; no recorded rate field is verified; owner: M3 metrics work item |
| §3b bottleneck (Theory of Constraints) | deferred | a bottleneck verdict needs queue wait time measured over a period; the ledger records no such series, so the read panels show single-point age only; owner: M3 metrics work item |
| §3c look at a running agent and enter steering guidance | corrected | inspection is met by active-step descriptors, `/transcript/<basename>` and the M3 sidebar; M2 records guidance on the item through `record_operator_guidance` and carries it at the next step boundary; mid-turn injection remains the steering gap |
| §3c inspect past steps | met | shipped `/transcript/<basename>` serves one confined plain-text step transcript from `<state_dir>/steps`; active-step descriptors name the log path |
| §3c trigger observer retrospectives, leave a human retrospective | met | M2 ships the `retrospective` control action (`request_operator_retrospective`) and carries the request plus optional human retrospective in the next step prompt; a separately scheduled observer step remains M4 |
| §3c pause, stop or restart a running agent | met | M2 ships `/api/control` with delegated lifecycle actions; the System Status controls expose vertical Start (when stopped) and Stop/Update (when running), while pause/resume and restart remain API-compatible |
| §3d tasks and issues per priority per hour, day, week, month | deferred | no historical rollup exists in the shipped read paths; owner: M3 metrics work item |
| §3d waste reporting at issue level | deferred | report has failed/transient counts but no issue-level rework/waste cost projection; owner: M3 metrics work item |
| §3d dollars per issue, workflow and task | deferred | ledger cost is read only by provider/model; per-issue/workflow/task attribution needs an M3 projection |
| §3d age of issue per period | deferred | issue open/close timestamps exist, but no period-age series is computed or exposed; owner: M3 metrics work item |
| §3d bad changes: reverts | deferred | no revert field is recorded and verified; owner: M3 metrics work item |
| §3d unit test coverage | deferred | no recorded coverage field is verified; owner: M3 metrics work item |
| §3d time from intake to merge, and the share of merged changes that later needed a fix | deferred | no verified field pair for intake time and later fix; owner: M3 metrics work item |
| §3e running and completed experiments with measures, sample size and result | met | M3 ships the `/experiments` read path over `src/sofa/experiment_report.py`; checkpoints under `.sofa/experiments/` render measures, accepted merges, spend, sample/run counts and quality cohorts |
| §4a Inbox for operator input: ordered questions/approvals, consequences, owners, deadlines, reminders, channels, recorded answers | corrected | M2/M3 ship one deadline-ordered decision inbox with situation/problem/question/recommendation cards and one-action `decide` through `/api/control` (no actor or owner columns until multiuser auth exists); reminders/escalation, multi-channel adapters and richer blocked-work ordering remain deferred |
| §4b Explore the system in a model conversation; sidebar agent | met | M3 ships the always-visible Assistant sidebar and `src/sofa/dashboard_agent.py` bridge with allow-listed page-context POSTs, SSE replies and operator-confirmed delegated control proposals; credential placement beyond the operator CLI environment remains a deployment note |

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
- **Stage 4 — Remaining screens (shipped in M3):** System Status, Inputs, In Progress, Completed
  Work, Experiments and Settings now render their M3 read projections, charts, budget cards,
  alarms and settings inventory. Remaining write-capable screen edits (settings mutations and
  inline item editing) are deferred to their own audited delegates; long-range event series stay
  deferred.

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
- **M3 — metrics, experiments and assistant (shipped).** Vendored Chart.js graphs with local
  goal lines and ledger-event annotations, read-only alarm/quality panels, budget attribution and
  forecast series via `report.ledger_dashboard`, the experiment read path over
  `src/sofa/experiment_report.py`, the settings/budget inventory, and the browser sidebar bridge
  in `src/sofa/dashboard_agent.py` (allow-listed context POSTs, SSE replies, confirmed delegated
  proposals). Risk: high — new components and a new event series. A standalone alarm-channel
  worker and long-range metric series storage remain later work.

M2 and M3 are shipped as described above. The per-agent steering gap named in the matrix stays a
gap until a later phase states how guidance reaches a running turn.
