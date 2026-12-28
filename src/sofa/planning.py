"""M1.3 evidence contracts and replayable Store projections for metered runner steps."""

import hashlib
import math
import re
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .activity import activity
from .checks import _is_shell_command
from .model_values import canonical_enum
from .storage import StoreError
from diwan import Refused, encode


# Unit-test discovery is external; this module never collects tests.
# tests/test_suite_integrity.py guards the configured discovery: the pattern over the top
# level of tests/, plus an ast scan for a unittest case and for a test holder no unittest runner
# collects, in each collected module.
# Coverage below the top level is out of scope there, stated in that file's docstring.
PLANNING_PROCESSES = {"internal-intake", "internal-defect", "unreproducible", "enhancement",
                      "imported-refactoring", "imported-ktlo", "improvement-review",
                      "self-improvement", "operations-planning"}
CLASSIFY = ("Return assessment with keys impact, likelihood, severity, change_risk, reversibility, "
            "cost_band, priority, source_trust, evidence_strength, disposition (project vocabulary keys), "
            "value, basis, rollback (evidence strings), performance_only (boolean), measurement "
            "(runner observation's measurement reference or null), scope_changes_cost (boolean). performance_only means the "
            "ONLY benefit is making an EXISTING workload faster or preserving its throughput. A new way to "
            "measure or report performance is a capability, not a claim that the workload will get faster. "
            "Distinguish the two before applying the backlog override. Cite supplied observations in basis. "
            "Resolve every factual or implementation-choice question yourself from the work item, repository, "
            "tests, history, project memory and project rules. Pick the best-supported ratings and scope, and "
            "record the rejected alternative and why it lost in basis or evidence. Return disposition assessed "
            "(or not-worth-it when the measured-value rule applies); do not return clarification-needed or "
            "evidence-needed. Those are only for an operator-owned product decision, never for code facts, "
            "test coverage, cost-band tradeoffs, or internal design choices.")
# The finding shape shared by the self-improvement steps: one array the projection turns into one item per
# distinct finding (keyed by kind and key), so neither step invents its own vocabulary.
FINDING_SHAPE = ("Return findings: array, possibly empty; each has kind, step, key, title, body, evidence and "
                 "count (how many times the run saw it). The key is stable for the same finding across runs. ")
CONTRACTS = {
    "dedupe": "Return decision unique, duplicate or unresolved; evidence. The candidates are the closest "
              "matches by wording, not every issue: unique is right when none of them is the same work. For "
              "duplicate give original (one candidate ID); for unresolved give question. Similar text alone is "
              "not evidence.",
    "reproduce": "Report status and evidence from the runner-supplied observation, not an imagined execution.",
    "bisect-blame": "Return decision blamed or not-determinable. When blamed, name the introducing change (id or "
                    "revision) and its attribution (introduced, newly-exposed or pre-existing-unrelated), with the "
                    "evidence; otherwise give the bounds you reached and why.",
    "assess-finding": "Return the finding-record fields impact, likelihood, evidence-strength, source-trust and "
                       "disposition (from the project vocabulary), check (the check that would decide whether this "
                       "target is affected and where it runs) and risk (the impact x likelihood read against the "
                       "criteria).",
    "group-updates": "Return groups: array; each names the rule that formed it, its cost band, and tasks: array of "
                     "{title, description, criterion, check}. A task with no checkable criterion is a gap to report.",
    "group-operations": "Return members (array of supplied open operations task IDs whose changes touch the same "
                        "code area as this task; may be empty), touchpoints (array of repo-relative paths for the "
                        "combined change), and evidence (nonempty text naming the shared area). Group only tasks "
                        "whose changes overlap the same files or component so one implementation can satisfy them "
                        "together. Do not invent task IDs or merge unrelated areas to reduce queue size.",
    "generate-refactoring": "Return refactorings: array; each has the issue, its tasks (work description, criterion, "
                            "check), its cost band, and the cost removed with the measurement window it rests on.",
    # §1j heatmap and §1g review scans. Declared here so a model step in the profile always has a registered
    # contract; the scans themselves are not dispatched in this build (no trigger engine, no compute-heatmap).
    "rank-quality-areas": "Return areas: array in rank order; each has the area (module or path the heatmap "
                         "scored), its score, the evidence behind it (defect fixes, open defects, change history, "
                         "smell maps) and why a review of it is worth the scan now. An area with no evidence is a "
                         "gap to report, not a rank.",
    "select-review-skill": "Return skill (one review perspective from review_skills), the area it is chosen for, "
                           "and the evidence that picks it over the other perspectives. A perspective name that "
                           "the profile does not bind is a gap to report.",
    "review-quality-area": "Return findings: array; each names the issue, its location (path plus symbol or "
                           "content; file:line is a hint only), the evidence that shows it, its severity and the "
                           "check that would decide whether it is real. A finding with no deciding check is not "
                           "reported.",
    "monthly-cross-cutting-review": "Return findings: array; each names one quality issue spanning areas (a "
                                   "duplicated rule, a drifting contract), the areas it touches, the evidence and "
                                   "the check that would decide it. An issue confined to one area belongs to the "
                                   "area scan, not here.",
    "file-quality-issue": "Return issues: array; each has a title, a description, the work class (refactoring, "
                          "defect or operations), the evidence and the checks that would make it done. When the "
                          "problem is already filed, return no issue and name the item that covers it.",
    "generate-retrospectives": "Return findings: array; each names one observed inefficiency or model-usability "
                               "signal, the step run it came from, and its evidence.",
    "review-retrospectives": "Return issues (array of grouped friction findings with title, description, "
                             "work_class, memory_ids, existing_issue and update), remove (array of addressed "
                             "retrospective memory ids), and evidence.",
    "diagnostic-coverage": "Return tasks: array, possibly empty; each has title, description, assessment "
                           "(same as classify), criteria (see below), gap (one recorded diagnostic gap, copied "
                           "or quoted from reproduction.diagnostic_gaps). Every diagnostic task is operations "
                           "work, so its assessment impact is indirect. "
                           "Each criterion has id, kind executable, check, expected, artifact. " + CLASSIFY,
    "classify": CLASSIFY + " Use disposition not-worth-it when expected benefit is below the measured "
                "runner value_threshold overhead floor for the estimated work; that item parks in "
                "low-value-candidates for periodic grouping instead of scheduling.",
    # Maintenance work has no customer-facing result, so its customer value is indirect and the impact
    # rating is fixed. Stating it here stops a model choosing a customer-impact value the assessment
    # rejects, which otherwise spends every corrective attempt on the same refusal.
    "classify-indirect": CLASSIFY + " The work_class is refactoring or ktlo, whose customer value is "
                         "indirect, so assessment.impact is indirect. Use disposition not-worth-it when "
                         "expected benefit is below the measured runner value_threshold overhead floor for "
                         "the estimated work; that item parks in low-value-candidates for periodic grouping.",
    "define-done": "Return design (text) and criteria: a nonempty array of {id,kind,check,expected,artifact}. "
                   "kind is executable or checklist. Include the original reproduction sensor when present. "
                   "A design that adds a caller-visible subcommand needs an executable criterion that runs "
                   "that subcommand; a checklist or --help-only criterion does not run it. "
                   "A criterion may carry an optional revision (a full 40- or 64-hex commit sha) recording the revision its "
                   "check was pinned to; the pin is recorded with the criterion but not yet enforced by "
                   "run_criteria, which still runs the check in the candidate tree. Name each criterion's "
                   "artifact by path plus symbol, content or section; line numbers are hints only because "
                   "parallel changes move them. An executable criterion's expected states the pass condition "
                   "- exit 0, the full unfiltered suite, zero failures, no new diagnostic - and never an "
                   "absolute suite count, which drifts with every added test; quote a count only as a "
                   "counter-example, never as the expected result. The runner records the counts, so the "
                   "prose never pins one.",
    "plan-tasks": "Return tasks in dependency order: each has key, title, description, criteria "
                  "(nonempty list of issue criterion IDs), touchpoints (list), depends_on (earlier task keys). "
                  "Cover all criteria; order tasks that touch the same file. Do not redefine the criteria.",
    "review-file-memory": "Return promotions (array, possibly empty, of complete work-order groups: each has "
                          "title, description and observations: nonempty list of supplied observation IDs), "
                          "stale (array of observation IDs that are stale, duplicate, already fixed or not worth "
                          "doing), and evidence (nonempty text naming what was checked at this revision). Every "
                          "supplied observation ID appears at most once across promotions and stale; omit "
                          "observations that are neither promoted nor stale so they remain in memory for a later "
                          "review, and do not list them merely because they were not selected. Promotion "
                          "description carries the evidence and affected paths. Use runner value_threshold as "
                          "the measured overhead floor; no promotion is a valid answer.",
    "review-low-value-candidates": "Return groups (array, possibly empty, of complete work-order groups: each "
                                   "has title, description and candidates: nonempty list of supplied candidate "
                                   "IDs), and evidence (nonempty text). Every candidate ID appears at most once "
                                   "and only when the related candidates together clear value_threshold; the "
                                   "groups become refactoring intake issues and consumed candidates close.",
    "understand-problem": "Return problem: the real problem behind the request, not just its proposed solution, "
                          "with the request's goal, evidence and any deciding question.",
    "scope-check": "Return in_scope (boolean), reason and evidence. An internal out-of-scope item names the scope "
                   "change to ask the product owner; an external one closes with an explanation to the reporter.",
    "design": "Return design (text): the chosen approach, the alternatives considered with why each was rejected, "
              "and the risks and trade-offs it accepts.",
    "scan-retrospectives": FINDING_SHAPE + "Scan the published retrospectives: one finding per observed "
                           "inefficiency or model-usability signal, keyed so a later run over the same "
                           "retrospective is the same finding. A retrospective field answered none carries no "
                           "finding.",
    "compare-actual-to-estimate": FINDING_SHAPE + "Compare what a run cost against the cost band it was "
                                  "estimated at: one finding per band missed, with the observed cost as "
                                  "evidence.",
}


# Metadata keys the runner writes back while a step runs or when it publishes. A concurrent projection —
# for example one item's dedupe recording the original it duplicates — must not invalidate another item's
# in-flight step, so these are excluded from the planning-input digest.
RUNNER_OWNED = frozenset({
    "step_runs", "last_step_run", "process_version", "next_step", "dedupe", "duplicate_of",
    "duplicate_sources", "released_by", "approval_required", "notification",
    "decision", "decisions", "park_reason", "failed_run", "plan", "planned_tasks", "diagnostics",
    "done_criteria", "design", "design_revisions", "assessment", "classification_observation",
    "reproduction", "work_class", "disposition", "evidence", "scope_check", "problem", "research_carry",
    "operator_guidance", "operator_retrospective", "grouping", "grouped_tasks", "grouped_into",
    "classification_referee_question", "classification_referee_resume", "classification_referee_rounds",
    "classification_referee_history",
})


def planning_input(meta):
    """The part of an item's metadata that a step's decision depends on: its source identity and any
    non-runner field. Concurrent bookkeeping written by another item's projection is ignored."""
    return {k: v for k, v in meta.items() if k not in RUNNER_OWNED}


def need(ok, message):
    if not ok:
        raise Refused(message)


def text(value, field):
    need(isinstance(value, str) and value.strip(), "missing text: " + field)
    return value


def structured_text(value, field):
    """A reasoning model often fills a field the contract asks to be one string with nested structure: a list of
    evidence strings, or an object of facets whose values are themselves lists (a design's chosen/rejected
    lists, a problem statement's observed/expected/gap). Flatten the strings with their keys and join, so a real
    answer is not refused on the shape of the field it naturally fills."""
    def lines(node, prefix=""):
        if isinstance(node, str):
            return [prefix + node.strip()] if node.strip() else []
        if isinstance(node, dict):
            return [line for key, part in node.items() for line in lines(part, prefix + f"{key}: ")]
        if isinstance(node, list):
            return [line for part in node for line in lines(part, prefix)]
        return []
    parts = lines(value)
    need(parts, "missing text: " + field)
    return "\n".join(parts)


def seq(value, field, *, empty=False):
    need(isinstance(value, list) and (value or empty), "expected list: " + field)
    return value


def utcnow():
    return datetime.now(timezone.utc)


def _fresh_closed(closed_at, since, *, issue=None, path=None, step=None):
    """Whether a closed row's flat stamp falls inside the recency window.

    A closed row can carry a missing, None, malformed or naive ``closed_at``. Parsing it unguarded raised
    inside the dedupe pool projection, so one bad row failed the step for every item in the queue. Fail
    closed: an unparseable, missing or naive stamp is treated as stale and kept out of the pool instead of
    crashing the step. A malformed stamp is also named on the activity channel so the failing row and its
    source path are visible instead of a bare planning.py line.
    """
    if not closed_at:
        return False
    try:
        parsed = datetime.fromisoformat(str(closed_at).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        activity("issue.closed_at_invalid", issue=issue, closed_at=closed_at, path=path, step=step)
        return False
    if parsed.tzinfo is None:
        return False
    return parsed >= since


@contextmanager
def writer(store):
    # One writer per Linux Store workspace, including gate decisions and deadline recovery.
    import fcntl
    with (store.workspace / ".sofa" / "sofa-planning.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def rows(store, *filters):
    labels, label_any, status, assignee = [], [], None, None
    tokens = list(filters)
    for index, token in enumerate(tokens):
        value = tokens[index + 1] if index + 1 < len(tokens) else None
        if token == "--label":
            labels.append(value)
        elif token == "--label-any":
            label_any += value.split(",")
        elif token == "--status":
            status = value
        elif token == "--assignee":
            assignee = value
    return store.list(labels=labels, label_any=label_any, status=status, assignee=assignee)


def edges(store, item):
    return {(edge["target"], edge["type"]) for edge in store.links(item)}


def resolvable(store, item):
    """Whether the store still holds this item.

    A persisted ``duplicate_sources`` entry can outlive the item it names (a removal, retention or a manual
    edit), so a projection checks resolvability up front and refuses by name instead of failing mid-write
    with whatever error the client raises for a missing id.
    """
    try:
        store.issue(item)
    except StoreError:
        return False
    return True


def close_kind(reason):
    """The kind of a close, for "did this repeat the same terminal?": the leading word, lowercased."""
    return " ".join(str(reason or "").split()).split(" ")[0].lower() if reason else ""


def reopened_after_close(store, item):
    """The last close event if the item was reopened since, else None - the record of a reversed action.

    A person reopening a closed item is a decision the pipeline must not silently undo: re-applying the same
    terminal repeats the action that was reversed, so it needs a reason of its own. Reads the event log because
    a reopen can arrive through any path (an operator script, ``Tracker.reopen``); the current state alone cannot
    tell a never-closed item from a reopened one.
    """
    last_close = None
    reopened = False
    try:
        events = list(store.history(item))
    except (AttributeError, TypeError):
        # A store without a usable event log (a lite caller, a test double) cannot answer the question: fail open
        # (treat as never reopened) rather than break a close. The real Store keeps the log.
        return None
    for event in events:
        kind = event.get("event")
        if kind == "closed":
            last_close, reopened = event, False
        elif kind == "open":
            reopened = last_close is not None
    return last_close if reopened else None


def shortlist(item, pool, *, limit=12, cap=1500):
    """The pool entries most similar to the item (TF-IDF cosine), nearest first.

    Comparing one item against every open issue is a 30k-token prompt that the local model cannot answer within a
    step. Duplicates share names and wording, so the closest few are the ones worth showing the model.
    """
    def counts(r):
        return Counter(re.findall(r"[a-z0-9_]{3,}", (r["title"] + " " + r["description"]).lower()))
    docs = {r["id"]: counts(r) for r in pool}
    frequency = Counter(w for d in docs.values() for w in d)
    weight = lambda w, k: (1 + math.log(k)) * (math.log((len(docs) + 1) / (frequency[w] + 1)) + 1)
    vector = lambda c: {w: weight(w, k) for w, k in c.items()}
    norm = lambda v: math.sqrt(sum(x * x for x in v.values())) or 1.0
    # Per-call memo only: each pool row's counts, vector and norm is built once in this call. A
    # module-level or functools cache would answer a later pool from an earlier one.
    row_vectors: dict[str, dict[str, float]] = {}
    row_norms: dict[str, float] = {}
    for i, c in docs.items():
        v = vector(c)
        row_vectors[i] = v
        row_norms[i] = norm(v)
    target = vector(counts(item))
    target_norm = norm(target)
    scores = {}
    for r in pool:
        v = row_vectors[r["id"]]
        scores[r["id"]] = sum(x * v.get(w, 0.0) for w, x in target.items()) / (target_norm * row_norms[r["id"]])
    best = [r for r in sorted(pool, key=lambda r: (-scores[r["id"]], r["id"]))[:limit] if scores[r["id"]] > 0]
    return [{"id": r["id"], "title": r["title"], "description": r["description"][:cap]} for r in best]


# One definition of a dedupe pool row: the projection and every consumer select on these keys, so a
# renamed or dropped key must fail in one place (tests/sofa/test_pool_row.py) instead of drifting
# between the tracker search and the pool that backs it.
POOL_KEYS = frozenset({'id', 'title', 'description', 'path', 'labels', 'status', 'closed_at'})


def pool_row(record):
    """Project one tracker record onto POOL_KEYS: path comes from metadata.sofa.source; labels come from the
    record's top-level labels key, copied so a caller cannot mutate the stored record through the row."""
    sofa = (record.get("metadata") or {}).get("sofa") or {}
    source = sofa.get("source") or {}
    return {"id": record["id"], "title": record["title"], "description": record["description"],
            "path": source.get("path"), "labels": list(record.get("labels") or []),
            "status": record["status"], "closed_at": record.get("closed_at")}


class StepContext(dict[str, object]):
    """The evidence one step runs with.

    An underscore key (`_pool`, `_shown`) backs the read-only tracker search: it stays reachable by name
    (`ctx["_pool"]`, `ctx.get("_shown")`).

    The boundary, path by path, so no reader over-trusts the mechanism: direct iteration (`for key in ctx`) yields
    only the visible keys. Every other dict view exposes the underscore keys - `keys()`, `items()`, `values()`,
    `copy()`, `dict(ctx)`, `{**ctx}`, `"_pool" in ctx`, `len(ctx)` and `repr(ctx)`. A consumer that projects a
    context through one of those views must drop the underscore keys itself, as the runner does at
    src/sofa/runner.py:641; the iteration filter is the convenience for the prompt path, not a closure of the type.

    `keys()` cannot be filtered to match `__iter__`: a dict subclass that overrides `__iter__` no longer takes
    CPython's `PyDict_Merge` fast path, so `{**ctx}` falls back to `keys()`, and filtering it would drop `_pool` from
    a copied context - the closed-window guard builds its search context as `{**ctx, "_shown": set()}`
    (tests/sofa/test_research_search_filters.py, ClosedWindowSemanticsSurvive) and needs the pool there.
    """

    def __iter__(self):
        for key in dict.__iter__(self):
            if not key.startswith("_"):
                yield key


def step_context(store, item, pin, observation):
    ctx = StepContext()
    if observation is not None:
        need(observation["revision"] == pin["base"], "observation is for another revision")
        ctx["observation"] = observation
    if pin["step"] == "reproduce":
        need(observation is not None, "reproduction needs a revision-bound operator/sensor observation")
        for k in ("environment", "scenario", "observed", "expected", "source"):
            text(observation.get(k), k)
        need(observation["status"] in ("reproduced", "missing-information", "environment-mismatch",
                                       "not-in-current-build"), "invalid reproduction status")
        if observation["status"] == "reproduced":
            text(observation.get("test_ref"), "regression sensor")
            need(observation["expected"] != observation["observed"], "no observed discrepancy")
        else:
            text(observation.get("reason"), "reason reproduction failed")
        seq(observation["diagnostic_gaps"], "diagnostic_gaps", empty=True)
        for gap in observation["diagnostic_gaps"]:
            text(gap, "diagnostic gap")
    from .improvements import overhead_baseline, file_observations, LOW_VALUE_LABEL
    if pin["step"] in ("classify", "classify-indirect", "review-file-memory",
                       "review-low-value-candidates"):
        try:
            from .project_config import ledger_path
            ledger = ledger_path(store.repo)
        except (AttributeError, ImportError, TypeError, ValueError):
            ledger = "/nonexistent/ledger.db"
        ctx["value_threshold"] = overhead_baseline(ledger)
    if pin["step"] == "review-file-memory":
        ctx["file_observations"] = [
            {k: entry.get(k) for k in ("id", "path", "location", "scenario", "expected", "observed",
                                      "evidence", "severity", "source", "revision", "created", "memory_key")}
            for entry in file_observations(store)]
    if pin["step"] in ("rank-quality-areas", "file-quality-issue"):
        from .quality import QualityError, statistics_for_review
        try:
            repo = getattr(store, "repo", None)
            ctx["statistics"] = statistics_for_review(repo) if repo is not None else {
                "source": None, "areas": [], "heatmap": None}
        except QualityError:
            ctx["statistics"] = {"source": None, "areas": [], "heatmap": None}
    if pin["step"] == "review-low-value-candidates":
        ctx["low_value_candidates"] = [
            {"id": row["id"], "title": row["title"], "description": (row.get("description") or "")[:2000],
             "assessment": ((row.get("metadata") or {}).get("sofa") or {}).get("assessment"),
             "work_class": ((row.get("metadata") or {}).get("sofa") or {}).get("work_class")}
            for row in store.list(labels=[LOW_VALUE_LABEL], status="open")]
    if pin.get("process") == "operations-planning" and pin.get("step") in (
            "group-operations", "classify", "define-done"):
        m = item.get("metadata", {}).get("sofa", {})
        parent = m.get("parent")
        if isinstance(parent, str) and parent:
            try:
                parent_item = store.issue(parent)
                parent_meta = (parent_item.get("metadata") or {}).get("sofa") or {}
                ctx["source_defect"] = {
                    "id": parent,
                    "title": parent_item.get("title") or "",
                    "description": (parent_item.get("description") or "")[:1500],
                    "reproduction": parent_meta.get("reproduction"),
                }
                if parent_meta.get("reproduction") is not None:
                    ctx["reproduction"] = parent_meta["reproduction"]
            except Exception:  # noqa: BLE001 - optional historical parent context
                ctx["source_defect"] = {"id": parent}
        if pin["step"] == "group-operations":
            from .operations import group_candidates
            ctx["operations_tasks"] = group_candidates(store, item)
    # Local, not module level, and not because of a cycle: research imports nothing from planning. It stays
    # local for import cost - research.py pulls subprocess, shutil and tempfile for the sandbox
    # (src/sofa/research.py:3-11) and planning is imported by callers (storage projections, tests) that never
    # run a step or the sandbox.
    from .research import RESEARCH_STEPS
    if pin["step"] in RESEARCH_STEPS:
        # Every research step may search the tracker, not only dedupe: the pool is the same filtered projection
        # dedupe compares against, so build it here for all of them and let _shown start empty. A pin with no
        # recency policy has no window, so a closed row is kept out of the pool.
        recent = (pin.get("policy") or {}).get("recent_seconds") or 0
        since = utcnow() - timedelta(seconds=recent)
        pool: list[dict[str, object]] = []
        for r in rows(store, "--all"):
            sofa = r.get("metadata", {}).get("sofa", {})
            closed_at = r.get("closed_at")
            if (r["id"] == item["id"] or
                    (sofa.get("source") or {}).get("path") != pin.get("source_path", "TODO.md") or
                    sofa.get("untrusted") or sofa.get("duplicate_of") or
                    (pin.get("process") == "operations-planning"
                     and (sofa.get("work_class") != "operations" or r.get("type") not in (None, "task"))) or
                    (r["status"] == "closed" and not _fresh_closed(
                        closed_at, since, issue=r["id"],
                        path=(sofa.get("source") or {}).get("path"), step=pin["step"]))):
                continue
            entry: dict[str, object] = pool_row(r)
            # The seven base keys come from pool_row, so a renamed or dropped pool key fails in one place
            # (tests/sofa/test_pool_row.py); the issue type and links ride along when the record carries them, so a
            # search match answers with the metadata a caller filters on and a lite row keeps exactly POOL_KEYS.
            # Whether the real Store projection flattens both onto its rows is unpinned here (the pool guards
            # supply rows by hand), so this copies them only when present instead of claiming store rows always
            # carry them.
            if "type" in r:
                entry["type"] = r["type"]
            if "links" in r:
                entry["links"] = r["links"] or []
            pool.append(entry)
        # Not sent to the model: the pool backs its tracker search, and the IDs it has been shown are the only
        # ones it may name as an original.
        ctx["_pool"] = pool
        ctx["_shown"] = set()
        ctx["window_seconds"] = recent
        if pin["step"] == "dedupe":
            # Bind the shortlist to a local first: ctx is a typed mapping (dict[str, object]), so iterating
            # ctx["candidates"] reads as `object` and mypy rejects the comprehension. The local keeps the
            # projected list concrete and the compared-id set drawn from the same list.
            candidates = shortlist(item, pool)
            ctx["candidates"] = candidates
            ctx["_shown"] = {c["id"] for c in candidates}
    return ctx


def enum_key(value, allowed):
    """A classification asks for a keyword, but a local model often appends its rationale inside the field
    (``"low - one file"``, ``"not-applicable: no deviation to rate"``) or translates the keyword. Take the
    canonical English token when it names an allowed value, so the answer plus detail is accepted and only a
    genuinely unknown value is refused."""
    if value in allowed:
        return value
    canonical = canonical_enum(value, allowed)
    if canonical in allowed:
        return canonical
    token = re.split(r"[\s:]", str(value).strip(), maxsplit=1)[0]
    return token if token in allowed else value


def assessment(policy, cls, data):
    ranks = policy["ranks"]
    a = dict(data)
    for field in ranks.keys() - {"work_class"}:
        a[field] = enum_key(a.get(field), ranks[field])
        need(a[field] in ranks[field], "invalid classification: " + field)
    for field in ("value", "basis"):
        # The model naturally writes the value and its evidence as a list of strings; flatten it like the other
        # free-text fields instead of refusing the classification on its shape. A genuinely missing field is
        # still refused.
        a[field] = structured_text(a.get(field), field)
    # The rollback action and the two booleans are evidence, not switches the classification rests on: a model
    # that omits them must not hold the item, so default them (the required ratings above are still checked).
    a["rollback"] = " ".join(str(a.get("rollback") or "").split()) or "none"
    for flag in ("performance_only", "scope_changes_cost"):
        need(a.get(flag) is None or type(a[flag]) is bool, "expected boolean: " + flag)
        a[flag] = bool(a.get(flag))
    a["measurement"] = a.get("measurement") or None   # an empty string means "no measurement reference"
    if a["measurement"] is not None:
        text(a["measurement"], "measurement")
    if cls in {"refactoring", "ktlo", "operations"}:
        need(a["impact"] == "indirect", "expected evidenced indirect value")
    elif cls == "defect":
        need(a["severity"] != "not-applicable", "defect severity is applicable")
    if a["severity"] == "unknown":
        # "unknown" rates nothing; for any non-defect class it is the not-applicable sentinel. For a defect the
        # classifier must reason a severity from impact and likelihood instead of forwarding an unplannable
        # assessment to a human gate.
        if cls != "defect":
            a["severity"] = "not-applicable"
    risk = a["change_risk"]
    floor = {"coordinated": "high", "one-way": "extreme"}.get(a["reversibility"])
    if floor and ranks["change_risk"][floor] < ranks["change_risk"][risk]:
        a["change_risk"] = floor
    # Priority is a judgement the classify model makes from impact, effort and risk, not a rule: a severity
    # floor would replace that judgement with an expression and pin every nit at the same band as a feature.
    if cls == "enhancement" and a["performance_only"] and not a["measurement"]:
        a["priority"] = "backlog"
    # scope_changes_cost is evidence the model weighed in choosing its own band; it is not a reason to hand an
    # internal cost/design tradeoff to the operator. Keep the model's disposition and ratings.
    # A missing deciding question and a literal "none" are the same thing: the report blocks normalize a blank to
    # "none", and a model that has no question writes the placeholder because the schema requires the field. Both
    # normalize to an empty string, so the projection supplies its evidence question instead of opening a gate on
    # "none", and an answer that omits the field is accepted rather than refused.
    question = a.get("question")
    a["question"] = (question.strip() if isinstance(question, str) and question.strip().lower() != "none" else "")
    return a


# A criterion's revision premise names one commit state: a full lowercase SHA-1 (40 hex) or SHA-256
# (64 hex) commit id. A short, mixed-case or non-string value would read as pinned while resolving against
# nothing, so it is refused by name.
REVISION = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")


def criteria(values):
    found = {}
    for c in seq(values, "criteria"):
        need(isinstance(c, dict), "invalid criterion: expected an object")
        key = text(c.get("id"), "criterion ID")
        need(key not in found and c.get("kind") in ("executable", "checklist"), "invalid criterion: " + key)
        for k in ("check", "expected", "artifact"):
            text(c.get(k), k)
        if "revision" in c:
            # Optional: an unpinned criterion stays byte-identical to before. Present, it must name one commit.
            need(isinstance(c["revision"], str) and REVISION.fullmatch(c["revision"]) is not None,
                 "invalid criterion revision: " + key)
        found[key] = c
    return found


# A design adds a caller-visible subcommand by registering it: `add_parser("list")` is how this repo's
# designs state a new surface. Only that registration signal arms the requirement. A design that merely
# mentions an existing command in prose ("run sofa report to confirm") adds no surface, so reading every
# `sofa <word>` occurrence as a new subcommand refused legitimate non-surface answers.
_ADD_PARSER = re.compile(r"""add_parser\(\s*['"]([A-Za-z][\w-]*)['"]""")


def requires_executable_surface(design, criteria):
    """Refuse a newly registered subcommand whose criteria never run it.

    A checklist criterion, or one that only asks for ``--help``, never executes the surface: the step
    would record it as verified while nothing ever called it. The accepting check must be a shell
    command (checks._is_shell_command) that names the subcommand, so the surface is really exercised.
    """
    names = {m.group(1) for m in _ADD_PARSER.finditer(design)}
    if not names:
        return None
    for c in criteria.values():
        check = c.get("check") or ""
        if c.get("kind") != "executable" or "--help" in check or not _is_shell_command(check):
            continue
        if names & set(re.findall(r"[A-Za-z0-9][\w-]*", check)):
            return None
    raise Refused("new subcommand needs an executable criterion that runs it")


def plan(values, defined):
    prior, covered = {}, set()
    for t in seq(values, "plan tasks"):
        key = text(t.get("key"), "task key")
        need(re.fullmatch("[A-Za-z0-9_-]{1,64}", key) and key not in prior, "invalid or repeated task key")
        for k in ("title", "description"):
            text(t.get(k), k)
        ids = set(seq(t.get("criteria"), "task criteria"))
        deps = set(seq(t.get("depends_on"), "dependencies", empty=True))
        need(len(ids) == len(t["criteria"]) and len(deps) == len(t["depends_on"]), "repeated task link")
        files = set(seq(t.get("touchpoints"), "touchpoints"))
        for f in files:
            text(f, "touchpoint")
        need(ids <= defined.keys() and deps <= prior.keys(), "unknown criterion or forward/cyclic dependency")
        ancestors = deps.union(*(prior[d][1] for d in deps))
        need(all(not files & used or prev in ancestors for prev, (used, _) in prior.items()),
             "overlapping tasks need a dependency")
        prior[key] = files, ancestors
        covered.update(ids)
    need(covered == defined.keys(), "plan leaves a criterion uncovered")


# The citation gate. A design that says "see src/x.py:418" and a task that names a touchpoint file
# are claims about the base revision, and the runner holds the snapshot tree those claims are read
# against. A refused citation must not reach a gate as if it had been checked, and a gated step with
# no snapshot cannot be checked at all, so it fails closed instead of passing unchecked.
# The gate checks the design, every criterion check/expected/artifact and every task
# title/description/touchpoint. A gated step whose pin names the base revision it runs against
# refuses when no snapshot is bound rather than passing unchecked; a pin that names no base
# revision is a lite caller with nothing to resolve against. bound_tree keeps the lookup.
GATED_STEPS = frozenset({"define-done", "plan-tasks"})
CITATION_TREE_REQUIRED = "citation gate needs the base-revision snapshot"


def refuse_unresolved(tree, texts):
    """Refuse the first citation that does not resolve against the base snapshot.

    A design or plan naming a file, symbol or test case absent at base sends the implement step after
    something it cannot find. The resolver's own message is raised, so the refusal states exactly what is
    missing. ``resolve`` never raises: it answers an empty string for text that resolves and, otherwise,
    the refusal message naming the path or range the snapshot refutes. The import is local: only the
    tree-bound branch needs it.
    """
    from .citations import resolve
    for value in texts:
        # Strict mode: a citation the snapshot cannot verify is refused, not degraded to a skip, so a
        # gated step never passes an unchecked design or plan to a human gate.
        refusal = resolve(tree, value, strict=True)
        need(not refusal, refusal)


def citation_gate(tree, texts):
    """Fail-closed gate over ``refuse_unresolved``; a gated step calls it with a bound tree.

    The gate never runs against None: ``checked_output`` refuses a gated step before this call when no
    snapshot is bound, so a soft skip cannot pass an unchecked design or plan to a gate.
    """
    refuse_unresolved(tree, texts)


def bound_tree(pin, ctx, tree):
    """The base-revision snapshot the citation gate resolves against, or None when none exists.

    The snapshot travels with the step: the caller that builds the pin already holds the base revision, so it
    binds the tree there (``pin["tree"]``) or on the step context (``ctx["tree"]``) and the gate arms through
    the same four-argument call that caller already makes - no second argument to thread, so a forgetful call
    site cannot silently skip validation once the pin carries the snapshot. An explicit argument wins.
    None everywhere means no snapshot exists here (a lite caller, a unit test); a gated step then fails
    closed.
    """
    if tree is not None:
        return tree
    for holder in (pin, ctx):
        candidate = holder.get("tree") if isinstance(holder, dict) else None
        if candidate is not None:
            return candidate
    return None


def declares_base(pin):
    """Whether this step runs against a named base revision, which is what a citation is a claim about.

    ``resolve`` answers whether a token is true of the snapshot tree, and that tree is the base revision's
    content. The production pin carries ``base`` (the revision the step runs on) and the caller binds that
    revision's snapshot beside it. A pin naming no base revision is a lite caller - a unit test, a hand-built
    probe - with nothing for a citation to be right or wrong about, so it owes no snapshot and keeps the
    behaviour it had before the gate. The refusal draws its line there: name a base revision, supply no
    snapshot, and the step refuses instead of passing an unchecked design or plan to a gate.
    """
    return bool(pin.get("base")) if isinstance(pin, dict) else False


def _criterion_texts(defined):
    return [part for c in defined.values() for part in (c["check"], c["expected"], c["artifact"])]


def _task_texts(tasks):
    # plan() validated the task shape; the defensive read keeps a task that omits an optional
    # field from failing the gate here instead of being scanned.
    return [part for t in tasks
            for part in (t.get("title") or "", t.get("description") or "",
                         *(t.get("touchpoints") or []))]


def checked_output(pin, item, output, ctx, *, tree=None):
    """``tree`` is the base-revision snapshot; a gated step naming a base revision without one refuses.

    The snapshot travels with the step: the caller that built the pin binds it there
    (``pin["tree"]``) or on the step context (``ctx["tree"]``), so the production path arms through
    the same four-argument call it already makes. An explicit argument wins. A gated step whose pin
    names the base revision it runs against and finds no snapshot anywhere fails closed instead of
    passing unchecked; a pin naming no base revision is a lite caller with nothing to resolve against.
    """
    tree = bound_tree(pin, ctx, tree)
    step, policy = pin["step"], pin["policy"]
    if step in GATED_STEPS and not tree and declares_base(pin):
        raise Refused(CITATION_TREE_REQUIRED)
    m = item["metadata"]["sofa"]
    if step == "dedupe":
        output["evidence"] = structured_text(output.get("evidence"), "comparison evidence")
        decision = output.get("decision")
        need(decision in ("unique", "duplicate", "unresolved"), "invalid dedupe decision")
        output["compared"] = sorted(ctx.get("_shown") or {c["id"] for c in ctx["candidates"]})
        if decision == "duplicate":
            need(output.get("original") in output["compared"], "duplicate must name a compared original")
        if decision == "unresolved":
            text(output.get("question"), "duplicate question")
    elif step == "reproduce":
        need(output.get("status") == ctx["observation"]["status"], "model contradicted the observed result")
        output["reproduction"] = ctx["observation"]
    elif step == "bisect-blame":
        # Informative only: recorded for evidence and it does not route, so normalize the wording rather than
        # failing the step on a spelling the model chose.
        output["decision"] = " ".join(str(output.get("decision") or "not-determinable").split()).lower().replace(" ", "-")
    elif step == "assess-finding":
        # The finding-record assessment is consumed by the following classify-indirect/define-done steps as
        # evidence, so keep its contract fields normalized instead of rejecting the step as unknown. Accept the
        # underscore spellings a model sometimes uses for the hyphenated finding-record vocabulary.
        for old, new in (("evidence_strength", "evidence-strength"), ("source_trust", "source-trust")):
            if old in output and new not in output:
                output[new] = output.pop(old)
        for field in ("impact", "likelihood", "evidence-strength", "source-trust", "disposition", "check", "risk"):
            output[field] = structured_text(output.get(field), "finding " + field)
    elif step == "diagnostic-coverage":
        # No diagnostic tasks is a valid outcome; an omitted list means none, not a malformed answer. Write the
        # normalized list back so the projection can iterate out["tasks"].
        tasks = seq(output.get("tasks") or [], "diagnostic tasks", empty=True)
        output["tasks"] = tasks
        need(len(tasks) + len(m.get("diagnostics", [])) <= policy["diagnostic_limit"], "diagnostic task limit")
        gaps = m["reproduction"]["diagnostic_gaps"]

        def recorded_gap(gap):
            """A model paraphrases the gap it returns; accept a normalized equal, containing or substantially
            overlapping wording and bind the task to the recorded text, instead of rejecting a real proposal on
            spelling. A proposal that quotes the recorded gap and adds its own words still covers it, even when
            the extra wording would drop the symmetric overlap below the threshold."""
            best = None
            for x in gaps:
                score = _similar(gap, x)
                if score >= 0.6 and (best is None or score > best[0]):
                    best = (score, x)
            return best[1] if best else None

        matched = []
        for t in tasks:
            for k in ("title", "description"):
                text(t.get(k), k)
            gap = recorded_gap(t.get("gap"))
            need(gap is not None, "diagnostic unrelated to observed gaps")
            t["gap"] = gap
            matched.append(gap)
            need(all(c["kind"] == "executable" for c in criteria(t["criteria"]).values()),
                 "diagnostic needs an executable check")
            t["assessment"] = assessment(policy, "operations", t["assessment"])
            need(plannable(t["assessment"]), "diagnostic lacks an assessed classification")
        need(len(set(matched)) == len(matched), "duplicate diagnostic gap")
    elif step == "group-operations":
        from .operations import GROUP_LIMIT
        members = seq(output.get("members") or [], "group members", empty=True)
        allowed = {row["id"] for row in (ctx.get("operations_tasks") or []) if isinstance(row, dict)}
        need(all(isinstance(member, str) and member for member in members), "invalid group member")
        need(all(member in allowed for member in members), "group names an unknown operations task")
        need(len(set(members)) == len(members), "duplicate group member")
        need(len(members) <= GROUP_LIMIT, "group member limit")
        touchpoints = seq(output.get("touchpoints") or [], "group touchpoints", empty=True)
        for touchpoint in touchpoints:
            text(touchpoint, "touchpoint")
        output["members"], output["touchpoints"] = members, touchpoints
        output["evidence"] = text(output.get("evidence"), "group evidence")
    elif step == "review-file-memory":
        observation_ids = {entry["id"] for entry in ctx.get("file_observations") or []}
        promotions = seq(output.get("promotions") or [], "memory promotions", empty=True)
        stale = seq(output.get("stale") or [], "stale observations", empty=True)
        for promotion in promotions:
            if not isinstance(promotion, dict):
                raise Refused("memory promotion must be an object")
            text(promotion.get("title"), "promotion title")
            text(promotion.get("description"), "promotion description")
            ids = seq(promotion.get("observations"), "promotion observations")
            need(all(isinstance(i, str) and i in observation_ids for i in ids),
                 "promotion names an unknown observation")
            need(len(set(ids)) == len(ids), "duplicate observation in promotion")
        need(all(isinstance(i, str) and i in observation_ids for i in stale),
             "stale names an unknown observation")
        consumed = {i for p in promotions for i in p["observations"]} | set(stale)
        need(len(consumed) == sum(len(p["observations"]) for p in promotions) + len(set(stale)),
             "observation listed more than once")
        output["promotions"], output["stale"] = promotions, stale
        output["evidence"] = text(output.get("evidence"), "memory review evidence")
    elif step == "review-low-value-candidates":
        candidate_ids = {row["id"] for row in ctx.get("low_value_candidates") or []}
        groups = seq(output.get("groups") or [], "candidate groups", empty=True)
        used = []
        for group in groups:
            if not isinstance(group, dict):
                raise Refused("candidate group must be an object")
            text(group.get("title"), "group title")
            text(group.get("description"), "group description")
            ids = seq(group.get("candidates"), "group candidates")
            need(all(isinstance(i, str) and i in candidate_ids for i in ids),
                 "group names an unknown candidate")
            need(len(set(ids)) == len(ids), "duplicate candidate in group")
            used.extend(ids)
        need(len(set(used)) == len(used), "candidate appears in more than one group")
        output["groups"] = groups
        output["evidence"] = text(output.get("evidence"), "candidate review evidence")
    elif step in ("scan-retrospectives", "compare-actual-to-estimate"):
        # Both self-improvement steps share one finding shape, so it is validated here instead of by each
        # projection. An empty list is a real answer (the run saw nothing worth filing); a malformed entry is
        # refused by name. The list is bounded, and the free text is bounded, because a retrospective field is
        # model output that reaches a tracker title and body.
        findings = seq(output.get("findings") or [], "findings", empty=True)
        # An explicit 0 is a configuration ("file nothing"), not an absent key: `or 50` would widen it back to
        # the default bound. Only a missing key takes the default, and a configured value that is not a
        # non-negative integer (a bool, a numeric string, a float) is refused by name, never coerced.
        configured = policy.get("finding_limit")
        limit = 50 if configured is None else configured
        need(type(limit) is int and limit >= 0, "invalid finding limit")
        need(len(findings) <= limit, "finding limit")
        for f in findings:
            need(isinstance(f, dict), "finding must be an object")
            for key in ("kind", "step", "key", "title", "body", "evidence"):
                text(f.get(key), "finding " + key)
            count = f.get("count", 1)
            need(isinstance(count, int) and not isinstance(count, bool) and count >= 1,
                 "invalid finding count")
            f["count"] = count
            f["title"] = " ".join(str(f["title"]).split())[:120]
            f["body"] = str(f["body"])[:1000]
        output["findings"] = findings
    elif step.startswith("classify"):
        raw = output.get("assessment")
        if not isinstance(raw, dict):
            # The local classifier sometimes returns the assessment fields at the top level of the object
            # instead of nested under `assessment`; wrap them rather than refusing the whole classification.
            keys = (set(policy.get("ranks") or {}) | {"value", "basis", "rollback", "performance_only",
                    "measurement", "scope_changes_cost", "question"}) - {"work_class"}
            flat = {k: output[k] for k in keys if k in output}
            need(flat, "assessment must be an object")
            output["assessment"] = raw = flat
            for k in flat:
                output.pop(k, None)
        raw = dict(raw)
        if raw.get("performance_only") is True:
            measured = ctx.get("observation", {}).get("measurement")
            if measured is None:
                raw["measurement"] = None
            else:
                for k in ("workload", "metric", "result", "reference"):
                    text(measured.get(k), "benchmark " + k)
                need(raw["measurement"] == measured["reference"], "unmatched performance evidence reference")
        output["assessment"] = assessment(policy, m["work_class"], raw)
        assessed = output["assessment"]
        need(assessed["disposition"] not in ("clarification-needed", "evidence-needed"),
             "classification must resolve facts and internal tradeoffs itself: choose the best-supported "
             "ratings and scope from the repository, tests, history, memory and project rules, record the "
             "rejected alternative in basis, and return disposition assessed or not-worth-it; do not ask the "
             "operator")
        need(plannable(assessed) or assessed["disposition"] == "not-worth-it",
             "classification must return complete ratings with disposition assessed (or not-worth-it): "
             "decide every unknown from the available evidence and record the alternative in basis; do not "
             "withhold a rating for the operator")
        if "observation" in ctx:
            observed = ctx["observation"]
            if observed.get("independent_value"):
                text(observed["independent_value"], "independent value")
                need(not output["assessment"]["performance_only"],
                     "performance-only assessment contradicts independently evidenced value")
            output["observation"] = observed
    elif step == "define-done":
        need(plannable(m["assessment"]), "unassessed work cannot define done")
        output["design"] = structured_text(output.get("design"), "design")
        defined = criteria(output.get("criteria"))
        # Two separate calls, one scan each: a mutant removing the design scan leaves the criterion
        # scan (and its guard) standing, and the reverse, so neither scan hides behind the other.
        citation_gate(tree, [output["design"]])
        citation_gate(tree, _criterion_texts(defined))
        requires_executable_surface(output["design"], defined)
        sensor = m.get("reproduction", {}).get("test_ref")
        if sensor:
            # The criterion artifact and the reproduction sensor name the same file; a model naturally appends a
            # `:line` suffix or a trailing "(...)" note to the artifact, so compare them as paths, not raw
            # strings, or an annotated artifact is refused "missing regression sensor" for the wrong reason.
            from .implement import touchpoint_path
            need(any(touchpoint_path(c["artifact"]) == touchpoint_path(sensor) for c in defined.values()),
                 "missing regression sensor")
    elif step == "plan-tasks":
        need(plannable(m["assessment"]), "unassessed work cannot be planned")
        defined = criteria(m["done_criteria"])
        plan(output.get("tasks"), defined)
        citation_gate(tree, _task_texts(output["tasks"]))
        citation_gate(tree, _criterion_texts(defined))
    elif step == "understand-problem":
        output["problem"] = structured_text(output.get("problem"), "problem statement")
    elif step == "scope-check":
        need(type(output.get("in_scope")) is bool, "scope-check needs a boolean in_scope")
        output["reason"] = structured_text(output.get("reason"), "scope reason")
    elif step == "design":
        output["design"] = structured_text(output.get("design"), "design")
    else:
        raise Refused("not a planning step: " + step)
    return output


def plannable(a):
    return (a["disposition"] == "assessed" and all(a[k] not in ("unknown", "not-applicable")
            for k in ("cost_band", "change_risk", "priority")) and a["severity"] != "unknown")


def _similar(a, b):
    """0..1 similarity of two short texts: containment counts as 1, otherwise the greater of the token-set
    Jaccard and the coverage of `b` by `a`. 3+-char tokens, so short words do not dominate."""
    x, y = " ".join(str(a).split()).lower(), " ".join(str(b).split()).lower()
    if not x or not y:
        return 0.0
    if x in y or y in x:
        return 1.0
    xw = set(re.findall(r"[a-z0-9_]{3,}", x))
    yw = set(re.findall(r"[a-z0-9_]{3,}", y))
    union = xw | yw
    jaccard = len(xw & yw) / len(union) if union else 0.0
    coverage = len(xw & yw) / len(yw) if yw else 0.0
    return max(jaccard, coverage)


def same_location(a, b):
    """True when two cited locations name the same place.

    Location text is not arbitrary prose: `src/sofa/runner.py:1`, `src/sofa/runner.py:result` and
    `src/sofa/runner.py:dispatch` are different finding sites in one file. Token-similarity containment
    treated the shorter `:1` location as a subset of every symbol in the file, collapsing a whole review
    into the first issue filed for that component. Compare the normalized location verbatim instead.
    """
    x = " ".join(str(a or "").split()).strip().lower()
    y = " ".join(str(b or "").split()).strip().lower()
    return bool(x and y and x == y)


def restates(text, recorded, threshold=0.6):
    """True when `text` repeats any of `recorded`: the same deciding question asked again."""
    return any(_similar(text, r) >= threshold for r in recorded)


def approved_questions(m):
    """The questions the operator already approved, for the repeated-question guard."""
    return [d.get("question") for d in m.get("decisions", [])
            if d.get("state") == "approved" and d.get("question")]


def already_filed(store, title, description, *, location=None, threshold=0.6):
    """The open intake item that already records this problem, or None, so a new filing can be skipped or merged
    into it instead of creating a second item.

    Two signals, either sufficient: the same cited location (the strongest - a review finding points at the same
    code path), or a title *and* a description that both read as the same problem. Only open intake items
    (`sofa:q-internal-issues`, no parent) count: a closed item is not "already in the system" for a new filing -
    its recurrence is a new problem, which `project`'s dedupe branch keeps and routes - and a task is a plan, not
    an intake report.
    """
    for r in _list_intake(store):
        sofa = (r.get("metadata") or {}).get("sofa") or {}
        if sofa.get("parent"):
            continue
        origin = sofa.get("origin") or {}
        if location and origin.get("location") and same_location(location, origin["location"]):
            return r
        if (_similar(title, r.get("title") or "") >= threshold
                and _similar(description, r.get("description") or "") >= threshold):
            return r
    return None


def _list_intake(store):
    """The open intake items, or none when the store cannot be listed. The lookup is an optimisation: a store
    that cannot answer it (a lite caller, a transient read failure) must not break a filing, so it fails open."""
    try:
        return store.list(labels=["sofa:q-internal-issues"], status="open")
    except AttributeError:
        return []


def add_occurrence(store, item_id, detail):
    """Append a later occurrence's detail to an existing item's notes.

    The body is the item's trusted, digested source (`entry_sha256`), so a second filing must not rewrite it -
    the runner would refuse the record as a changed source. `notes` carries the added context instead.
    """
    item = store.issue(item_id)
    prior = item.get("notes") or ""
    detail = str(detail).strip()
    note = (prior.strip() + "\n\n" + detail) if prior.strip() else detail
    store.update(item_id, set={"notes": note})
    return item_id


def derived(parent, kind, key):
    return "sofa-" + hashlib.sha256(encode([parent, kind, key]).encode()).hexdigest()[:32]


def ensure(store, *, id, **fields):
    try:
        store.create(id=id, **fields)
    except StoreError as exc:
        if "already exists" not in str(exc):
            raise
        old = store.issue(id)
        need(old.get("external_ref") == fields["external_ref"] and old["description"] == fields["description"]
             and old["metadata"]["sofa"]["origin_run"] == fields["metadata"]["sofa"]["origin_run"],
             "conflicting replay for " + id)
    return id


def persist(store, item, *, actor=None, add=(), remove=(), **flags):
    guard = {"status": "in_progress", "assignee": actor} if actor else None
    setting = {"assignee": None, "status": "open"} if actor else None
    priority = int(flags["priority"]) if "priority" in flags else None
    store.update(item["id"], metadata=item["metadata"], add=add, remove=remove,
                 guard=guard, set=setting, priority=priority)


def child_task(store, item, run, pin, t, defined, a, *, diagnostic):
    parent = item["id"]
    m = item["metadata"]["sofa"]
    kind = "diagnostic" if diagnostic else "task"
    key = t["gap"] if diagnostic else t["key"]
    tid = derived(parent, kind, key)
    links = [(parent, "discovered-from" if diagnostic else "parent-child")]
    selected = list(defined.values()) if diagnostic else [defined[k] for k in t["criteria"]]
    links += [(derived(parent, "task", d), "blocks") for d in t.get("depends_on", [])]
    meta = {"schema_version": 1, "origin_run": run, "parent": parent, "base": m["source"]["revision"],
            "work_class": "operations" if diagnostic else m["work_class"], "assessment": a, "pool": "chufu",
            "process_version": pin["version"], "done_criteria": selected, "required_links": links,
            "touchpoints": t.get("touchpoints", []), "next_step": "worktree"}
    if diagnostic:
        from .operations import source_for_task
        meta["source"] = source_for_task(m, t["description"])
    ensure(store, id=tid, title=t["title"], description=t["description"], issue_type="task",
           acceptance_criteria="\n".join(c["check"] + " -> " + c["expected"] for c in selected),
           priority=pin["policy"]["ranks"]["priority"][a["priority"]], external_ref="sofa:task:" + tid,
           labels=["sofa:task-" + tid], metadata={"sofa": meta},
           dependencies=[{"type": k, "target_id": i} for i, k in links])
    need(set(links) <= edges(store, tid), "missing task relationships")
    return tid


def cursor_labels(issue):
    return [l for l in issue.get("labels", []) if l.startswith(("sofa:next-", "sofa:q-"))]


def park_failed(store, pin, actor, run, reason):
    with writer(store):
        item = store.issue(pin["item"])
        if item["status"] == "in_progress" and item.get("assignee") == actor:
            item["metadata"]["sofa"].update(next_step="parked", failed_run=run, park_reason=reason)
            persist(store, item, actor=actor, remove=cursor_labels(item), add=["sofa:q-failed-work"])


def gate_step(step):
    """The step a human gate was opened by, for the report's per-step gate counts.

    One name per gate write, so the report reads a step rather than inventing one from the gate title: a
    gate is opened on the step's own name (design, separate-defects) and a release-time gate names its
    process. An absent or unknown name keeps the documented default so an older record still counts.
    """
    return str(step or "unknown")


def _project_dispatch(store, item, m, run, policy, q, resume, question, reason, park, nxt):
    """Turn a settled step's outcome into the cursor, gate, park and labels the projection persists.

    A module-level helper, so the C4 guard can pin the gate block's shape and no lexical ``with writer``
    scope encloses the block. The call still runs under ``project``'s writer flock, exactly as the inline
    block did: the extraction moved the code lexically, not out of the lock. The lock order is unchanged
    (writer flock first, then the decision module's own lock, which the gate branch takes while the flock is
    held); that order is what a reader changing either lock must keep.
    ``nxt`` is the cursor the step's own route selected; a gate, a terminal close or a park replaces it.
    It is a parameter, not a local: the route that picked it lives in ``project`` above this branch.
    ``q`` comes back unchanged so the caller keeps one binding, and ``labels`` replaces the item's cursor labels.
    """
    if question:
        # The gate is raised only for a question the restate check above judged new: a question that
        # repeats an approved decision parks the item instead, so a person is never asked the same thing twice.
        # The import stays here so the restate-park path never needs the decision module.
        from .decisions import open_decision as raise_gate
        raise_gate(store, item, run, question, policy, q, resume, step=gate_step(resume))
        nxt = "human-gate"
    if reason:
        nxt = "closed"
    if park:
        m["park_reason"], nxt = park, "parked"
    if nxt == "parked":
        labels = ["sofa:q-failed-work"]
    else:
        labels = ["sofa:step-pending"]
        if nxt == "human-gate":
            labels += ["sofa:waiting"]
        elif nxt not in ("closed", "planned"):
            labels += ["sofa:q-" + q, "sofa:next-" + nxt]
    return nxt, q, labels


def _project_finish(store, iid, m, pin, run, reason):
    """Finish a projection the ledger has not yet acknowledged as published.

    The close reason lives only on the close event (the schema's ``close_reason``); the persisted
    ``next_step == "closed"`` is the marker, so the reason is never stored twice. A replayed trace reaches this
    with no reason of its own, which is why ``project`` binds ``reason`` before the replay check.
    """
    # Finish interrupted projections before acknowledging the ledger's publishing state.
    if m.get("next_step") == "closed" and store.issue(iid)["status"] != "closed":
        store.close(iid, reason or "closed by the planning pipeline")
    fast_tracked = (pin["step"].startswith("classify")
                    and (m.get("fast_track") or {}).get("kind") == "evidence"
                    and m.get("planned_tasks"))
    if pin["step"] in ("plan-tasks", "diagnostic-coverage") or fast_tracked:
        from .decisions import release_task
        from .operations import enqueue_task
        diag = pin["step"] == "diagnostic-coverage"
        tasks = m.get("diagnostics", []) if diag else m.get("planned_tasks", [])
        for tid in tasks:
            task = store.issue(tid)
            if task["metadata"]["sofa"]["origin_run"] != run:
                continue
            if diag:
                enqueue_task(store, task)
            else:
                release_task(store, task, run, pin["policy"], "ready-for-implementation")
    if pin.get("process") == "operations-planning" and pin["step"] == "define-done":
        from .operations import release_operations_task
        release_operations_task(store, iid, run, pin["policy"])


def _project_dedupe_close(store, item, original, m, out):
    """Close this item as a duplicate of ``original``, which is not itself a duplicate of anything.

    The source entries are bookkeeping an earlier projection persisted: every one is validated before the first
    write, so a stale id surfaces as a named refusal with the item left parked and retryable, not as an unnamed
    error after part of the chain has moved. The chain is then collapsed, so no item is ever left a duplicate of
    a duplicate, and the close reason is returned for the caller's reversal check.
    """
    iid = item["id"]
    for dup_id, dup_desc in m.get("duplicate_sources", {}).items():
        need(isinstance(dup_id, str) and isinstance(dup_desc, str) and resolvable(store, dup_id),
             "dangling duplicate_sources entry " + str(dup_id))
    if (original["id"], "duplicates") not in edges(store, iid):
        store.link(iid, original["id"], "duplicates")
    sources = original["metadata"]["sofa"].setdefault("duplicate_sources", {})
    sources[iid] = item["description"]
    # Collapse the chain: an item that duplicated this one now duplicates the canonical original,
    # so no item is ever left a duplicate of a duplicate. Its duplicate_sources entry moves to the
    # original and this item's own copy is dropped, so a replay merges the same keys instead of
    # growing a second, double-linked source graph.
    for dup_id, dup_desc in list(m.get("duplicate_sources", {}).items()):
        sources[dup_id] = dup_desc
        dupe = store.issue(dup_id)
        dupe["metadata"]["sofa"]["duplicate_of"] = original["id"]
        if (iid, "duplicates") in edges(store, dup_id):
            store.unlink(dup_id, iid, "duplicates")
        if (original["id"], "duplicates") not in edges(store, dup_id):
            store.link(dup_id, original["id"], "duplicates")
        persist(store, dupe)
    m.pop("duplicate_sources", None)
    persist(store, original)
    m["duplicate_of"] = original["id"]
    return "Duplicate of " + original["id"] + ": " + out["evidence"]


def _project_dedupe_keep(store, item, original, m):
    """Follow the duplicate chain and say whether this item is still a duplicate the projection may close.

    A parallel sibling dedupe can mark the named candidate a duplicate after this step's candidate list was
    built, so follow the stored chain to the canonical original instead of refusing mid-projection. When the
    chain ends at this item, this item is the canonical original: route it as unique rather than closing it as
    its own duplicate. A duplicate of a *closed* issue is not a duplicate to close either - the problem is
    either still unfixed or it recurred - so keep this item and record what it recurs from, with a link so the
    closed original's history is reachable. The canonical original comes back with the decision, because the
    close below must re-point at the end of the chain, not at the candidate the model named.
    """
    iid = item["id"]
    seen = {original["id"]}
    while original["metadata"]["sofa"].get("duplicate_of"):
        target = str(original["metadata"]["sofa"]["duplicate_of"])
        need(resolvable(store, target), "dangling duplicate_of entry " + target)
        if target == iid:
            need(not m.get("duplicate_of"), "original itself is a duplicate")
            m["dedupe"]["kept_for_own_duplicate"] = original["id"]
            return "unique", original
        need(target not in seen, "duplicate_of cycle")
        seen.add(target)
        original = store.issue(target)
    if original["status"] == "closed":
        m["dedupe"]["kept_for_closed_original"] = original["id"]
        m["recurrence_of"] = original["id"]
        if (original["id"], "duplicates") not in edges(store, iid):
            store.link(iid, original["id"], "duplicates")
        return "unique", original
    return "duplicate", original


def _project_group_operations(store, item, m, out, run):
    """Fold grouped operations tasks into the current task and record the grouping evidence."""
    from .operations import _unique_strings, group_into
    merged = []
    for member in out.get("members") or []:
        if group_into(store, item, m, member, out["evidence"]):
            merged.append(member)
    m["touchpoints"] = _unique_strings(m.get("touchpoints"), out.get("touchpoints"))
    m["grouping"] = {"evidence": out["evidence"], "members": merged, "run": run}


def _project_operations_duplicate(store, original, item):
    """Merge a duplicate operations task into its open pipeline original when one exists."""
    from .operations import merge_duplicate
    try:
        merge_duplicate(store, store.issue(original["id"]), item)
    except (KeyError, StoreError):
        pass


def _classification_referee(m, question, step):
    """Route a non-plannable classification back through the model, never a waiting operator gate.

    An approved prior answer that is asked again parks instead of re-gating. Otherwise the first two
    deferrals become a binding referee brief for the same classification step; the third parks for review
    so bounded spend never becomes an endless retry or an operator question. Returns (park, retry_step).
    """
    answered = approved_questions(m)
    if answered and restates(question, answered):
        return ("classification repeated an answered question without applying the answer: " + question), None
    rounds = int(m.get("classification_referee_rounds") or 0)
    history = list(m.get("classification_referee_history") or [])
    if rounds >= 2:
        m["classification_referee_question"] = None
        m["classification_referee_resume"] = None
        label = "classification" if step.startswith("classify") else step
        return (f"{label} referee could not settle the question after "
                f"{rounds + 1} passes: {question}"), None
    m["classification_referee_rounds"] = rounds + 1
    m["classification_referee_question"] = question
    m["classification_referee_resume"] = step
    m["classification_referee_history"] = [*history[-4:], question]
    return None, step


def _project_classify(m, out, q, nxt, step, store, item, run, pin, policy):
    """Apply the settled step's own branch of the planning ladder and report what it decided.

    Every branch here is the code that stood inline in ``project`` before the stage extraction: the same writes,
    the same comments, the same order, so the projection's decisions do not change. The caller keeps the writer
    lock, the persist and the dispatch; this function only reports the gate ``question``, where an answer
    ``resume``s, a close ``reason``, a ``park`` reason, and the queue ``q`` and cursor ``nxt`` the route chose.
    """
    iid = item["id"]
    question, resume, reason, park = None, step, None, None
    if step == "separate-defects":
        m.update(work_class=out["work_class"], disposition=out["disposition"], evidence=out["evidence"])
        if out["disposition"] == "clarification-needed":
            question = out["handover"]["next"]
    elif step == "dedupe":
        m["dedupe"] = {k: out[k] for k in ("decision", "evidence", "compared")}
        decision = out["decision"]
        if decision == "duplicate":
            original = store.issue(out["original"])
            decision, original = _project_dedupe_keep(store, item, original, m)
        if decision == "duplicate":
            reason = _project_dedupe_close(store, item, original, m, out)
            if pin.get("process") == "operations-planning":
                _project_operations_duplicate(store, original, item)
            if m.get("reversal_question"):
                # The close repeats a reversed action; the operator's accepted justification is part of
                # the action, so it lives in the close reason with the decision.
                reason += " | Reversal accepted: " + str(m.get("operator_answer") or "no reason recorded")
        elif decision == "unresolved":
            park, referee = _classification_referee(m, out["question"], step)
            if referee:
                nxt = resume = referee
            question = None
        elif pin.get("process") == "operations-planning":
            q, nxt = pin["queue"], pin["next"]
        else:
            q = policy["class_queues"].get(m["work_class"])
            if q is None:
                # The classifier returned a class the profile no longer routes (e.g. after an intake
                # edit): close with the reason instead of crashing the projection and orphaning the item.
                q, reason = ("closed-with-reason", "Other work class: classifier returned unrouted "
                             f"work class {m['work_class']!r}")
            elif q.startswith("closed-"):
                # `out["evidence"]` explains why the item is not a duplicate. The reason the item left the
                # backlog is its classification (e.g. work_class=other), not the dedupe search log.
                reason = "Other work class: " + (m.get("evidence") or out["evidence"])
            elif q in policy["entry_steps"]:
                from .improvements import intake_shortcut
                q, nxt = intake_shortcut(m, q, policy["entry_steps"][q])
            else:
                reason = f"no entry step for routed queue {q!r}"
    elif step == "reproduce":
        m["reproduction"] = out["reproduction"]
        if out["status"] != "reproduced":
            q, nxt = "unreproducible-defects", "diagnostic-coverage"
    elif step == "bisect-blame":
        m["blame"] = out
    elif step == "assess-finding":
        m["finding"] = out
    elif step == "diagnostic-coverage":
        tasks = out.get("tasks") or []
        # Diagnostic coverage is optional: the model may propose cheap obvious diagnostics; unreproducible
        # evidence gaps are recorded as file observations rather than forcing an operations task.
        if pin.get("process") == "unreproducible":
            from .improvements import record_diagnostic_gaps
            gaps = list((m.get("reproduction") or {}).get("diagnostic_gaps") or [])
            if gaps:
                record_diagnostic_gaps(store, item, gaps,
                                       revision=m.get("source", {}).get("revision", ""))
        m["diagnostics"] = [*m.get("diagnostics", []), *(child_task(
            store, item, run, pin, t, criteria(t["criteria"]), t["assessment"], diagnostic=True)
            for t in tasks)]
        if q == "unreproducible-defects":
            rep = m.get("reproduction") or {}
            reason = "Not reproduced: " + (rep.get("reason") or "no failing test on the current revision")
    elif step == "group-operations":
        _project_group_operations(store, item, m, out, run)
    elif step == "review-file-memory":
        from .improvements import remove_file_observation_ids
        consumed = set(out.get("stale") or [])
        for promotion in out.get("promotions") or []:
            body = promotion["description"]
            aid = derived(iid, "memory-promotion",
                          [promotion["title"], body, promotion.get("observations")])
            ensure(store, id=aid, title=promotion["title"], description=body, issue_type="chore",
                   external_ref="sofa:file-memory:" + aid,
                   labels=["sofa:q-refactoring", "sofa:next-classify-indirect", "sofa:step-pending"],
                   metadata={"sofa": {
                       "schema_version": 1,
                       "source": {"path": m["source"]["path"],
                                  "revision": m["source"]["revision"],
                                  "entry_sha256": hashlib.sha256(body.encode()).hexdigest()},
                       "origin_run": run,
                       "origin": {"kind": "file-memory-review", "run": run,
                                  "observations": list(promotion.get("observations") or [])},
                       "work_class": "refactoring", "next_step": "classify-indirect"}})
            consumed.update(promotion.get("observations") or [])
        if consumed:
            remove_file_observation_ids(store, consumed)
        m["memory_review"] = {"promotions": len(out.get("promotions") or []),
                              "stale_removed": len(out.get("stale") or []), "run": run}
    elif step == "review-low-value-candidates":
        for group in out.get("groups") or []:
            body = group["description"]
            aid = derived(iid, "candidate-group",
                          [group["title"], body, group.get("candidates")])
            ensure(store, id=aid, title=group["title"], description=body, issue_type="chore",
                   external_ref="sofa:candidate-group:" + aid,
                   labels=["sofa:q-refactoring", "sofa:next-classify-indirect", "sofa:step-pending"],
                   metadata={"sofa": {
                       "schema_version": 1,
                       "source": {"path": m["source"]["path"],
                                  "revision": m["source"]["revision"],
                                  "entry_sha256": hashlib.sha256(body.encode()).hexdigest()},
                       "origin_run": run,
                       "origin": {"kind": "low-value-group", "run": run,
                                  "candidates": list(group.get("candidates") or [])},
                       "work_class": "refactoring", "next_step": "classify-indirect"}})
            for candidate in group.get("candidates") or []:
                store.close(candidate, "grouped into " + aid)
        m["candidate_review"] = {"groups": len(out.get("groups") or []), "run": run}
    elif step in ("scan-retrospectives", "compare-actual-to-estimate"):
        # One item per distinct finding, in internal-enhancements. The id derives from the finding's kind
        # and key, so a later run over the same finding lands on the same item and only moves the
        # watermark and bumps seen_count instead of filing a duplicate. A replay never reaches this
        # branch: the step_runs check above skips it, so replaying a trace files nothing new.
        filed = set()
        for f in out.get("findings") or []:
            fid = derived("sofa-self-improvement", "finding", [f["kind"], f["key"]])
            if fid in filed:
                continue
            filed.add(fid)
            # The watermark is this run's ordinal: the item records which run last saw the finding
            # without a timestamp a replay could not reproduce.
            watermark = len(m.get("step_runs", [])) + 1
            # Create first, and read the record only on the store's "already exists" answer (the same
            # contract ensure() reads). Reading first would fold a failed read into the StoreError
            # channel a missing id answers on, so a finding whose record could not be read would be
            # bumped as if it were a repeat. Any other create error is a fault: it fails the step
            # instead of being read as a never-filed finding.
            try:
                store.create(id=fid, title=f["title"], description=f["body"], issue_type="chore",
                             external_ref="sofa:finding:" + fid,
                             labels=["sofa:q-internal-enhancements"],
                             metadata={"sofa": {
                                 "schema_version": 1, "origin_run": run,
                                 "producer": "sofa-self-improvement",
                                 "finding_kind": f["kind"], "step": f["step"],
                                 "finding_key": f["key"],
                                 # The evidence grounds the finding, so the filed item carries it. Bounded
                                 # like the body: it is model output that reaches the tracker record. The
                                 # repeat arm below never rewrites it.
                                 "finding_evidence": str(f["evidence"])[:1000],
                                 "first_run": run, "last_run": run, "watermark": watermark,
                                 "seen_count": 1}})
            except StoreError as exc:
                if "already exists" not in str(exc):
                    raise
                prior = store.issue(fid)
                # The body is the item's digested source, so a repeat must not rewrite it; the repeat is
                # recorded in the metadata the runner owns instead.
                seen = prior["metadata"]["sofa"]
                seen.update(last_run=run, watermark=watermark,
                            seen_count=int(seen.get("seen_count") or 0) + 1)
                persist(store, prior)
    elif step.startswith("classify"):
        a = m["assessment"] = out["assessment"]
        m["disposition"] = a["disposition"]
        if "observation" in out:
            m["classification_observation"] = out["observation"]
        if a["disposition"] == "not-worth-it":
            q, nxt = "low-value-candidates", "low-value-candidates"
        else:
            fast = m.get("fast_track") or {}
            if fast.get("kind") == "evidence" and a["disposition"] == "assessed" and plannable(a):
                from .improvements import fast_track_criteria
                selected = fast_track_criteria(fast.get("evidence") or {})
                if selected:
                    m["design"] = ("Fast-tracked from complete internal evidence: "
                                   + encode(fast.get("evidence") or {}))
                    m["done_criteria"] = selected
                    defined = criteria(selected)
                    evidence = fast.get("evidence") or {}
                    location = str(evidence.get("location") or "").split(":", 1)[0].strip()
                    t = {"key": "fast", "title": item["title"],
                         "description": item["description"] + "\n\nPinned intake evidence: "
                                        + encode(evidence),
                         "criteria": [c["id"] for c in selected],
                         "touchpoints": [location] if location else [],
                         "depends_on": []}
                    m["plan"] = [t]
                    m["planned_tasks"] = [child_task(store, item, run, pin, t, defined, a,
                                                     diagnostic=False)]
                    nxt = "planned"
        if a["disposition"] != "not-worth-it" and not plannable(a):
            question = a.get("question") or "Supply the missing classification evidence: " + a["basis"]
            park, referee = _classification_referee(m, question, step)
            # Park when it repeated an answered question; otherwise let the referee answer it.
            if referee:
                nxt = resume = referee
            question = None
    elif step == "define-done":
        m.update(design=out["design"], done_criteria=out["criteria"])
        if pin.get("process") == "operations-planning":
            nxt = "planned"
    elif step == "understand-problem":
        m["problem"] = out["problem"]
    elif step == "scope-check":
        m["scope_check"] = {k: out[k] for k in ("in_scope", "reason")}
        if not out["in_scope"]:
            question = out["reason"]
    elif step == "design":
        m["design"] = out["design"]
        raw_verdict = out.get("design_verdict")
        # The model can return a verdict with whitespace; the gate question and the park reason are
        # one line each, so normalize it like the title before either is built.
        verdict = " ".join(str(raw_verdict).split()) if raw_verdict else ""
        # A verdict is model output and the gate question is one line: bound it here so a runaway
        # answer cannot push the question past what the operator surface renders or a tracker stores.
        verdict = verdict[:120]
        if verdict and m.get("work_class") == "enhancement":
            # A tracker title can carry a newline the reporter typed; the gate question is one
            # sentence, so collapse its whitespace or the rendered question breaks mid-title. It is
            # also reporter text of unbounded length, so bound it like the verdict, or a pasted
            # stack-trace in the title pushes the question past what the operator surface renders.
            named = " ".join(str(item.get("title") or "").split())[:120]
            # Parenthesized on purpose: an untitled item contributes no prefix at all, so the
            # question reads "Design for <id>: ..." and never starts with a stray space.
            prefix = (" " + named) if named else ""
            question = (f"Design for {item['id']}{prefix}: the design answer "
                        f"returned {verdict}. Approve to continue with this design, or deny to have "
                        f"it revised.")
            answered = approved_questions(m)
            if answered and restates(question, answered):
                # The operator already overruled this verdict; asking again means the answer was not
                # applied, not that a new decision exists. Fail visibly instead of opening another gate.
                park = "design repeated an answered question without applying the answer: " + question
                question = None
            # The ask below is shared with every step; name the resume target here so the block
            # states the full gate contract instead of relying on the ambient initial value.
            resume = "design"
    elif step == "plan-tasks":
        m["plan"] = out["tasks"]
        m["planned_tasks"] = [child_task(store, item, run, pin, t, criteria(m["done_criteria"]),
                                         m["assessment"], diagnostic=False) for t in out["tasks"]]
        nxt = "planned"
    if (not park and step in ("design", "incremental-design")
            and step in (policy.get("approval_gates") or [])):
        records = list(m.get("decisions") or [])
        if isinstance(m.get("decision"), dict):
            records.append(m["decision"])
        if not any(d.get("state") == "approved" and d.get("revisit") == step for d in records):
            raw = out.get("design") if out.get("design") is not None else m.get("design")
            try:
                design = structured_text(raw, "design") if raw is not None else ""
            except Refused:
                design = ""
            if not design:
                park = "gated design step settled without design text: " + step
            else:
                m["design"] = design
                revisions = m.get("design_revisions")
                m["design_revisions"] = {**(revisions if isinstance(revisions, dict) else {}),
                                         step: hashlib.sha256(design.encode()).hexdigest()}
                m["decision"] = {**(m.get("decision") if isinstance(m.get("decision"), dict) else {}),
                                 "revisit": step}
                question, resume = design, nxt
    # Repeating a reversed action needs its own reason. An item that was closed and then reopened must not
    # be silently closed the same way again: the model must say why the reopen was wrong and the close
    # was right, so a person decides. Once that decision is answered (operator_answer set) the close
    # proceeds and the reason carries the justification - a reopen is never undone without a word.
    if reason and "reversal_question" not in m:
        prior = reopened_after_close(store, iid)
        if prior and close_kind(prior.get("reason")) == close_kind(reason):
            m["reversal_question"] = question = (
                "This item was reopened after it was closed as %r. Repeating that close repeats a reversed "
                "action: state why the reopen was wrong and the close was right, or reject to keep it open."
                % " ".join(str(prior.get("reason") or "").split())[:160])
            reason = None
    return question, resume, reason, park, q, nxt


def project(store, iid, run, actor, trace, pin, out):
    with writer(store):
        item = store.issue(iid)
        m = item["metadata"]["sofa"]
        replay = trace in m.get("step_runs", [])
        # A replayed trace settles nothing new: it only finishes an interrupted projection, so it carries no
        # close reason of its own. Bind it before the branch, or the finish below reads an unbound name.
        reason = None
        if not replay:
            need(item["status"] == "in_progress" and item["assignee"] == actor, "lost planning claim")
            need("input_version" not in pin or pin["input_version"] ==
                 hashlib.sha256(encode(planning_input(m)).encode()).hexdigest(),
                 "planning input changed before publishing; reconcile the settled run")
            step, q, nxt, policy = pin["step"], pin["queue"], pin["next"], pin["policy"]
            question, resume, reason, park, q, nxt = _project_classify(
                m, out, q, nxt, step, store, item, run, pin, policy)
            m.update(step_runs=[*m.get("step_runs", []), trace], last_step_run=run, process_version=pin["version"])
            # The step settled and answered, so an earlier attempt's carried inspection evidence is spent.
            m.pop("research_carry", None)
            # A close-variant cursor from the step's own route carries no reason: spell the close reason out and
            # normalize the cursor before the labels are chosen. Guarded on question/park/reason so a gate or a
            # park still wins, exactly as the inline block did before the dispatch extraction.
            if not question and not park and not reason and isinstance(nxt, str) and nxt.startswith("closed"):
                reason = "Completed: " + step
                nxt = "closed"
            nxt, q, labels = _project_dispatch(store, item, m, run, policy, q, resume, question, reason, park,
                                               nxt)
            m["next_step"] = nxt
            flags = {}
            if (a := m.get("assessment")) and a["priority"] != "unknown":
                flags["priority"] = policy["ranks"]["priority"][a["priority"]]
            retries = {l for l in item.get("labels", []) if l.startswith(f"sofa:retry:{pin['process']}.{step}:")}
            persist(store, item, actor=actor, add=labels, remove=(set(cursor_labels(item)) | retries)-set(labels), **flags)
        _project_finish(store, iid, m, pin, run, reason)
