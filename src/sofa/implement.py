"""Run one implementation step (Requirements §1f) for a project-owned task.

One transition per worker, like the planning steps: the controller claims a task from
``ready-for-implementation`` (its ``sofa:next-<step>`` cursor label), this module runs the step and records the
new cursor and releases the claim. Model steps are one plain JSON turn against the operator-owned gateway,
metered and reserved through the same ledger; the implementer model and an independent verifier model are
separate pinned routes, so the ledger's model-independence rule is satisfied without relaxing it.

A worktree of the project repository on branch ``sofa/task-<id>`` holds the change. Compute steps (worktree,
check-build, review-prepare) never call a model; the checks are the profile's own operator-declared commands.
A worktree whose ``.git`` link is gone is quarantined aside - renamed, never deleted, so uncommitted work
survives - and rebuilt on the task branch, logging ``implement.worktree_quarantined`` with issue and path.
Nothing here runs a command named by a work item or a model.
"""

import difflib
import fnmatch
import hashlib
import os
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError

from . import forge
from .delivery import check_verification, execution_gaps, run_criteria
from .diff import DIFF_CHAR_LIMIT, DIFF_CONTEXT_LINES, render_diff
from .git_guard import forbid_destructive_git
from .gateway import NotDispatched, answer_problem, local_json, take_reported_cost, token_estimate
from diwan import Ledger, PROJECT_ACTOR as ACTOR, Refused, encode
from .model_values import (PROTECTION_VERDICTS, canonical_enum, canonicalize_step_output)
from .planning import criteria, cursor_labels, need, text
from .profile import ROOT, load_yaml, profile_name, resource
from .project import serving
from .project_config import (DEFAULT_VERIFIER_OUTPUT_TOKENS, ledger_path, load_workflow,
                             openrouter_rates)
from .runner import answer_schema, bundle_for_step, operator_boundary_note, reserve_classes, result


SYSTEM = ("You are one step of the Sofa software factory. Return exactly one JSON object and nothing else: no "
          "Markdown fence, no commentary, no tool calls. Every file you need is in the user message; return "
          "edits as exact literal substring replacements of the supplied content and never invent a file, a "
          "criterion or an item that was not supplied.")

PROCESSES = ("implement", "validate-and-merge", "internal-defect")
# The steps whose answer an independent model must give: the implementer may not verify its own work.
VERIFY = frozenset({"reproduce", "protect-tests", "verify-done", "verify-quality", "adversarial-review",
                    "referee", "risk-audit"})


@lru_cache(maxsize=None)
def _profile():
    """The loaded project profile, read once on first use.

    The local import keeps this module importable while the profile module is
    initialising, and the cache makes each graph lookup the same read.
    """
    from .profile import load_profile
    loaded, _versions = load_profile(ROOT, "sofa")
    return loaded


def _graph_steps(process_name: str) -> tuple[str, ...]:
    """The ordered step names a profile process graph declares.

    A profile that declares no such process (or two) is refused by name: the bare
    unpack raised a ValueError that named neither the process nor the profile, so a
    reader could not tell a renamed graph from a missing one.
    """
    profile = _profile()
    matches = [p for p in profile["processes"] if p["name"] == process_name]
    need(len(matches) == 1, "profile declares no single process named " + process_name)
    return tuple(step.strip() for step in matches[0]["graph"].split("->"))


def _model_steps(process_name: str) -> frozenset[str]:
    """The steps of a process graph whose mechanism is a model turn.

    A graph step the profile never defines is refused by name: the bare
    ``profile["steps"][step]`` lookup raised KeyError carrying only the step name, which named
    neither the process nor the missing definition, so a renamed step surfaced as an unreadable
    import failure instead of a diagnosable profile defect (conventions: a bad input is named).

    A defined step that carries no mechanism is refused the same way: the ``["mechanism"]`` index ran
    unchecked, so a profile edit that dropped that key passed the undefined-step need and then raised
    bare KeyError('mechanism') at import, naming neither the process nor the step.
    """
    profile = _profile()
    graph = _graph_steps(process_name)
    missing = [step for step in graph if step not in profile["steps"]]
    need(not missing, "process " + process_name + " declares undefined step(s): " + ", ".join(missing))
    untyped = [step for step in graph if "mechanism" not in profile["steps"][step]]
    need(not untyped, "process " + process_name + " declares step(s) with no mechanism: " + ", ".join(untyped))
    return frozenset(step for step in graph if profile["steps"][step]["mechanism"] == "model")


_IMPLEMENT_STEPS = _graph_steps("implement")
ORDER = _IMPLEMENT_STEPS[:-1]
CURSORS = _IMPLEMENT_STEPS
MODEL = _model_steps("implement")
# The referee has no fixed lifetime round budget. A new, distinct question is progress and may be asked;
# asking an identical (or nearly identical) question again means the loop has not moved, so the task is
# parked and a process-review item is escalated instead of asking a human to decide the task again.
REFEREE_SIMILARITY = 0.9
REFEREE_HISTORY = 50
# The keys each model step's answer must carry; the runner names them in the prompt so a json_object reply
# cannot drift into a shape the step cannot read.
STEP_KEYS = {
    "related-tasks": ["related", "evidence"],
    "reproduce": ["edits", "scenario", "expected", "observed", "diagnostic_gaps"],
    # Protect-tests needs a verdict and its guard declarations; edits and evidence are needed only
    # for the branches that add tests or explain an unprotected criterion, so they stay optional.
    "protect-tests": ["verdict", "guards"],
    # Implement has no fixed required key: edits are needed for real changes, while an evidenced
    # acknowledgement is accepted when head already satisfies the linked criteria.
    "implement": [],
    "merge-conflict": ["outcome", "edits", "reason"],
    "verify-done": ["integrity", "criteria"],
    "verify-quality": ["probability", "checklist"],
    "adversarial-review": ["verdict", "change_risk", "evidence", "findings"],
    "referee": ["decision", "root_cause", "allowed_paths", "instruction"],
    "risk-audit": ["change_risk", "perspectives", "reviewers", "rationale", "evidence"],
}
VALIDATE_MODEL = _model_steps("validate-and-merge")
# Every validate-and-merge cursor the dispatcher in `plan()` may receive: the complete graph, so a step the
# profile declares is dispatchable instead of stranding with "unknown validation step".
VALIDATE_STEPS = frozenset(_graph_steps("validate-and-merge"))
# The work class a task was classified as maps to a Conventional Commits type, so the subject line alone
# tells a reader what the change is.
COMMIT_TYPE = {"defect": "fix", "enhancement": "feat", "refactoring": "refactor", "ktlo": "chore",
               "operations": "chore"}
VERDICT_MARK = {"pass": "✅ PASS", "fail": "❌ FAIL", "unverifiable": "⚠️ unverifiable"}
INTEGRITY = {"sensors-intact": "acceptance tests left unchanged by the implementation",
             "sensors-touched": "acceptance tests were edited — review those edits closely",
             "out-of-scope": "the change was judged out of the task's scope"}
QUEUE = "ready-for-implementation"
OUT_QUEUE = "pull-request"
CORRECTION_DEFAULT = 2
# A reproduction attempt whose test the runner cannot trust gets one informed retry, then a person.
REPRODUCE_ATTEMPTS = 2
# A quarantine name (`<id>.broken-<stamp>`) takes a numeric suffix on collision; after this many, give up.
QUARANTINE_SUFFIX_MAX = 99

SECRET = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-or-v1-|gh[pousr]_)[A-Za-z0-9]{16,}")
# The raw spawn/read exception classes are named once here. Worker.git is the only place that normalizes a
# failed spawn into Refused (its literal catch is what the regression sensor pins); every other caller handles
# the refusal, or reads a best-effort file, through these tuples, so no caller catch has to spell them.
_SPAWN_ERRORS: tuple[type[BaseException], ...] = (OSError, subprocess.SubprocessError)
_READ_ERRORS: tuple[type[BaseException], ...] = (OSError, UnicodeDecodeError)


def next_step(step):
    at = ORDER.index(step)
    return ORDER[at + 1] if at + 1 < len(ORDER) else OUT_QUEUE


def normalized_verdict(verdict, edits):
    """The verdict is a label; the edits are the substance. A model that says protected but supplies guard
    additions is doing protected-after-additions, and one that says additions with none is protected."""
    if verdict == "protected" and edits:
        return "protected-after-additions"
    if verdict == "protected-after-additions" and not edits:
        return "protected"
    return verdict


def verdict_of(value):
    """Fold a protection verdict's spelling or translation onto one of the three the step accepts."""
    canonical = canonical_enum(value, PROTECTION_VERDICTS)
    if canonical in PROTECTION_VERDICTS:
        return canonical
    word = re.sub(r"[\s_]+", "-", str(value or "").strip().lower())
    if word.startswith("unprotected"):
        return "unprotected-with-reasons"
    if word.startswith("protected-after") or "protected-with" in word or "after-additions" in word:
        return "protected-after-additions"
    return "protected" if word == "protected" else word


def safe_path(path):
    text(path, "edit path")
    parts = PurePosixPath(path).parts
    need(parts and PurePosixPath(path).as_posix() == path and not PurePosixPath(path).is_absolute()
         and all(p not in (".", "..", ".git") and re.fullmatch(r"[A-Za-z0-9_.][A-Za-z0-9_. -]*", p)
                 for p in parts), "unsafe edit path: " + path)
    return path


def apply_edits(files, edits, *, allow_new=True, allow_ambiguous=False):
    """Apply the model's exact-substring edits to a {path: content} map and return the result.

    Pure: the caller supplies the current contents of the files the edits touch. An empty ``old`` creates a new
    file; any other ``old`` must appear exactly once in the supplied content — except a mutation
    (``allow_ambiguous``), where ``old`` may repeat and every occurrence is replaced: a deliberate wrong change
    is well defined for a token the source uses more than once, and the mutation proof still checks the guard
    fails under it."""
    out = dict(files)
    for edit in edits:
        need(isinstance(edit, dict), "edit must be an object")
        path = safe_path(edit.get("path"))
        old, new = edit.get("old"), edit.get("new")
        need(isinstance(old, str) and isinstance(new, str) and old != new, "invalid edit: " + path)
        if old == "":
            need(allow_new, "edit would create a file where creation is not allowed: " + path)
            if path in out:
                # A re-declared new file whose content is unchanged is already there: a rework that echoes the
                # same guard must not be refused (it also must not clobber a different file).
                need(out[path] == new, "edit would overwrite an existing file: " + path)
                continue
            out[path] = new
        else:
            count = out[path].count(old) if out.get(path) is not None else 0
            need(count >= 1 and (count == 1 or allow_ambiguous),
                 "edit preimage is missing or ambiguous: " + path)
            out[path] = out[path].replace(old, new, -1 if allow_ambiguous else 1)
        need(not SECRET.search(new), "possible secret in model edit: " + path)
    return out


def guard_edits(edits, prefix="tests/"):
    """A protection step may add tests, including a new case inside an existing test module, but it may not
    touch production code: every edit stays under the test tree. The verify-done step judges test integrity."""
    for edit in edits:
        path = safe_path(edit.get("path"))
        need(path.startswith(prefix), "protection may only touch tests: " + path)
    return edits


def touchpoint_path(raw):
    """A touchpoint names a file, optionally with a line range or symbol (``path:34`` or ``path:func``, also
    ``path::func``) or a trailing annotation (``path (new)``). The path is everything before the first colon,
    so spaces inside it (``Project Configuration/process.sofa.yaml``) survive."""
    value = re.split(r"\s+\(", str(raw).strip(), maxsplit=1)[0]
    return value.split(":", 1)[0].removeprefix("./").rstrip("/")


CITATION_MAX = 40
# A cited path is a token carrying a file extension and, where the criterion names one, its :line or :start-end
# suffix. The suffix is captured here and cut by touchpoint_path, so a citation and a touchpoint that name the
# same file resolve to the same {path: text} key.
CITATION = re.compile(r"[A-Za-z0-9_./-]+\.(?:py|yaml|yml|md|json|toml|ini|cfg|txt|sql|sh|html|css|js)"
                      r"(?::\d+(?:-\d+)?)?")


def citation_paths(m):
    """The file paths the done criteria and the design cite, sorted and bounded to 40.

    A criterion's artifact often names a file that is no touchpoint (``src/sofa/decisions.py:27-37``); the
    verifier cannot judge that criterion without the body (implement.py:774-775). The ``:line`` or
    ``:start-end`` suffix is stripped with ``touchpoint_path`` so it never becomes part of the ``{path: text}``
    key, a citation that climbs out of the tree or lives under ``.git`` is dropped rather than read, and the
    set is capped and sorted so the same task always assembles the same context.
    """
    texts = [c.get(key) for c in m.get("done_criteria") or [] if isinstance(c, dict)
             for key in ("artifact", "check", "expected")]
    design = m.get("design")
    if isinstance(design, str):
        texts.append(design)
    elif isinstance(design, dict):
        texts += [v for v in design.values() if isinstance(v, str)]
    found = set()
    for value in texts:
        if not isinstance(value, str):
            continue
        for token in CITATION.findall(value):
            path = touchpoint_path(token)
            parts = PurePosixPath(path).parts
            if path and ".." not in parts and ".git" not in parts and not PurePosixPath(path).is_absolute():
                found.add(path)
    return sorted(found)[:CITATION_MAX]


def line_excerpt(content, raw, limit=20):
    """A numbered excerpt of the lines a ``path:start-end`` touchpoint names. A mutation declaration must
    reproduce its preimage byte-for-byte, so echoing the declared lines back (whitespace included) lets the
    next turn copy them instead of re-guessing the indentation."""
    lines = content.splitlines()
    match = re.search(r":(\d+)(?:-(\d+))?\s*$", str(raw).strip())
    if match:
        start = int(match.group(1))
        end = int(match.group(2) or start)
    else:
        start, end = 1, len(lines) or 1
    start = max(1, min(start, len(lines) or 1))
    end = max(start, min(end, len(lines) or 1))
    return "\n".join("%d: %s" % (start + i, line) for i, line in enumerate(lines[start - 1:end][:limit]))


def integrity_verdict(statuses, declared=()):
    """The runner's test-integrity verdict from a ``git diff --name-status`` over the test tree: adding a new
    file is intact, and so is editing a file the task's touchpoints declare as its own; modifying, deleting or
    renaming any other existing test is touched. The model's label is advisory, so a mislabelled new-test-only
    change cannot deadlock the verifier."""
    for line in str(statuses).splitlines():
        parts = line.split("\t")
        status, path = parts[0].strip(), parts[-1].strip()
        if status and not status.startswith("A") and not scope_patterns_match(path, declared):
            return "sensors-touched"
    return "sensors-intact"


def merge_patch_removed(old, new):
    """RFC 7386 replace semantics for a dict tree: keys removed from ``new`` become explicit nulls.

    Store.update merges metadata with a JSON merge patch, so assigning a smaller map (for example a new
    review round's findings/open set, or the implementer's resolved responses) would otherwise leave every
    removed key from earlier rounds behind in storage and re-present stale findings forever.
    """
    if not isinstance(old, dict) or not isinstance(new, dict):
        return new
    out, changed = dict(new), False
    for key in old:
        if key not in new:
            out[key] = None
            changed = True
        elif isinstance(old.get(key), dict) and isinstance(new.get(key), dict):
            cleaned = merge_patch_removed(old[key], new[key])
            if cleaned is not new[key]:
                out[key] = cleaned
                changed = True
    return out if changed else new


def _glob_pattern(pattern):
    return any(ch in pattern for ch in "*?[")


def scope_patterns_match(path, patterns):
    """Whether a repo path matches any declared touchpoint/expansion (exact, directory, or glob)."""
    normalized = touchpoint_path(path)
    for declared in patterns or ():
        base = touchpoint_path(str(declared)).rstrip("/")
        if not base or base == ".":
            continue
        if normalized == base or normalized.startswith(base + "/"):
            return True
        if _glob_pattern(base) and fnmatch.fnmatchcase(normalized, base):
            return True
    return False


def safe_scope_path(path):
    """A repo-relative scope pattern: concrete files, directories, and ``*``/``?``/``[]`` globs are allowed.

    The edit path itself stays concrete (``safe_path``); this wider shape is for touchpoints, scope
    expansions and referee exceptions, which may legitimately widen to a directory or a justified glob.
    """
    text(path, "scope path")
    parts = PurePosixPath(path).parts
    need(parts and PurePosixPath(path).as_posix() == path and not PurePosixPath(path).is_absolute()
         and all(p not in (".", "..", ".git") and re.fullmatch(r"[A-Za-z0-9_.*?\[\] -]+", p)
                 for p in parts), "unsafe scope path: " + path)
    return path


def scope_path_exists(tree, path):
    """Whether a scope path names an existing file/directory or a glob matching at least one path."""
    root = Path(tree)
    if _glob_pattern(path):
        try:
            return any(root.glob(path))
        except ValueError:
            return False
        except _READ_ERRORS:
            return False
    return (root / path).exists()


def edit_in_scope(path, allowed, tree):
    """A declared touchpoint (file, directory or glob), or a new test file a criterion requires, is in scope.
    Editing any other existing file is not, so an implementer cannot revert a main fix to make a check pass."""
    normalized = touchpoint_path(path)
    if not allowed or normalized in {touchpoint_path(str(a)) for a in allowed}:
        return True
    if scope_patterns_match(normalized, allowed):
        return True
    return normalized.startswith("tests/") and tree is not None and not (tree / normalized).exists()


def referee_question(request):
    """Normalized text of one referee question, used for the no-progression repeat check."""
    kind = str(request.get("kind") or "").strip().lower()
    resume = str(request.get("resume") or "").strip().lower()
    reason = " ".join(str(request.get("reason") or "").split()).lower()
    return f"{kind} | {resume} | {reason}"


def referee_question_repeats(asked, question):
    """Whether a new question is identical or nearly identical to one already sent to the referee."""
    for prior in asked or ():
        prior = str(prior)
        if prior == question:
            return True
        if difflib.SequenceMatcher(None, prior, question).ratio() >= REFEREE_SIMILARITY:
            return True
    return False


NOT_NEEDED = frozenset({"none", "not needed", "not-needed", "n/a", "no edits needed"})


def optional_edits(out):
    """The reply's edit list, treating an omitted field or an explicit "not needed" statement as empty."""
    raw = (out or {}).get("edits")
    if raw is None or (isinstance(raw, str) and raw.strip().lower() in NOT_NEEDED):
        return []
    return raw


def parse_scope_expansion(out):
    """Validate an explicit touchpoint expansion: ``scope_expansion: [{path, reason}, ...]``.

    A task may need a path outside its planned touchpoints (including an existing protected test/pin).
    The exception is never silent: each entry carries a nonempty path and the reason the work needs it.
    Raises ValueError (so the model output loop re-asks) on malformed or unsafe entries.
    """
    raw = (out or {}).get("scope_expansion")
    if raw is None or (isinstance(raw, str) and raw.strip().lower() in NOT_NEEDED):
        return []
    if not isinstance(raw, list):
        raise ValueError("scope_expansion must be an array of {path, reason} objects")
    entries, seen = [], set()
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError("each scope_expansion entry must be an object with path and reason")
        raw_path, reason = entry.get("path"), entry.get("reason")
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ValueError("each scope_expansion entry needs a nonempty path")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("each scope_expansion entry needs a nonempty reason")
        try:
            path = safe_scope_path(touchpoint_path(raw_path.strip()))
        except Refused as exc:
            raise ValueError(str(exc)) from exc
        if path not in seen:
            entries.append({"path": path, "reason": reason.strip()})
            seen.add(path)
    return entries


def apply_scope_expansion(task, m, expansions, step):
    """Record explicit scope expansions on the task and return the newly declared paths.

    The expanded paths join ``touchpoints`` so implement/protect-tests/verify-done/review all see the
    enlarged scope; ``impl.scope_expansions`` keeps the per-step path/reason audit trail. The caller
    logs the event so an expansion is visible in the controller log and commit body too.
    """
    impl = m.setdefault("impl", {})
    if not expansions:
        return []
    touchpoints = list(m.get("touchpoints") or [])
    declared = {touchpoint_path(str(t)) for t in touchpoints}
    added = []
    records = list(impl.get("scope_expansions") or [])
    for entry in expansions:
        path = entry["path"]
        if path not in declared:
            touchpoints.append(path)
            declared.add(path)
            added.append(path)
        records.append({"path": path, "reason": entry["reason"], "step": step,
                        "head": impl.get("head"), "at": task.get("updated")})
    m["touchpoints"] = touchpoints
    impl["scope_expansions"] = records
    return added


def guard_cases(m):
    """The case names the protection step declared in its guards; a guard names one case or a ';'-separated
    list, and the runner may write it bare, Class.method or as a full dotted id."""
    names = set()
    for g in (m.get("impl") or {}).get("guards") or []:
        for part in str((g or {}).get("case") or "").split(";"):
            part = part.strip().split(".")[-1] if part.strip() else ""
            if part:
                names.add(part)
    return names


def guard_only_failures(report, guards):
    """Whether a red protection run failed only on the guards this step itself added.

    A guard whose artifact the change creates (a new module, a new document) is a red-until-implement
    acceptance test: it cannot be green before the change exists. When the only failing cases are the
    guards' own cases or the modules that carry them, keep the addition instead of discarding it;
    check-build still has to make the whole suite green after implementation, so a kept guard is never a
    way to leave a broken sensor."""
    failed = {name.split(".")[-1] for check in report.get("checks", []) for name in (check.get("failures") or [])}
    if not failed:
        return False
    declared = set()
    for g in guards or []:
        for part in str((g or {}).get("case") or "").split(";"):
            if part.strip():
                declared.add(part.strip().split(".")[-1])
        path = str((g or {}).get("path") or "")
        if path.endswith(".py"):
            declared.add(PurePosixPath(path).stem)
    return bool(declared) and failed <= declared


def dedupe_guards(guards):
    """Keep one guard per case. A reasoning model shown the existing guards echoes them back alongside the new
    ones, so the list grows; a duplicate whose mutation no longer matches the tree fails its proof and loops
    the step. The case is the sensor's identity, so the first declaration of each wins."""
    seen, out = set(), []
    for g in guards or []:
        case = str((g or {}).get("case") or "").strip()
        if case and case in seen:
            continue
        if case:
            seen.add(case)
        out.append(g)
    return out


def canonical_guard_criterion(criterion, done_criteria):
    """Map a guard's criterion label to its declared done-criterion id when it prefixes one.

    Protect-tests sometimes writes the criterion id followed by prose ("c11 rule present: ..."); the proof
    gate compares against exact done-criterion ids, so the stored guard/proof must carry the bare id.
    """
    value = str(criterion or "").strip()
    ids = [str(c.get("id")).strip() for c in done_criteria or []
           if isinstance(c, dict) and isinstance(c.get("id"), str) and c.get("id").strip()]
    if value in ids:
        return value
    for ident in sorted(ids, key=len, reverse=True):
        if (value.startswith(ident) and len(value) > len(ident)
                and not (value[len(ident)].isalnum() or value[len(ident)] in "_-")):
            return ident
    return value


def guard_gaps(m, proofs, rejections=(), include_rejections=True):
    """Name every done criterion without an executed guard proof, plus every stale guard rejection.

    The gate must never read a partial proof set as complete: a criterion whose proof is missing is named, a
    persisted done_criteria entry the gate cannot read is named rather than dropped, and a mutation the
    protection step must re-declare is named with its case. The set comparison mirrors the delivery acceptance
    check (src/sofa/delivery.py:388) without importing it. ``include_rejections=False`` lets the check-build
    caller leave readable rejections to its richer stale section instead of spending the store bound twice.
    """
    proven = set()
    for proof in proofs or []:
        ident = (proof or {}).get("criterion") if isinstance(proof, dict) else None
        if isinstance(ident, str) and ident.strip():
            proven.add(ident.strip())
    gaps = []
    for index, criterion in enumerate(m.get("done_criteria") or [], 1):
        # A non-dict entry, or one with no id, cannot be matched to a proof. Dropping it silently would let the
        # gate read an unreadable criterion as satisfied - the failure class this gate exists to close.
        ident = criterion.get("id") if isinstance(criterion, dict) else None
        if not isinstance(ident, str) or not ident.strip():
            gaps.append("done criterion %d is malformed and cannot be proof-checked" % index)
            continue
        if ident.strip() not in proven:
            gaps.append("criterion %s has no executed guard proof" % ident.strip())
    for index, record in enumerate(rejections or [], 1):
        # A rejection the gate cannot read is named for the same reason a malformed criterion is: skipped, the
        # guard stays invisible and the gate reads the refused proof set as complete.
        if not isinstance(record, dict):
            gaps.append("guard rejection %d is malformed and cannot be read" % index)
            continue
        if not include_rejections:
            # The correction already names this rejection in the richer stale section; repeating it here spent
            # the store bound on a duplicate line and pushed the criterion gaps out of the message.
            continue
        gaps.append("guard %s (%s) is stale: %s" % (record.get("case"), record.get("criterion"),
                                                    record.get("reason") or "rejected"))
    return gaps


# Bound of a stale-guard refusal: correct() stores reason[:1500], so the message caps its own entries and names
# the remaining cases in a tail instead of letting the join be cut mid-entry. Each shown entry now keeps
# only the occurrence count and the file (no excerpt), so three fit inside the bound and name more guards in
# full before the bare-name tail takes over.
STALE_SHOWN = 3
STALE_NAMES = 400
# The whole refusal, not only its entries, stays under correct()'s reason[:1500] store bound, so the tail the
# next turn re-declares from is never the part the store cuts off.
STALE_TOTAL = 1400
# The whole correction the check-build gate stores: correct() keeps reason[:1500]. One budget governs the proof,
# gap and stale sections, every part is added whole and trailing parts are counted in a tail note, so the stored
# message never ends in the middle of a case id or a gap line.
CORRECTION_TOTAL = 1500
CORRECTION_FLOOR = 200
PROOF_TOTAL = 400
GAP_TOTAL = 450


def bounded_lines(lines, limit, tail="and %d more line(s)"):
    """Join whole lines inside ``limit``, counting the dropped trailing ones in one tail note.

    A character cut ends the message in the middle of a case id or a gap line, and the next turn can neither
    match nor re-declare that entry; stopping at a line boundary costs only the count.
    """
    kept, used = [], 0
    for index, line in enumerate(lines or []):
        if not line:
            continue
        if kept and used + len(line) + 3 > limit:
            kept.append(tail % len([rest for rest in (lines or [])[index:] if rest]))
            break
        kept.append(line)
        used += len(line) + 3
    return " | ".join(kept)


def stale_guard_message(stale):
    """Name every refused guard mutation inside the correction bound, so the next protection turn can re-declare
    each one.

    ``correct`` stores ``reason[:1500]``; an unbounded join of every stale entry cut the tail entries' case names,
    so a multi-guard declaration arrived with nothing to re-declare for most of its guards. The first
    ``STALE_SHOWN`` entries keep their occurrence count and file, every remaining case is named in a bounded
    tail, and the whole message stays inside the bound.

    The repair is a re-declaration, never a preimage copy: the mutation is an optional fast path and the runner
    proves a re-declared guard differentially, so echoing the stored excerpt back only pushed real case names
    out of the stored reason. The head_excerpt record field stays for the proof; it is not repeated here.
    """
    parts = []
    for item in stale[:STALE_SHOWN]:
        case, count = item[0], item[1]
        # The file the mutation was declared against, when the caller supplies it: a multi-guard refusal that
        # names only the case leaves the next turn guessing which of several files to re-declare against.
        where = item[3] if len(item) > 3 and item[3] else ""
        entry = ("%s%s: the mutation's old occurs %d time(s) at head, not exactly once; re-declare case and "
                 "wrong_change; proof reruns differentially"
                 % (case, " (" + str(where) + ")" if where else "", count))
        parts.append(entry)
    # A tail entry keeps its file too: with several stale guards across files the case name alone does not
    # say which file the mutation was declared against, and the next turn must re-declare the case and its
    # wrong_change there while the proof reruns differentially. No preimage is copied from the file.
    rest = [(str(item[0]) + (" (" + str(item[3]) + ")" if len(item) > 3 and item[3] else ""))
            for item in stale[STALE_SHOWN:]]
    if rest:
        # Whole case names only: cutting the join at a character offset emitted a truncated id, and the next
        # turn could neither match nor re-declare it. The budget drops trailing names, never part of one.
        listed, used = [], 0
        for case in rest:
            if used + len(case) + 2 > STALE_NAMES:
                break
            listed.append(case)
            used += len(case) + 2
        tail = ", ".join(listed)
        if len(listed) < len(rest):
            tail = (tail + ", ...") if tail else "..."
        parts.append("and %d more stale guard(s): %s" % (len(rest), tail))
    message = "\n".join(parts)
    if len(message) > STALE_TOTAL:
        # Long case ids can still overflow the bound, so fall back to one name line per refused guard: the next
        # turn can re-read a file it is told to re-read, but it cannot re-declare a case whose name the store cut
        # off, so names outrank every other detail here. Each line is added whole and trailing lines are dropped
        # once the budget is spent: slicing the joined text ended the message in the middle of a case id, which
        # is the same unnameable refusal in another shape. A single line longer than the whole budget is kept
        # intact rather than trimmed, for the same reason.
        lines, used = [], 0
        for item in stale:
            line = ("%s%s: the mutation's old does not occur exactly once at head; re-declare case and "
                    "wrong_change" % (str(item[0]),
                                      " (" + str(item[3]) + ")" if len(item) > 3 and item[3] else ""))
            if lines and used + len(line) + 1 > STALE_TOTAL:
                break
            lines.append(line)
            used += len(line) + 1
        message = "\n".join(lines)
    return message


def unknown_case_message(cases, inventory, permitted):
    """Name why each guard case is not in the inventory: a case whose module collected nothing is a module that
    did not import (``did not collect``), while one whose module collected other cases is merely ``absent from
    the inventory``. The two want different repairs, so the message separates them and repeats the task's
    permitted files, which is what the next protection turn needs in order to repair itself.

    A case id's module is derived from both its ``module.Class`` and its ``module`` prefix: a function-style id
    has the same dot count as a ``pkg.module.Class`` one. A prefix only counts when it is the module (or module
    and class) of a collected entry, and the two-component prefix is counted only when the entry it came from
    carries a Class-style remainder: for a function-style entry that prefix is a bare package shared with
    unrelated modules, so counting it would turn a module that failed to import into a merely absent case.
    """
    known = set()
    for entry in inventory or []:
        value = str(entry or "")
        # A `_FailedTest` placeholder marks a module that did not import: its own id must never count as a
        # collected module, or the failure would be reported as a merely absent case name.
        if value.startswith("unittest.loader._FailedTest."):
            continue
        parts = value.split(".")
        # Only a Class-style remainder makes the two-component prefix a module. For a function-style id that
        # prefix is a bare package shared with unrelated modules, so counting it would report a module that
        # failed to import as a case name merely absent from a package that collected something else.
        class_style = len(parts) >= 3 and parts[-2][:1].isupper()
        known.update(part for part in (value.rsplit(".", 1)[0],
                                       value.rsplit(".", 2)[0] if class_style else "")
                     if part and part != value)
    missed, absent = [], []
    for case in cases:
        name = str(case or "")
        prefixes = {name.rsplit(".", cut)[0] for cut in (2, 1) if name.count(".") >= cut}
        if prefixes & known:
            absent.append(name)
        else:
            missed.append(name)
    parts = []
    if missed:
        parts.append("%s did not collect: the test module failed to import or was never discovered"
                     % ", ".join(missed))
    if absent:
        parts.append("%s absent from the inventory: the module collected, but no case carries that name"
                     % ", ".join(absent))
    return ("the guard case(s) are not registered tests in the inventory; " + " | ".join(parts)
            + "; the task's permitted files are " + permitted
            + "; use a supplied case name or add the test in edits")


def budget_note(cap):
    """Tell a reasoning model how to split a completion budget it cannot count: the hard cap covers reasoning
    plus answer, so state a reserve for the answer instead of equating the cap with the thinking allowance."""
    reserve = min(16384, max(2048, cap // 4))
    return ("Completion budget: %d tokens total, reasoning included. Keep at least %d tokens for the final "
            "answer and stop reasoning before the total would run out; the final answer is mandatory." % (cap, reserve))


# A park reason is free text (a forge note becomes one) and the forge renders a comment as Markdown, while the
# close path's own contract (tests/sofa/test_forge_close_guard.ReasonRenderingGuard) is that a reason is shown
# literally. Backslash-escaping the markup characters renders them as the characters themselves. The class
# carries the inline forms and the block-structure forms: a reason that embeds a multi-line forge note can have
# a line opening with '#' (heading) or '-'/'+' (list item), and an unescaped marker there renders structure
# instead of the reason text a reader was promised.
PARK_MARKUP = re.compile(r"([\\`*_\[\]<>|~#+\-])")


def park_comment(reason):
    """The reason as a Markdown-literal comment body: escaped markup, never rendered markup."""
    need(isinstance(reason, str) and reason.strip(), "park comment needs a reason")
    return PARK_MARKUP.sub(r"\\\1", reason)


def output_cap(route, m):
    """A task whose change needs a long answer may declare more head-room than the operator's default. A
    reasoning model can spend the whole budget before it writes anything, so the override may only raise the
    cap; the ledger still reserves the declared maximum."""
    override = (m.get("impl") or {}).get("max_output_tokens")
    if isinstance(override, int) and 0 < override <= 262144:
        return max(route["max_output_tokens"], override)
    return route["max_output_tokens"]


def reproduction_verdict(new_cases, report, edited_paths=()):
    """Judge one reproduction attempt from the executed checks: a trustworthy reproduction fails on the test
    that was just added. A test the runner never collected, or a suite that went red somewhere else, proves
    nothing about the reported defect.

    The new case is matched by name, and also by the module the edit added a test to: unittest reports a module
    that does not import cleanly in the exploration pass as a ``_FailedTest`` placeholder, whose id carries the
    module but not the case, so an exact name match would miss a real reproduction. The baseline was green
    before the edit, so a red suite after adding a test to one of the edited modules is that test failing."""
    unit = next((c for c in report.get("checks", []) if str(c.get("name", "")).startswith("unit")), {})
    failures = set(unit.get("failures") or [])
    names = {str(case).split(".")[-1] for case in new_cases}
    modules = {str(p)[:-3].replace("/", ".") for p in edited_paths if str(p).endswith(".py")}
    added = [str(case) for case in new_cases if any(str(case).endswith(m) for m in modules)]
    if not new_cases:
        return "uncollected", "the test is not collected by the project's unittest runner"
    if failures & names:
        return "reproduced", "the new test fails: " + ", ".join(sorted(failures & names))
    if not report.get("passed") and added and failures:
        return "reproduced", "the added test module fails: " + ", ".join(sorted(failures)[:6])
    if not report.get("passed"):
        seen = ", ".join(sorted(new_cases))[:300] or "nothing"
        red = ", ".join(sorted(failures)[:6]) or "nothing"
        return "wrong-failure", f"the checks are red but not on the new test; inspected {seen}; failing {red}"
    return "green", "the new test passes on the current revision"


_ACK_PATH = re.compile(
    r"(?<![\w/.-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+(?::[^\s,;]+)?"
    r"|[A-Za-z0-9_.-]+\.(?:py|md|ya?ml|json|jsonl|toml|txt))")


def _validate_noop_block(m, out, tree=None, gaps=None):
    """A no-edit reply may advance only with a noop row for every linked criterion, cited at head.

    A citation the base revision cannot present (``citation_gaps``) is refused by name: its line cannot be
    checked at head, so accepting it would record evidence nothing verified.
    """
    noop = out.get("noop")
    if not isinstance(noop, list) or not noop:
        return ("implement returned a noop block that is not a nonempty array; return noop as a JSON "
                "array of {id, path, excerpt} objects covering every linked criterion")
    defined = {str(c.get("id")) for c in m.get("done_criteria") or []
               if isinstance(c, dict) and c.get("id") is not None}
    seen = set()
    for entry in noop:
        if not isinstance(entry, dict):
            return "each noop entry must be an object with id, path and excerpt"
        ident = entry.get("id")
        path = entry.get("path")
        line = entry.get("line")
        excerpt = entry.get("excerpt")
        if not isinstance(ident, str) or not ident.strip():
            return "each noop entry needs a done criterion id"
        ident = ident.strip()
        if ident not in defined:
            return "noop names an unknown done criterion: " + ident
        if not isinstance(path, str) or not path.strip():
            return "each noop entry needs a nonempty path"
        if line is not None and (type(line) is not int or line < 1):
            return "each noop entry's optional line hint must be a positive integer"
        if not isinstance(excerpt, str) or not excerpt.strip():
            return "each noop entry needs nonempty excerpt evidence"
        path = path.strip()
        parts = PurePosixPath(path).parts
        if not parts or PurePosixPath(path).is_absolute() or ".." in parts or ".git" in parts:
            return "noop entry cites an unsafe path: " + path
        if gaps and path in gaps:
            # citation_gaps is a base-revision fact, so the refusal names that: the path may exist at the
            # recorded implement_head, and claiming absence at head sends the next turn after a fact this
            # check never established.
            return ("noop entry cites a path absent at the checked base revision: " + path
                    + "; its excerpt cannot be verified")
        if tree is not None:
            fp = Path(tree) / path
            if fp.is_symlink() or not fp.is_file():
                return "noop entry cites no existing file: " + path
            try:
                content = fp.read_text(encoding="utf-8")
            except _READ_ERRORS:
                return "noop entry cites an unreadable file: " + path
            # Locate by content: parallel changes move line numbers, so line is only a hint.
            if excerpt.strip() not in content:
                return "noop entry excerpt does not match head content: " + path
        seen.add(ident)
    missing = sorted(defined - seen)
    if missing:
        return "noop acknowledgement is missing done criteria: " + ", ".join(missing)
    return None


def implement_acknowledgement_problem(m, out, tree=None, gaps=None):
    """Validate a no-edit implement reply that says the candidate head already satisfies the criteria.

    Returns None when the acknowledgement names every done criterion with concrete file evidence, else a reason.
    """
    edits = optional_edits(out)
    if not isinstance(edits, list):
        return "edits must be an array"
    if edits:
        return None
    if "noop" in out:
        if "criteria" in out:
            # Both forms in one reply stored whatever the criteria array held: the noop branch returned before the
            # legacy citability checks, so the Worker wrote unverified rows beside the verified block. Refuse the
            # combination instead of storing evidence nothing checked (fail closed, one re-ask).
            return ("implement returned both a noop block and a criteria array; return the checked noop block "
                    "(a JSON array of {id, path, excerpt} objects) alone, or the edits the criteria require")
        return _validate_noop_block(m, out, tree, gaps)
    rows = out.get("criteria")
    if not isinstance(rows, list) or not rows:
        return ("implement returned no edits and no noop block; either return edits or a nonempty noop "
                "list naming each linked criterion id with its path and an excerpt from head")
    ids, texts = set(), []
    for row in rows:
        if not isinstance(row, dict):
            return "each no-op criterion row must be an object with id and evidence"
        ident, evidence = row.get("id"), row.get("evidence")
        if isinstance(evidence, list):
            evidence = " ".join(str(part) for part in evidence if isinstance(part, str))
        if not isinstance(ident, str) or not ident.strip() or not isinstance(evidence, str) or not evidence.strip():
            return "each no-op criterion row needs an id and nonempty evidence"
        ids.add(ident.strip())
        texts.append(evidence)
    defined = {str(c.get("id")) for c in m.get("done_criteria") or []
               if isinstance(c, dict) and c.get("id") is not None}
    missing = sorted(defined - ids)
    if missing:
        return "no-op acknowledgement is missing done criteria: " + ", ".join(missing)
    cited = []
    for match in _ACK_PATH.finditer("\n".join(texts)):
        path = match.group(1).rstrip(".,;:)]}\"'`").split(":", 1)[0]
        if path and ".." not in path.split("/") and path not in cited:
            cited.append(path)
    if not cited:
        return "no-op acknowledgement evidence cites no concrete file path"
    if tree is not None:
        root = Path(tree)
        if not any((root / path).exists() for path in cited):
            return ("no-op acknowledgement evidence cites no existing file: "
                    + ", ".join(sorted(cited)[:5]))
    return None


def validate_model_output(step, out, task, context):
    """Semantic answer contract checked inside the same-session repair loop.

    The JSON shape check only proves types; a reply with the right shape can still be missing the
    load-bearing information a step owns (edits, guard cases, criterion verdicts). Raising ValueError
    here turns that into one more request in the already-open model conversation instead of a step
    correction that charges the item's budget.
    """
    if isinstance(out, dict):
        canonicalize_step_output(step, out)
    m = ((task or {}).get("metadata") or {}).get("sofa") or {}
    impl = m.get("impl") or {}
    if step == "related-tasks":
        related = out.get("related")
        if not isinstance(related, list) or not all(isinstance(x, str) and x.strip() for x in related):
            raise ValueError("related must be an array of task ids")
        offered = set(context.get("candidate_ids") or impl.get("candidate_ids") or [])
        if offered and not set(related) <= offered:
            raise ValueError("related names an item that was not offered: "
                             + ", ".join(sorted(set(related) - offered)))
    elif step == "protect-tests":
        parse_scope_expansion(out)
        verdict = verdict_of(out.get("verdict"))
        if verdict not in ("protected", "protected-after-additions", "unprotected-with-reasons"):
            raise ValueError("unknown protection verdict: " + repr(out.get("verdict")))
        guards = out.get("guards")
        if not isinstance(guards, list) or not all(isinstance(g, dict) and str(g.get("case") or "").strip()
                                                   for g in guards):
            raise ValueError("guards must be an array of objects each naming a registered case")
        edits = optional_edits(out)
        if isinstance(edits, list) and edits:
            try:
                guard_edits(edits)
            except Refused as exc:
                raise ValueError(str(exc)) from exc
        if verdict == "unprotected-with-reasons" and not str(out.get("evidence") or "").strip():
            raise ValueError("unprotected-with-reasons needs evidence naming the missing guard: "
                             "include a nonempty top-level evidence string")
    elif step == "implement":
        parse_scope_expansion(out)
        edits = optional_edits(out)
        if not isinstance(edits, list):
            raise ValueError("edits must be an array")
        if not edits:
            problem = implement_acknowledgement_problem(m, out, None, (context or {}).get("citation_gaps"))
            if problem:
                raise ValueError(problem)
        else:
            _validate_edit_preimages(edits, context.get("sources") or {})
        raw_drive = out.get("drive_by")
        if raw_drive is not None:
            offered = {o.get("id") for o in context.get("drive_by_observations") or [] if isinstance(o, dict)}
            if not isinstance(raw_drive, list):
                raise ValueError("drive_by must be an array of {observation, edits} objects")
            for entry in raw_drive:
                if not isinstance(entry, dict) or not isinstance(entry.get("observation"), str) \
                        or not isinstance(entry.get("edits"), list) or not entry["edits"]:
                    raise ValueError("drive_by entry needs an observation id and nonempty edits")
                if offered and entry["observation"] not in offered:
                    raise ValueError("drive_by names an observation that was not offered: "
                                     + entry["observation"])
    elif step == "verify-done":
        if out.get("integrity") not in ("sensors-intact", "sensors-touched", "out-of-scope"):
            raise ValueError("integrity must be sensors-intact, sensors-touched or out-of-scope")
        rows = out.get("criteria")
        if not isinstance(rows, list):
            raise ValueError("criteria must be an array of criterion verdicts")
        defined = {c.get("id") for c in m.get("done_criteria") or [] if isinstance(c, dict)}
        seen = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("each criterion verdict must be an object")
            ident, verdict, evidence = row.get("id"), row.get("verdict"), row.get("evidence")
            if not isinstance(ident, str) or not ident.strip():
                raise ValueError("criterion verdict needs an id")
            if verdict not in ("pass", "fail", "unverifiable"):
                raise ValueError("criterion %s has an invalid verdict %r" % (ident, verdict))
            if not isinstance(evidence, str) or not evidence.strip():
                raise ValueError("criterion %s needs evidence" % ident)
            seen.append(ident)
        if defined and (len(seen) != len(defined) or set(seen) != defined):
            raise ValueError("criteria must cover exactly the supplied done criteria: "
                             + ", ".join(sorted(defined)))
    elif step == "verify-quality":
        probability = out.get("probability")
        if probability is not None and not (type(probability) in (int, float) and 0 <= probability <= 1):
            raise ValueError("probability must be a number from 0 to 1 or null")
        checklist = out.get("checklist")
        if not isinstance(checklist, dict) or not checklist or not all(
                isinstance(v, str) and v.strip() for v in checklist.values()):
            raise ValueError("checklist must map each assigned item to nonempty evidence")
    elif step == "referee":
        if out.get("decision") not in ("allow_exception", "retry", "park"):
            raise ValueError("decision must be allow_exception, retry or park")
        if not isinstance(out.get("root_cause"), str) or not out["root_cause"].strip():
            raise ValueError("root_cause must be nonempty text")
        if not isinstance(out.get("instruction"), str) or not out["instruction"].strip():
            raise ValueError("instruction must be nonempty text")
        if not isinstance(out.get("allowed_paths"), list):
            raise ValueError("allowed_paths must be an array")
        if "criteria" in out and out.get("criteria") is not None:
            if not isinstance(out["criteria"], list):
                raise ValueError("criteria must be an array when the referee amends it")
            try:
                criteria(out["criteria"])
            except Refused as exc:
                raise ValueError("invalid amended criteria: " + str(exc)) from exc
        gate = out.get("operator_gate")
        if out.get("decision") == "park":
            if not isinstance(gate, dict):
                raise ValueError("park needs operator_gate with problem, decision, consequences and "
                                 "options or alternatives")
            from .decisions import validate_gate_details
            try:
                validate_gate_details(gate)
            except Refused as exc:
                raise ValueError("operator_gate: " + str(exc)) from exc
        elif gate is not None:
            raise ValueError("operator_gate is only valid when decision is park")
    elif step == "merge-conflict":
        if out.get("outcome") not in ("resolved", "unresolvable"):
            raise ValueError("outcome must be resolved or unresolvable")
        if not isinstance(out.get("edits"), list):
            raise ValueError("edits must be an array")
        if not isinstance(out.get("reason"), str) or not out["reason"].strip():
            raise ValueError("reason must be nonempty text")
    elif step == "adversarial-review":
        if out.get("verdict") not in ("LGTM", "reject", "blocked"):
            raise ValueError("verdict must be LGTM, reject or blocked")
        if out.get("change_risk") not in ("low", "medium", "high", "extreme"):
            raise ValueError("change_risk must be low, medium, high or extreme")
        if not isinstance(out.get("evidence"), str) or not out["evidence"].strip():
            raise ValueError("evidence must be nonempty text")
        if not isinstance(out.get("findings"), list):
            raise ValueError("findings must be an array")


def _validate_edit_preimages(edits, sources):
    """Reject an edit whose exact preimage cannot match the supplied source before ending the model session."""
    if not isinstance(sources, dict):
        return
    files = {str(k): v for k, v in sources.items() if isinstance(v, str)}
    for edit in edits:
        if not isinstance(edit, dict):
            return
        path, old, new = edit.get("path"), edit.get("old"), edit.get("new")
        if not (isinstance(path, str) and isinstance(old, str) and isinstance(new, str)):
            return
        if path not in files:
            if old == "":
                files[path] = new
            continue
        if old == "":
            if files[path] != new:
                raise ValueError("edit would overwrite existing file: " + path)
            files[path] = new
            continue
        count = files[path].count(old)
        if count != 1:
            raise ValueError("the proposed edit preimage for %s is %s; copy the supplied source lines exactly"
                             % (path, "missing" if count == 0 else "ambiguous"))
        files[path] = files[path].replace(old, new, 1)


def mutation_occurs(tree, path, old):
    """True only when the exact ``old`` preimage is present in the tree's file at ``path``.

    The staleness precheck runs before any worktree is created, so a guard whose declared preimage the
    implementation already rewrote is rejected instead of being retried as an ambiguous edit. A missing file,
    a symlink (a proof may never write through a link) and an undecodable file are all False, so only the tree's
    own regular file can satisfy the check.
    """
    if not (isinstance(old, str) and old):
        return False
    value = str(path or "")
    parts = PurePosixPath(value).parts
    if not parts or PurePosixPath(value).is_absolute() or ".." in parts:
        return False
    fp = Path(tree) / value
    if fp.is_symlink() or not fp.is_file():
        return False
    try:
        return old in fp.read_text(encoding="utf-8")
    except _READ_ERRORS:
        return False


def contradicted_records(out, records=None):
    """The pass or unverifiable verdicts the executed criterion run behind them contradicts.

    check-build executes the done criteria at the revision it verified. A record that exited nonzero is
    evidence against a verdict claiming a pass. Any executed record is evidence against an unverifiable
    verdict, which claims no run could answer the criterion: a zero exit refutes that claim too, and parking
    there told the operator no run existed while a passing run sat in the store. Reading the records here
    names the contradiction in the corrective text, while a verdict with no run behind it keeps the
    person-park rule.
    """
    found = []
    for c in (out or {}).get("criteria") or []:
        if not isinstance(c, dict) or c.get("verdict") not in ("pass", "unverifiable"):
            continue
        record = (records or {}).get(c.get("id"))
        if not (isinstance(record, dict) and record.get("status") == "executed"):
            continue
        if c.get("verdict") == "pass" and not record.get("exit"):
            # A pass over a zero-exit run is the evidence the pass claims; only a nonzero exit refutes it.
            continue
        found.append((c, record))
    return found


class Worker:
    """One task's implementation: a worktree, the model turns, the checks and the pull request."""

    def __init__(self, repo, state, store, ledger, op, profile, files, versions, stamp, path, log=None):
        self.repo, self.state, self.store, self.ledger = Path(repo), Path(state), store, ledger
        self.op, self.p, self.files, self.versions = op, profile, files, versions
        self.stamp, self.path = stamp, Path(path)
        self.log = log or (lambda *a, **k: None)
        self.bands = load_yaml(resource(ROOT, "Project Configuration/estimate-bands.yaml").read_bytes())["bands"]
        self.risk = {level["name"]: level["effect"]
                     for level in load_yaml(resource(ROOT, "Project Configuration/risk.yaml").read_bytes())["levels"]}
        self.severity = {level["name"]: level["effect"]
                         for level in load_yaml(resource(ROOT, "Project Configuration/severity.yaml").read_bytes())["levels"]}

    # --- configuration and model routing -------------------------------------------------
    def pinned(self, name):
        data = self.files[name].read_bytes()
        need(hashlib.sha256(data).hexdigest() == self.versions[name], "skill or vocabulary changed during dispatch")
        return data.decode("utf-8-sig")

    def settings(self):
        op = self.op
        return dict(strata_model=op["model"], copilot_variants={}, step_timeout=str(op["timeout"]) + "s",
                    gate_timeout="7d", recent_closed_window="30d", diagnostic_task_limit=3, stall_timeout="5m",
                    planner_rates=dict(input=op.get("input_usd_per_token", 0), output=op.get("output_usd_per_token", 0)),
                    budget_classes=reserve_classes(op, (op.get("input_usd_per_token", 0),
                                                        op.get("output_usd_per_token", 0),
                                                        op.get("verifier_input_usd_per_token", 0),
                                                        op.get("verifier_output_usd_per_token", 0))),
                    host_limits=dict(cpu=1, memory_bytes=64 << 20, workspace_bytes=64 << 20,
                                     min_free_memory_bytes=128 << 20, min_free_disk_bytes=256 << 20))

    def route(self, step, meta=None):
        """The route for a step: the verifier for protection and verification, the implementer otherwise.

        Task metadata may escalate the implementer model: ``model_override`` names an alias, and
        ``model_escalation``, when it lists any alias, is the allow-list that alias must appear in. The route
        record carries the alias's catalog rates when the gateway catalog prices that alias, else the base
        profile rates; the budget reservation is unaffected and keeps pricing from the profile's rates in
        ``model_turn``. An override may not name the verifier's model, and the verifier route follows neither
        key.
        """
        op = self.op
        meta = meta or {}
        if step in VERIFY:
            model = text(op.get("verifier_model"), "verifier model")
            need(model != op["model"], "the verifier must differ from the implementer")
            rates = (op.get("verifier_input_usd_per_token", 0), op.get("verifier_output_usd_per_token", 0))
            # A reasoning verifier spends most of its budget before the answer; default it above the
            # implementer's cap so a long deliberation cannot truncate the JSON the step must return.
            output = op.get("verifier_output") or max(op["output"], DEFAULT_VERIFIER_OUTPUT_TOKENS)
        else:
            model, rates = op["model"], (op.get("input_usd_per_token", 0), op.get("output_usd_per_token", 0))
            override = meta.get("model_override")
            alias = override.strip() if isinstance(override, str) else ""
            if alias:
                allowed = meta.get("model_escalation") or []
                need(not allowed or alias in allowed, "unregistered model override: " + alias)
                need(alias != op.get("verifier_model"), "model override may not select the verifier")
                model = alias
                rates = openrouter_rates().get(alias, rates)
            output = op["output"]
            if step == "merge-conflict":
                # The resolver also reasons before emitting exact-edit JSON; a 32k implementer cap can be
                # exhausted by deliberation before the edits finish, truncating the answer. Give it the same
                # long-answer headroom as the verifier.
                output = max(output, DEFAULT_VERIFIER_OUTPUT_TOKENS)
        return dict(provider="strata", model=model, version=model, options={}, input_usd_per_token=rates[0],
                    output_usd_per_token=rates[1], max_output_tokens=output)

    def band(self, step, meta=None):
        name = self.p["steps"][step]["cost"]
        band = next(b for b in self.bands if b["name"] == name)
        boost = (meta or {}).get("budget_boost")
        if type(boost) is int and boost > 0:
            band = {**band, "max_iterations": band["max_iterations"] + boost}
        return band

    def model_turn(self, task, step, context, *, process="implement", perspective=None):
        """One metered model turn for `step`; returns (object, run) with the run still settling-finalizable.

        The turn goes straight to the operator-owned gateway (StaticModel), not through the OpenCode agent
        wrapper: a delivery step reads the files it needs from the revision-bound inputs and returns one JSON
        object, so it needs no tools and must not be primed as a bash/tool agent.
        """
        from .project_planner import StaticModel
        meta = task["metadata"]["sofa"]
        route = self.route(step, meta)
        route = {**route, "max_output_tokens": output_cap(route, meta)}
        bundle = bundle_for_step(self.settings(), self.p, self.versions, self.stamp, self.pinned,
                                 process, step, self.op["owner"])
        bundle["routes"] = [route]
        bundle["delivery"] = True
        bundle["prompt"] += "\n" + budget_note(route["max_output_tokens"])
        bundle["prompt"] += operator_boundary_note(meta)
        directive = context.get("referee_directive")
        if isinstance(directive, dict):
            bundle["prompt"] += (
                "\n\nREFEREE DIRECTIVE — MANDATORY INSTRUCTION, NOT OPTIONAL METADATA:\n"
                + encode(dict(directive))
                + "\nFollow this directive exactly in this step; do not repeat the previous attempt unchanged. "
                  "If carrying it out requires an operation this step cannot perform, make the closest permitted "
                  "edits and state the limitation clearly. Returning the same failed state will be treated as "
                  "a process failure and escalated.\n")
        if step in ("related-tasks", "implement", "merge-conflict", "referee"):
            # A reasoning model otherwise spends most of an enormous budget before the answer (protect-tests
            # measured ~30k reasoning tokens for a ~2 KB test). The answer here is a small JSON object whose
            # edits are exact-diff; short reasoning is the right trade. This line is about code edits: a guard
            # is declared by the wrong change it names, not by an implementation preimage.
            bundle["prompt"] += ("\nReason concisely. The answer is a small JSON object and every code edit is a "
                                 "minimal {path,old,new} diff that must match the file exactly once; keep your "
                                 "reasoning short and spend the budget on the answer, not on a long trace.")
        if perspective:
            bundle["prompt"] += "\n" + bundle["perspectives"][perspective]
        if step == "protect-tests":
            bundle["prompt"] += ("\nDeclare each guard by the wrong change it catches, in the shape "
                                 "{criterion, path, case, wrong_change}: name wrong_change, never transcribe an "
                                 "implementation preimage. Guards are proven by the runner deterministically: the "
                                 "guard case must fail on the implementation reverted to the protection base and "
                                 "pass at head. An exact {path,old,new} mutation is optional and only a fast path; "
                                 "a stale one falls back to differential proof automatically. "
                                 "Keep your reasoning short and spend the budget on the answer: a protection "
                                 "turn measured ~30k reasoning tokens for a ~2 KB test, so state the shape "
                                 "and stop there.")
        if step in ("implement", "protect-tests"):
            bundle["prompt"] += ("\nIf the work needs a path outside the task's declared touchpoints (including an "
                                 "existing protected test or pin), declare it explicitly in scope_expansion: an array "
                                 "of {path, reason} objects naming the path and why the task needs it. The runner "
                                 "records the expansion on the task, commit and review context; never hide an "
                                 "out-of-scope edit, and never weaken or delete an assertion.")
        if step == "implement":
            bundle["prompt"] += ("\nIf the candidate head already satisfies every done criterion or review finding, "
                                 "return edits as [] (or omit edits) with either a criteria array where each row "
                                 "names the criterion id and cites an existing path plus a symbol, content excerpt "
                                 "or line hint as evidence, or `noop` as a JSON array of {id, path, excerpt} "
                                 "objects covering every done criterion (excerpt verbatim from head; line is an "
                                 "optional hint). `noop` must be an array, never an object/map keyed by criterion "
                                 "id, and never send both `noop` and `criteria`. The runner verifies the evidence "
                                 "content and check-build, verify-done and review still run. Do not invent edits "
                                 "just to fill a required field, and do not reject or spend time re-deriving a "
                                 "cited line that moved: the current source/diff is authoritative.")
        if step == "verify-done":
            bundle["prompt"] += ("\nFor each criterion give a verdict and, when it is not pass, state in "
                                 "evidence the exact change that would make it pass. Executed criterion records "
                                 "are supplied under criterion_records when they were run at this candidate "
                                 "head; judge each verdict against the command and exit recorded there, so a "
                                 "pass contradicting a nonzero exit is refused. Use unverifiable only "
                                 "when the check needs evidence no step can produce, and name the missing "
                                 "evidence: an unverifiable criterion stops the task for a person, so never "
                                 "use it to avoid deciding. Judge every verdict against the executed criterion "
                                 "records: a pass contradicting an executed nonzero exit is refused, never a pass, "
                                 "and a pass contradicted by its executed record never stands; beside the "
                                 "executed-record-is-not-unverifiable rule, an executed record also refutes an "
                                 "unverifiable verdict."
                                 "\nTest integrity: the acceptance set is the tests the protection step added; "
                                 "adding them is intact. sensors-touched only when this implementation modified "
                                 "or deleted an existing acceptance test relative to the protection commit — a "
                                 "new test file is intact, and the diff to judge is the implement commit, not "
                                 "the new test file. The runner computes the verdict from that diff and overrides "
                                 "your label, so return sensors-intact unless you are sure an existing acceptance "
                                 "test was edited or deleted; never return out-of-scope here, scope is the review's."
                                 "\nA criterion that asks for a module green at a base revision is satisfied by "
                                 "the recorded baseline check: the runner already executed the full suite at the "
                                 "revision this change is based on (`baseline`, with its own revision and "
                                 "result). Accept that baseline as the evidence and return pass — do not demand "
                                 "a run at the exact commit the criterion names, since the base a branch is "
                                 "built on may be newer than the commit the criterion cites. Call it unverifiable "
                                 "only when no baseline is supplied at all.")
        if step == "verify-quality":
            bundle["prompt"] += ("\nKey the checklist by these review items, each mapped to its evidence: "
                                 + encode(self.p["steps"]["verify-quality"]["checklist"]))
        if step == "implement" and context.get("review_findings_to_address"):
            bundle["prompt"] += ("\nThis is a rework. For every review finding supplied, include `resolved`: a map "
                                 "from the finding's signature to one line on what this change did to resolve it, or "
                                 "why it cannot be resolved in this change. Address every finding; do not silently "
                                 "drop one.")
        if step == "implement" and context.get("drive_by_observations"):
            bundle["prompt"] += ("\nSmall file-memory observations are supplied under drive_by_observations. You "
                                 "may fix one or two only when they stay inside the task's existing touchpoints, "
                                 "are immediately obvious, need no new design/API/config/dependency, preserve risk, "
                                 "and fit within a small edit (<=50 lines or 10% of the task diff). List each one "
                                 "in the optional `drive_by` array as {observation: id, edits: [...]}; omit it "
                                 "when you fix none. Anything larger or unrelated must be left in file memory for "
                                 "the scheduled review.")
        if step == "reproduce":
            bundle["prompt"] += ("\nThe runner runs the project checks exactly as configured; the unit suite is "
                                 "`PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'`, so the test must be a "
                                 "unittest.TestCase in tests/test_*.py — a pytest-style free function is not "
                                 "collected. A test that is not collected, or that fails for a reason other than "
                                 "the reported symptom, is not a reproduction.")
        if step == "adversarial-review":
            bundle["prompt"] += ("\nThe runner supplies each guard's executed proof (deterministic differential "
                                 "revert or optional textual mutation fast path) and the test inventory; a proof that "
                                 "is already present is evidence — judge against it instead of asking for it to be "
                                 "run again.")
        if step == "referee":
            request = ((meta.get("impl") or {}).get("referee_request")
                       if isinstance(meta.get("impl"), dict) else None) or {}
            bundle["prompt"] += ("\nThe referee request under referee_request carries the kind, the concrete "
                                 "failure and the requested resume step. You may widen scope visibly: return "
                                 "decision allow_exception with the concrete files, directories or globs needed "
                                 "(allowed_paths) and the justification in root_cause/instruction; the runner "
                                 "records the expansion on the task, commit and review. Return retry with a "
                                 "concrete changed instruction for a mechanical/repairable failure, or park only "
                                 "for a genuine product/scope preference or unavailable permission. When the "
                                 "failure is a malformed or unexecutable criterion binding you may include a "
                                 "replacement `criteria` array of full criterion objects "
                                 "{id, kind, check, expected, artifact} preserving the original intent and "
                                 "assertion strength. Never weaken or delete a guard test merely to make "
                                 "verification pass.")
            if request.get("kind") == "risk_approval":
                bundle["prompt"] += ("\nThis request is a release-time risk approval: decide whether this work "
                                     "order can proceed to implementation. Its assessment, design, criteria, "
                                     "touchpoints and rollback are supplied. If the scope, design and rollback "
                                     "are concrete and review will catch defects, approve by returning decision "
                                     "allow_exception with allowed_paths [] and an instruction to proceed. Do not "
                                     "park for internal implementation, design, cost or technical-detail choices "
                                     "the model can reason itself; park only for a genuine product/scope "
                                     "preference or unavailable permission that repository evidence cannot settle.")
        if step == "adversarial-review":
            bundle["prompt"] += ("\nBe adversarial: check the diff against each done criterion and the "
                                 "promised behavior and look for a defect the implementer missed. Verdict: "
                                 "LGTM only when the change is correct and every criterion and promise you "
                                 "can check holds — you may still attach trivial/minor follow-ups; reject "
                                 "with at least one finding when a defect, a missing or weakened test, an "
                                 "unmet criterion or an unverified claim must be fixed before merge; blocked "
                                 "only when the evidence is insufficient to judge. Do not rate a concern "
                                 "'unknown' to avoid deciding — an unknown finding blocks the merge, so "
                                 "either resolve it or set the verdict accordingly. In each finding, "
                                 "attribution is exactly one of introduced, newly-exposed, "
                                 "pre-existing-unrelated, and severity is exactly one of trivial, minor, "
                                 "major, critical, unknown. Attribution sets scope: introduced (this change "
                                 "caused it) and newly-exposed (this change made an existing problem "
                                 "reachable) are fixed here; pre-existing-unrelated (already on main, not "
                                 "caused by this change) is filed as separate work and must not hold this "
                                 "pull request.")
        keys = STEP_KEYS.get(step, [])
        if keys:
            bundle["prompt"] += ("\nUse the shortest answer that satisfies this step. Required keys (in addition to "
                                 "the retrospective and handover objects): " + encode(keys))
        else:
            bundle["prompt"] += ("\nUse the shortest answer that satisfies this step. No fixed keys are required "
                                 "beyond the retrospective and handover objects; include only the elements this "
                                 "step needs and omit fields that are unnecessary.")
        band = self.band(step, meta)
        classes = reserve_classes(self.op, (self.op.get("input_usd_per_token", 0),
                                            self.op.get("output_usd_per_token", 0),
                                            self.op.get("verifier_input_usd_per_token", 0),
                                            self.op.get("verifier_output_usd_per_token", 0)))
        budget = classes[band["budget_class"]]
        pin = dict(item=task["id"], family=task["id"], step=step, process=process, routes=[route],
                   tokens=budget["tokens"], iterations=band["max_iterations"], allowance=1,
                   reserve_usd=budget["usd"],
                   claim_actor=ACTOR, base=context.get("base"), priority=task["priority"],
                   perspective=perspective, step_log=str(self.path))
        try:
            run = self.ledger.admit([pin])
        except Refused as exc:
            # Refused before a reservation existed: the pool is paused (a transient unreconciled request, a
            # spent budget, or a recovery hold) or the item's slot is already taken. Nothing was reserved and
            # nothing was sent, so this is a deferral, not a step failure — surface it as a pre-inference
            # refusal so the controller returns the claim without charging the item a retry. A fatal exit here
            # is what let one paused pool cascade into holds across every other in-flight step. Sofa's own
            # project-ledger cap (HardLimit and the paused pool reason) is named as such, not as provider credit.
            reason = str(exc)
            if reason.startswith("budget-exhausted"):
                reason = "sofa ledger budget-exhausted: " + reason
            raise NotDispatched(reason) from exc
        if run is None:
            raise Refused("no budget for implementation step " + step)
        gateway = StaticModel(dict(self.op, model=route["model"]), self.log, repo=self.repo)
        try:
            gateway.health(route)
        except Exception as exc:
            self._defer(run, exc)
            raise
        cap = route["max_output_tokens"]
        messages = [{"role": "system", "content": SYSTEM}, {
            "role": "user", "content": bundle["prompt"] + "\nRevision-bound inputs:\n" + encode(context)}]
        bound = sum(len(m["content"].encode()) + 64 for m in messages) + 64
        schema = answer_schema(bundle)
        # A delivery turn's load-bearing keys are the step's own (edits, verdicts, guards, criteria) — the
        # projection reads them — while the shared report blocks are tolerated missing (see _delivery_result).
        # Require the step keys, so a reply that drops one is named and re-asked instead of crashing the
        # projection with a KeyError.
        own = list(STEP_KEYS.get(step, []))
        optional = {"implement": ["edits", "criteria", "noop", "scope_expansion", "resolved"],
                    "protect-tests": ["edits", "evidence", "scope_expansion"],
                    "referee": ["allowed_paths", "criteria", "operator_gate"]}.get(step, [])
        properties = {**schema.get("properties", {}),
                      **{k: {} for k in [*own, *optional] if k not in schema.get("properties", {})}}
        schema = {**schema, "properties": properties, "required": own}
        corrective_left = 1
        request = None
        inferred = False
        try:
            while True:
                max_input = token_estimate(bound)
                request = self.ledger.begin_request(run, route, max_input, cap)
                inferred = True
                receipt, actual, tin, tout, choices = gateway.infer(request, route, messages, cap)
                inferred = False
                self.log("implement.request", run=run, step=step, model=route["model"],
                         input_bound=bound, input_tokens=tin)
                reported_cost = take_reported_cost(gateway, request)
                if reported_cost is None:
                    self.ledger.settle(request, receipt, actual, tin, tout)
                else:
                    self.ledger.settle(request, receipt, actual, tin, tout,
                                       reported_cost=reported_cost)
                need(isinstance(choices, list) and len(choices) == 1,
                     "provider did not return a single complete response")
                choice = choices[0]
                need(choice.get("finish_reason") == "stop",
                     "provider did not finish the answer (truncated or filtered)")
                reply = choice.get("message") or {}
                text = reply.get("content") if reply.get("role") == "assistant" else None
                # A leaked tool call, a wrong-shaped object, a rejected field, or an intermittent empty reply is a
                # formatting slip the model can fix from the same context: name it and ask again once, rather than
                # failing the step and parking.
                if not isinstance(text, str) or reply.get("tool_calls") or reply.get("function_call"):
                    content = text if isinstance(text, str) else ""
                    problem = answer_problem("", schema) or "Return the whole answer again as one JSON object."
                else:
                    content = text
                    problem = answer_problem(content, schema)
                if problem is None:
                    try:
                        output = result(content, bundle)
                        validate_model_output(step, output, task, context)
                    except ValueError as exc:
                        problem = f"Your last reply was rejected: {exc}. Return the whole answer again."
                # Every reply — including the one a re-ask produced — must satisfy the step's contract. A slip
                # gets one re-ask; a slip that survives it fails cleanly here rather than crashing the projection
                # later (which is how a dropped `criteria` used to surface as a KeyError).
                if problem:
                    if not corrective_left:
                        raise Refused(problem)
                    corrective_left -= 1
                    messages = [*messages, {"role": "assistant", "content": content},
                                {"role": "user", "content": problem}]
                    bound = sum(len(m["content"].encode()) + 64 for m in messages) + 64
                    continue
                break
        except NotDispatched as exc:
            if inferred:
                self.log("implement.request", run=run, step=step, model=route["model"],
                         input_bound=bound, input_tokens=None)
            if request is not None and self._pending(request):
                self.ledger.not_sent(request)
            self._defer(run, exc)
            raise
        except Exception as exc:
            if inferred:
                # Provider usage never arrived: keep the request diagnostic with unknown tokens.
                self.log("implement.request", run=run, step=step, model=route["model"],
                         input_bound=bound, input_tokens=None)
                if isinstance(exc, TimeoutError):
                    # A timeout otherwise reaches the operator as only "timed out", with no evidence of
                    # whether the turn carried a body-sized context or a small one; record the request facts
                    # and re-raise unchanged so the transient classification is preserved.
                    self.log("implement.request_timeout", run=run, step=step, perspective=perspective,
                             input_bound=bound, max_output_tokens=cap, max_input=max_input,
                             findings_carried=len(context.get("previous_findings") or {}))
            self._cancel(run, f"{type(exc).__name__}: {exc}")
            raise
        return output, run

    def _pending(self, request):
        with self.ledger.transaction() as db:
            return db.execute("SELECT 1 FROM requests WHERE id=? AND state='pending'", (request,)).fetchone() is not None

    def _defer(self, run, exc):
        if self.ledger.get(run)["state"] == "reserved":
            self.ledger.defer_local_attempt(run, exc)

    def _cancel(self, run, reason):
        if self.ledger.get(run)["state"] == "reserved":
            try:
                self.ledger.cancel(run, reason)
            except Refused as exc:
                # The request was sent but never reconciled: the ledger paused and retained the reservation.
                # Record that here, but let the caller re-raise the original failure (a timeout, a malformed
                # reply) so the step reports and classifies the real cause — "timed out" is a transient signal,
                # while "unreconciled provider request" was graded fatal and held the item.
                self.log("implement.cancel_unreconciled", run=run, error=str(exc))

    def finalize(self, run, output):
        """Complete the metered run only after the projection is durable, so a crash re-runs the step."""
        from .project_planner import LocalTraces
        self.ledger.complete(run, output)
        row = self.ledger.get(run)
        if row["state"] == "publishing":
            try:
                LocalTraces(self.state).publish(row, self.ledger.usage(run))
            except Exception as exc:
                self.log("implement.trace_failed", run=run, error=str(exc))
            self.ledger.published(run)

    # --- git and checks ------------------------------------------------------------------
    @staticmethod
    def _forbid_force_push(args):
        """Refuse every destructive or broad push shape, not only literal force flags."""
        forbid_destructive_git(args)

    def git(self, cwd, *args):
        need(args, "git: no subcommand given")
        # The force-push guard is a staticmethod and reads no instance state, so it is reached through the
        # class: a call that exercises git's argv/refusal logic without a fully built Worker (self None)
        # then gets the refusal it asked for instead of an AttributeError naming the wrong defect.
        # Deliberate: the spawn below passes no timeout. A missing git is normalized to Refused by the except
        # clause, while a hung git blocks here instead of raising TimeoutExpired past the Refused-only callers.
        Worker._forbid_force_push(args)
        from contextlib import nullcontext
        from .git_guard import worktree_admin_lock
        guard = worktree_admin_lock(self.repo) if str(args[0]) == "worktree" else nullcontext()
        try:
            with guard:
                p = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
                                    "-C", str(cwd), *args], capture_output=True, text=True, errors="replace")
        except (OSError, subprocess.SubprocessError) as exc:
            # A spawn failure (no git binary, exhausted process table) is the same class of environment fault as
            # a nonzero exit, and every caller catches only Refused; normalize it here so a raw OSError cannot
            # escape past a handler that expects the refusal.
            raise Refused("git %s failed: %s: %s" % (args[0], type(exc).__name__, exc)) from exc
        except ValueError as exc:
            # A spawn-layer ValueError (subprocess refuses an argv element carrying a NUL byte before git runs)
            # is the same environment fault as a nonzero exit, and every caller catches only Refused: normalize
            # it here too, naming args[0] and the ValueError text, so a raw ValueError cannot escape.
            raise Refused("git %s failed: %s" % (args[0], exc)) from exc
        if p.returncode:
            raise Refused("git %s exited %s: %s" % (args[0], p.returncode, (p.stderr or p.stdout).strip()[:200]))
        return p.stdout.strip()

    def publish_branch(self, tree, branch, *, tracking=False, source=None):
        """Push ``branch`` to origin with a plain fast-forward-only push; force is never allowed.

        The remote head must already be an ancestor of this push. A diverged branch is refused by git and
        surfaced as a task refusal instead of overwriting whatever another actor put on the remote. With
        ``tracking=True`` the push also passes ``-u`` to set origin's upstream link for the branch;
        ``source`` names the refspec to push instead of the default ``HEAD:<ref>``.
        """
        need(branch, "no branch to push")
        ref = "refs/heads/" + str(branch)
        need(str(branch) not in ("main", "refs/heads/main"),
             "refusing to push directly to main")
        args = ["-c", "core.sshCommand=ssh -F /dev/null", "push", "--quiet"]
        if tracking:
            # Keep the initial open's upstream link so a later fetch/push finds the branch without guessing.
            args.append("-u")
        args += ["origin", source if source else "HEAD:" + ref]
        self.git(tree, *args)

    def ensure_worktree(self, task, m):
        tree = self.state / "work" / task["id"]
        branch = "sofa/task-" + task["id"]
        impl = m.setdefault("impl", {})
        if tree.exists() and not self.worktree_ok(tree):
            # A `git worktree prune` run from the other namespace that also reaches this `.git` cannot resolve
            # these container-local paths, so it deletes the admin dir while leaving the directory. Re-link in
            # place rather than recreate, so an uncommitted edit survives. A directory whose `.git` link is gone
            # cannot be re-linked: quarantine it (renamed aside, never deleted) and let the create branch below
            # rebuild the worktree, so a lost link never leaves the task permanently unclaimable.
            try:
                self.relink_worktree(tree, branch)
            except Refused as exc:
                self.quarantine_worktree(tree, "worktree has no git link: " + str(exc)[:160], task["id"])
        recorded_tree = impl.get("tree")
        if tree.exists() and recorded_tree != str(tree):
            # cleanup marked the task tree removed, so an existing directory here is an unrecorded tree from an
            # interrupted recreation or a first attempt that failed before projection. Keep a valid fresh tree,
            # but when the task has a recorded head that is not an ancestor of the directory's HEAD, an older
            # recovery built it from main: preserve it aside and rebuild from the pushed branch/recorded head.
            recorded_head = impl.get("head")
            stale = False
            if recorded_head:
                actual = self.git(tree, "rev-parse", "HEAD")
                if actual != recorded_head:
                    try:
                        self.git(self.repo, "merge-base", "--is-ancestor", recorded_head, actual)
                    except Refused:
                        stale = True
            if stale:
                self.quarantine_worktree(tree, "worktree not recorded in task state", task["id"])
        if not tree.exists():
            (self.state / "work").mkdir(mode=0o700, parents=True, exist_ok=True)
            start = None
            for ref in ("refs/remotes/origin/" + branch, impl.get("head"), impl.get("base")):
                if not ref:
                    continue
                try:
                    start = self.git(self.repo, "rev-parse", "--verify", ref + "^{commit}")
                    break
                except Refused:
                    continue
            local = branch in self.git(self.repo, "branch", "--list", "--format=%(refname:short)", branch).split()
            if local:
                if recorded_tree != str(tree) and start is not None:
                    tip = self.git(self.repo, "rev-parse", branch)
                    if tip != start:
                        # The local branch was recreated from main by an older recovery; point it back at the
                        # pushed task tip or recorded head before checking it out.
                        self.git(self.repo, "branch", "-f", branch, start)
                self.git(self.repo, "worktree", "add", "--quiet", str(tree), branch)
            else:
                # When a parked task's worktree and local branch were removed by cleanup, its pushed branch and
                # reviewed HEAD still exist (remote-tracking ref or the recorded impl.head). Rebuilding the branch
                # from the repository's current HEAD would silently replace the task change with main and make
                # the recorded base..head diff include every commit since the old base. Prefer the existing work;
                # fall back to the recorded base, and only then to the current HEAD.
                if start is None:
                    start = self.git(self.repo, "rev-parse", "HEAD")
                self.git(self.repo, "worktree", "add", "--quiet", "-b", branch, str(tree), start)
        if not impl.get("base"):
            anchor = self.git(tree, "rev-parse", "HEAD")
            try:
                impl["base"] = self.git(self.repo, "merge-base", anchor,
                                        self.git(self.repo, "rev-parse", "HEAD"))
            except Refused:
                impl["base"] = anchor
        impl.update(branch=branch, tree=str(tree), head=self.git(tree, "rev-parse", "HEAD"))
        return tree

    def worktree_ok(self, tree):
        """True only when `tree` is a usable linked worktree: the directory exists AND its git link resolves.

        The task worktrees live in this container's state dir while their admin dirs live under the repo's
        `.git/worktrees`; the same `.git` is reachable from a host that cannot resolve those container paths, so a
        host-side `git worktree prune` removes every admin dir and leaves the directories behind. `Path.is_dir()`
        cannot see that, and the first git call then fails ("not a git repository: (null)")."""
        if not Path(tree).is_dir():
            return False
        proc = subprocess.run(["git", "-C", str(tree), "rev-parse", "--git-dir"],
                              capture_output=True, text=True, errors="replace")
        return proc.returncode == 0

    def relink_worktree(self, tree, branch):
        """Rebuild the admin dir of a linked worktree whose `.git` file outlived an external prune.

        The `.git` file still points at `<repo>/.git/worktrees/<name>`; only that directory is gone. Rebuild its
        `gitdir`/`HEAD`/`commondir` and repopulate the index from the branch head, leaving the working files
        exactly as they are (an uncommitted edit stays an uncommitted edit)."""
        link = Path(tree) / ".git"
        text = link.read_text(encoding="utf-8", errors="replace").strip() if link.is_file() else ""
        need(text.startswith("gitdir:"), "worktree has no git link: " + str(tree))
        admin = Path(text.split(":", 1)[1].strip())
        admin.mkdir(parents=True, exist_ok=True)
        (admin / "gitdir").write_text(str(link) + "\n", encoding="utf-8")
        (admin / "HEAD").write_text("ref: refs/heads/" + branch + "\n", encoding="utf-8")
        # A linked worktree resolves its object database through the common dir two levels up.
        (admin / "commondir").write_text("../..\n", encoding="utf-8")
        self.git(tree, "read-tree", "HEAD")
        return tree

    def quarantine_worktree(self, tree, reason, issue):
        """Move an unusable worktree aside so the task can be recreated, keeping every file it holds.

        Rename, never delete: the directory may carry uncommitted work only the operator knows about, so the
        failed tree survives as `<id>.broken-<stamp>` (with `-1`, `-2` ... on collision) for inspection. The
        stale registration is then pruned so `git worktree add` can claim the path again; a prune that cannot
        run is logged rather than swallowed, and never blocks the recovery.
        """
        tree = Path(tree)
        stamp = re.sub(r"[^A-Za-z0-9_.-]", "", str(self.stamp or "quarantine")) or "quarantine"
        target = tree.parent / (tree.name + ".broken-" + stamp)
        n = 0
        while target.exists() and n < QUARANTINE_SUFFIX_MAX:
            n += 1
            target = tree.parent / ("%s.broken-%s-%d" % (tree.name, stamp, n))
        need(not target.exists(), "no free quarantine name for " + str(tree))
        os.rename(tree, target)
        try:
            self.git(self.repo, "worktree", "prune")
        except Refused as exc:
            self.log("implement.worktree_prune_failed", issue=issue, error=str(exc)[:200])
        self.log("implement.worktree_quarantined", issue=issue, path=str(target), reason=reason)
        return target

    @staticmethod
    def protect_is_fresh(impl, tree_head):
        """True only when protection has no prior work: no implement commit, no protection commit, and the tree
        still at its base. A committed protection test moves HEAD past base, so a re-run is never mistaken for a
        fresh, genuinely red base (which is the only case worth parking)."""
        return (not impl.get("implement_head") and not impl.get("protection_head")
                and impl.get("base") is not None and tree_head == impl["base"])

    def tree_of(self, m):
        tree = (m.get("impl") or {}).get("tree")
        need(bool(tree) and Path(tree).is_dir(), "missing task worktree")
        return Path(tree)

    def tree_exists(self, m):
        tree = (m.get("impl") or {}).get("tree")
        return bool(tree) and self.worktree_ok(tree)

    def head_of(self, tree):
        """The tree's HEAD sha, or '' when the tree is not a git worktree.

        The noop advance needs a recorded implement_head where a head can exist. A tree outside version control
        has no candidate revision to record, so its noop block is judged by the file citations alone.
        """
        try:
            return self.git(tree, "rev-parse", "HEAD")
        except Refused:
            return ""

    def write(self, tree, edits, *, allow_ambiguous=False):
        existing = {}
        for edit in edits:
            path = safe_path(edit["path"])
            fp = tree / path
            if path not in existing:
                existing[path] = fp.read_text(encoding="utf-8") if fp.is_file() and not fp.is_symlink() else None
        updated = apply_edits({p: c for p, c in existing.items() if c is not None}, edits,
                              allow_ambiguous=allow_ambiguous)
        for path in {safe_path(e["path"]) for e in edits}:
            fp = tree / path
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.write_text(updated[path], encoding="utf-8")

    def commit(self, tree, subject, body=None, *, amend=False, paths=None):
        """Commit only the explicit paths of this turn, never the whole working tree.

        Staging with pathspecs keeps check-generated artifacts and unrelated pre-existing changes out of the
        commit. The staged diff is checked for unexpected paths, deletions/renames, binary files and an
        unreasonable size before the commit is created.
        """
        normalized = sorted({safe_path(touchpoint_path(str(p))) for p in (paths or []) if str(p).strip()})
        if not normalized:
            raise Refused("commit requires the explicit changed paths of this turn")
        if amend:
            branch = self.git(tree, "rev-parse", "--abbrev-ref", "HEAD")
            if branch in ("main", "HEAD", "refs/heads/main"):
                raise Refused("refusing to amend a commit on " + branch)
        self.git(tree, "add", "-A", "--", *normalized)
        status = self.git(tree, "diff", "--cached", "--name-status", "--no-renames", "--", *normalized)
        for line in status.splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status_code, path = parts[0].strip(), parts[-1].strip()
            if path not in normalized:
                raise Refused("commit would include an unexpected path: " + path)
            if status_code.startswith(("D", "R")):
                raise Refused("commit refuses deletion/rename of existing path: " + path)
        numstat = self.git(tree, "diff", "--cached", "--numstat", "--no-renames", "--", *normalized)
        changed_lines = 0
        for line in numstat.splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            if parts[0] == "-" or parts[1] == "-":
                raise Refused("commit refuses binary change: " + parts[2])
            if parts[0].isdigit() and parts[1].isdigit():
                changed_lines += int(parts[0]) + int(parts[1])
        if changed_lines > 200_000:
            raise Refused("commit change is unreasonably large (%d lines)" % changed_lines)
        args = [tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                "commit", "--no-gpg-sign", "-m", subject]
        if body:
            args += ["-m", body]
        if amend:
            args.append("--amend")
        args += ["--allow-empty", "--", *normalized]
        self.git(*args)
        return self.git(tree, "rev-parse", "HEAD")

    def commit_subject(self, task, m, *, protect=False):
        """A conventional-commit subject a reader can follow without opening Store."""
        title = " ".join(task["title"].split()).rstrip(".")
        kind = "test" if protect else COMMIT_TYPE.get((m.get("assessment") or {}).get("work_class"), "chore")
        return f"{kind}: {title[:66]}" + ("..." if len(title) > 66 else "")

    def commit_body(self, task, m, *, protect=False):
        lines = [" ".join(task["description"].split())[:1500], "", f"Work item: {task['id']}"]
        criteria = m.get("done_criteria", [])
        if criteria:
            lines += ["", "Done criteria:"] + [f"- {c.get('id')}: {c.get('check')} -> {c.get('expected')}"
                                               for c in criteria]
        expansions = (m.get("impl") or {}).get("scope_expansions") or []
        if expansions:
            lines += ["", "Documented scope expansions:"] + [
                f"- {entry.get('path')} ({entry.get('step')}): {entry.get('reason')}"
                for entry in expansions[-20:] if isinstance(entry, dict)]
        if protect:
            lines += ["", "Adds the regression sensors the verify-done step judges this change by."]
        return "\n".join(lines)

    def run_checks(self, tree):
        from .checks import run as run_checks
        return run_checks(tree, self.p["project_checks"][self.p["project"]]["commands"], timeout=self.op["timeout"])

    def prove_guards(self, tree, m, rejected=None):
        """Prove each declared guard in a disposable worktree: the guard must pass at head and fail on a
        deterministic reverted-implementation tree. A model-supplied textual mutation is an optional fast
        path; a missing or stale preimage is not a correction, it simply falls back to the differential proof.

        Returns one record per guard; a guard whose proof cannot run is recorded as rejected and reaches the
        caller's ``rejected`` list when one is supplied, otherwise the returned proofs, so no guard disappears
        from the report without a trace."""
        impl = m.get("impl") or {}
        self._proof_m = m
        guards = impl.get("guards") or []
        if not guards:
            return []
        pending = {str(case).split(".")[-1] for case in impl.get("pending_guard_cases") or []}
        commands = self.p["project_checks"][self.p["project"]]["commands"]
        unit = [c for c in commands if c.get("expect") == "full-unfiltered-suite-passed"] or commands[-1:]
        # A carried proof is evidence only for the HEAD and guard declarations it was proved against: a new
        # commit, a re-declared mutation or a changed command re-proves every guard.
        declared = [[str(g.get("case") or ""), g.get("mutation")] for g in guards]
        digest = hashlib.sha256(encode({"guards": declared, "unit": unit}).encode("utf-8")).hexdigest()
        head: list[str] = [""]

        def tree_head():
            if not head[0]:
                head[0] = self.git(tree, "rev-parse", "HEAD")
            return head[0]

        carry = impl.get("guard_proof_carry") or {}
        carried: dict[str, dict] = {}
        carry_cases = {str((p or {}).get("case") or "") for p in carry.get("proofs") or []
                       if (p or {}).get("proof") == "pass"} - {""}
        loaded: list[bool] = [False]

        def load_carried():
            if not loaded[0]:
                loaded[0] = True
                if carry.get("head") == tree_head() and carry.get("digest") == digest:
                    for proof in carry.get("proofs") or []:
                        case = str((proof or {}).get("case") or "")
                        if case and proof.get("proof") == "pass":
                            carried.setdefault(case, proof)
            return carried
        proofs = []
        # The caller's list when one is supplied, the returned proofs otherwise: the production call
        # prove_guards(tree, m) passes no list, and a rejected record silently dropped there would hide a guard
        # whose pinned code implement rewrote — base reported such a guard as a failed proof, so that
        # visibility is restored rather than lost.
        unproven = rejected if rejected is not None else proofs
        for guard in guards:
            case = str(guard.get("case") or "")
            if case and case in carry_cases and case in load_carried():
                proofs.append(carried[case])
                continue
            proof = self.prove_guard(tree, guard, unit)
            if proof.get("proof") == "rejected":
                unproven.append(proof)
                continue
            stale = (str(guard.get("case") or "").split(".")[-1] in pending
                     and proof.get("proof") == "fail" and "did not apply" in str(proof.get("detail")))
            if stale:
                # One policy for both unappliable shapes: an apply that failed ambiguously on a pending guard is
                # surfaced with its own reason instead of vanishing from the report.
                unproven.append(dict(proof, proof="rejected", reason="did-not-apply"))
                continue
            proofs.append(proof)
            if case and proof.get("proof") == "pass":
                carried[case] = proof
                # Put each proof immediately: an interrupted pass must not lose the guards already proved.
                impl["guard_proof_carry"] = {"head": tree_head(), "digest": digest,
                                             "proofs": list(carried.values())}
        return proofs

    @staticmethod
    def guard_failed(report, guard):
        """Whether the unit row failed on this guard's own case or module."""
        row = (report.get("checks") or [{}])[-1]
        failures = [str(name) for name in (row.get("failures") or [])]
        names = {name.split(".")[-1] for name in failures}
        case = str((guard or {}).get("case") or "")
        if case and case.split(".")[-1] in names:
            return True
        path = str((guard or {}).get("path") or "")
        stem = PurePosixPath(path).stem if path.endswith(".py") else ""
        if stem and (stem in names or any(stem in name for name in failures)):
            return True
        return False

    def _mutation_proof(self, tree, guard, unit, case, mutation, entry, head):
        """Optional fast path: apply the model's exact textual mutation and require the guard to go red."""
        import uuid
        from .checks import run as run_checks
        if not (isinstance(mutation, dict) and mutation.get("path") and mutation.get("old")):
            return None
        scratch = Path(tree).parent / ("mutation-" + uuid.uuid4().hex)
        try:
            self.git(self.repo, "worktree", "add", "--quiet", "--detach", str(scratch), head)
            try:
                # A mutation is a deliberate wrong change: an `old` the source uses more than once (e.g. an env
                # var set on one line and read on another) is still well defined, so replace every occurrence.
                self.write(scratch, [mutation], allow_ambiguous=True)
            except Refused as exc:
                detail = "the declared mutation did not apply: " + str(exc)[:200]
                hint = self.mutation_hint(tree, guard, mutation)
                if hint:
                    detail += "; copy the declared lines verbatim, leading spaces included:\n" + hint
                return dict(entry, proof="fail", detail=detail, method="mutation")
            report = run_checks(scratch, unit, timeout=self.op["timeout"])
            if report["passed"]:
                return dict(entry, proof="fail", detail="the guard stayed green under the mutation",
                            method="mutation", head=head)
            if self.guard_failed(report, guard):
                return dict(entry, proof="pass", detail="the guard case failed under the mutation",
                            method="mutation", head=head)
            return dict(entry, proof="weak", detail="the suite failed, but not on the guard's own case",
                        method="mutation", head=head)
        finally:
            try:
                self.git(self.repo, "worktree", "remove", "--force", str(scratch))
            except Refused:
                pass

    def _revert_production(self, scratch, boundary, head):
        """Restore every non-test path changed between boundary and head to its boundary content.

        The guard tests stay at head so only the implementation is reverted: a new-behaviour guard then
        fails because the feature disappeared, while an unchanged-behaviour guard still passes and needs a
        proof of its own (the optional textual mutation fast path).
        """
        output = self.git(scratch, "diff", "--name-status", "--no-renames", boundary, head)
        changed = []
        for line in output.splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status, path = parts[0].strip(), parts[-1].strip()
            if path.startswith("tests/") or path.startswith("test/"):
                continue
            # Store snapshots carried in by a main merge are not production code: reverting thousands of
            # .sofa history/issue files one by one made differential guard proofs take tens of minutes.
            if path == ".sofa" or path.startswith(".sofa/"):
                continue
            if status.startswith("A"):
                fp = Path(scratch) / path
                if fp.is_file() and not fp.is_symlink():
                    fp.unlink()
                changed.append(path)
            else:
                self.git(scratch, "checkout", boundary, "--", path)
                changed.append(path)
        return changed

    def _differential_proof(self, tree, guard, unit, boundary, head):
        """Deterministically prove the guard catches the implementation reverted to boundary."""
        import uuid
        from .checks import run as run_checks
        scratch = Path(tree).parent / ("mutation-" + uuid.uuid4().hex)
        try:
            self.git(self.repo, "worktree", "add", "--quiet", "--detach", str(scratch), head)
            changed = self._revert_production(scratch, boundary, head)
            if not changed:
                return None
            report = run_checks(scratch, unit, timeout=self.op["timeout"])
            label = boundary[:12]
            if report["passed"]:
                return {"proof": "fail", "method": "differential",
                        "detail": "the guard stayed green with the implementation reverted to " + label}
            if self.guard_failed(report, guard):
                return {"proof": "pass", "method": "differential",
                        "detail": "the guard case failed with the implementation reverted to " + label}
            return {"proof": "weak", "method": "differential",
                    "detail": "the suite failed with the implementation reverted, but not on the guard's own case; "
                              "check the guard reaches its assertion for the declared wrong_change; the guard "
                              "test itself may be broken"}
        finally:
            try:
                self.git(self.repo, "worktree", "remove", "--force", str(scratch))
            except Refused:
                pass

    def guard_boundary(self, tree, impl, head):
        """Return a commit usable as the differential proof's reverted boundary.

        Prefer the recorded protection head, then the task base, but only when the commit exists and is
        not HEAD (a protection commit at HEAD has no production diff to revert). A legacy SHA-1 revision
        or another missing boundary falls back to the diff base, which resolves the branch's merged main
        tip instead of making ``git diff`` crash the check-build step. Returns "" when no diff exists.
        """
        if not head:
            return ""
        for candidate in (impl.get("protection_head"), impl.get("base")):
            if not isinstance(candidate, str) or not candidate or candidate == head:
                continue
            try:
                self.git(tree, "rev-parse", "--verify", "--end-of-options", candidate + "^{commit}")
            except Refused:
                continue
            return candidate
        base = impl.get("base")
        if not isinstance(base, str) or not base:
            return ""
        try:
            resolved = self.diff_base(tree, base, head)
        except Refused:
            return ""
        if not isinstance(resolved, str) or not resolved or resolved == head:
            return ""
        try:
            self.git(tree, "rev-parse", "--verify", "--end-of-options", resolved + "^{commit}")
        except Refused:
            return ""
        return resolved

    def prove_guard(self, tree, guard, unit):
        case, mutation = guard.get("case"), guard.get("mutation")
        entry = dict(criterion=guard.get("criterion"), case=case,
                     path=(mutation or {}).get("path") if isinstance(mutation, dict) else None)
        if not case:
            return dict(entry, proof="fail", detail="the guard names no registered case to prove")
        impl = (getattr(self, "_proof_m", None) or {}).get("impl") or {}
        boundary = impl.get("protection_head") or impl.get("base")
        stale_hint = ""
        mutation_usable = isinstance(mutation, dict) and mutation.get("path") and mutation.get("old")
        if mutation_usable and not mutation_occurs(tree, touchpoint_path(mutation.get("path")),
                                                   mutation.get("old")):
            # A stale preimage is not a refusal: the optional fast path is dropped and the deterministic
            # differential proof takes over. Keep the old hint only as evidence if no proof can run.
            mutation_usable = False
            stale_hint = "declared mutation is stale; "
        head = ""
        if mutation_usable or boundary:
            try:
                head = self.git(tree, "rev-parse", "HEAD")
            except Refused:
                head = ""
        if head:
            boundary = self.guard_boundary(tree, impl, head)
        if mutation_usable:
            proof = self._mutation_proof(tree, guard, unit, case, mutation, entry, head)
            if proof and proof.get("proof") == "pass":
                return proof
            if proof and not (boundary and head and boundary != head):
                return proof
        else:
            proof = None
        if boundary and head and boundary != head:
            differential = self._differential_proof(tree, guard, unit, boundary, head)
            if differential is not None:
                result = dict(entry, head=head, **differential)
                if proof and differential.get("proof") != "pass":
                    result["detail"] = (stale_hint + differential["detail"] +
                                        "; mutation fast path: " + str(proof.get("detail") or ""))
                return result
        if proof is not None:
            return proof
        if mutation_usable is False and stale_hint:
            return dict(entry, proof="rejected", reason="stale-old",
                        head_excerpt=self.mutation_hint(tree, guard, mutation))
        return dict(entry, proof="fail",
                    detail="the guard has no executable proof: declare wrong_change for the criterion; "
                           "differential proof needs an implementation diff to revert")

    @staticmethod
    def proof_needs_protection(proof):
        """A failed/weak proof, or a stale-old rejected mutation the protection step must re-declare."""
        return (proof.get("proof") in ("fail", "weak")
                or (proof.get("proof") == "rejected" and proof.get("reason") == "stale-old"))

    def proof_failures(self, proofs):
        parts = []
        for p in proofs:
            if not self.proof_needs_protection(p):
                continue
            detail = p.get("detail") or ("mutation rejected (" + str(p.get("reason") or "rejected") + ")")
            parts.append("%s (%s, %s): %s" % (p.get("criterion"), p.get("case"), p.get("path"), detail))
        return "guard proof failed: " + " | ".join(parts) if parts else "guard proof failed"

    def stale_guard_failures(self, tree, rejections, limit=1400):
        """Name each stale guard rejection with its criterion, case, path, HEAD sha and the head lines to copy,
        inside ``limit``; entries stay whole and a tail note counts the rest."""
        records = [r for r in rejections or [] if isinstance(r, dict)]
        if not records:
            return ""
        try:
            head = self.git(tree, "rev-parse", "HEAD")
        except Refused:
            head = "unknown"
        parts, used = [], 0
        for record in records:
            entry = ("%s (%s, %s) at head %s: mutation %s rejected; re-declare case and wrong_change; proof "
                     "reruns differentially"
                     % (record.get("criterion"), record.get("case"), record.get("path"), head,
                        record.get("reason") or "rejected"))
            if parts and used + len(entry) + 3 > limit:
                parts.append("and %d more stale guard(s)" % (len(records) - len(parts)))
                break
            parts.append(entry)
            used += len(entry) + 3
        return "stale guard proof: " + " | ".join(parts)

    def test_inventory(self, tree):
        """The collected unittest case ids, so a criterion that names a case can be confirmed as present and
        green instead of being called unverifiable. Best effort: enumeration failure yields []."""
        # Collection must not depend on the caller's cwd or on a relative sys.path entry. Started from another
        # directory, or with a stale ``src`` earlier on the path, discovery imports ``tests/<pkg>`` as the
        # package itself and every module that imports the project becomes a ``unittest.loader._FailedTest``
        # placeholder, which made ``protect-tests`` reject every guard as an unknown case. Bake the tree's
        # absolute root and src into the snippet and chdir into it, so the ids are the real collected cases
        # whatever directory the snippet is started from. top_level_dir stays '.', which resolves to that root
        # and is what the guard's mutation ('.' -> 'tests') pins, so an edit must not respell it as the root.
        # A bare replay of this collection (the C3 artifact runs the snippet with cwd=/source and only PYTHONPATH
        # set) carries no SOFA_TREE_ROOT, so the snippet falls back to its own cwd instead of dying on a KeyError
        # and reporting an empty inventory as if it were parity.
        root = str(Path(tree).resolve())
        snippet = ("import os, sys, unittest\n"
                   "root = os.path.abspath(os.environ.get('SOFA_TREE_ROOT') or os.getcwd())\n"
                   "sys.path[:0] = [root, os.path.join(root, 'src')]\n"
                   "os.chdir(root)\n"
                   "def ids(s):\n"
                   "    for t in s:\n"
                   "        yield from (ids(t) if isinstance(t, unittest.TestSuite) else [t.id()])\n"
                   "print('\\n'.join(ids(unittest.defaultTestLoader.discover('tests', 'test_*.py', "
                   "top_level_dir='.'))))")
        env = dict(os.environ)
        env["SOFA_TREE_ROOT"] = root
        src = os.path.join(root, "src")
        env["PYTHONPATH"] = src + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        python = shutil.which("python") or sys.executable
        try:
            p = subprocess.run([python, "-c", snippet], cwd=root, capture_output=True, text=True,
                               errors="replace", timeout=120, env=env)
            return [line.strip() for line in p.stdout.splitlines() if line.strip()] if p.returncode == 0 else []
        except _SPAWN_ERRORS:
            return []

    def test_inventory_revision(self, tree):
        """The revision the collected case ids were collected at, so a stale snapshot stays visible."""
        try:
            return self.git(tree, "rev-parse", "HEAD")
        except Refused:
            return ""

    # --- context for the model -----------------------------------------------------------
    def normalize_touchpoint(self, raw):
        """A planner touchpoint may be a path with a line range or a trailing slash; take the path part."""
        text(raw, "touchpoint")
        return touchpoint_path(raw)

    def sources(self, tree, m):
        raw = set(m.get("touchpoints", [])) | set(m.get("source_paths", [])) | {
            g.get("path") for g in m.get("impl", {}).get("guards", []) if isinstance(g, dict) and g.get("path")}
        # A cited criterion body joins the touchpoints, so a criterion naming a file outside the change's
        # touchpoints is still judgeable; the citation set is capped at 40 and the walk is sorted, so the
        # assembled context is deterministic. A touchpoint glob (for example ``src/sofa/*.py (53 files)``)
        # expands to every matching file: the planner often groups files that way, and the implementer must
        # see their real content to produce exact edits.
        out = {}
        paths = set()
        for entry in sorted(raw | set(citation_paths(m)), key=str):
            path = self.normalize_touchpoint(entry)
            if path and _glob_pattern(path):
                try:
                    paths.update(p.relative_to(tree).as_posix() for p in Path(tree).glob(path)
                                 if p.is_file() and not p.is_symlink())
                except ValueError:
                    continue
                except _READ_ERRORS:
                    continue
            elif path:
                paths.add(path)
        for path in sorted(paths):
            fp = tree / path
            if fp.is_file() and not fp.is_symlink():
                try:
                    out[path] = fp.read_text(encoding="utf-8")[:200_000]
                except _READ_ERRORS:
                    continue
        return out

    def citation_gaps(self, tree, m):
        """Name each cited path the tree cannot present, instead of skipping it silently.

        ``sources`` drops a missing, symlinked or undecodable citation so one bad artifact cannot fail a
        step; that silence hid a criterion whose artifact does not exist at the base revision. Report the
        same skipped set here, from the same bounded citation walk, so the model is told the body is absent
        rather than left to assume its content.
        """
        gaps = {}
        for path in citation_paths(m):
            fp = Path(tree) / path
            if fp.is_symlink() or not fp.is_file():
                gaps[path] = "cited but absent at base revision"
                continue
            try:
                fp.read_text(encoding="utf-8")
            except _READ_ERRORS:
                gaps[path] = "cited but absent at base revision"
        return gaps

    def criterion_staleness(self, tree, m):
        """The staleness pass over the worktree head for the verifier's context.

        The pass reads the runner's own check counts and guard paths, so a count, range or literal
        the head no longer matches reaches verify-done as a note instead of a guess. A missing
        check count is passed as no record, and staleness names that skip itself.
        """
        from .citations import staleness
        impl = m.get("impl") or {}
        checks = (impl.get("last_check") or {}).get("checks") or []
        counts = next((check.get("counts") for check in checks
                       if isinstance(check, dict) and str(check.get("name", "")).startswith("unit")
                       and isinstance(check.get("counts"), dict)), None)
        if counts is None:
            counts = next((check.get("counts") for check in checks
                           if isinstance(check, dict) and isinstance(check.get("counts"), dict)), None)
        records = {"counts": counts} if counts else None
        guards = tuple(str(guard.get("path")) for guard in impl.get("guards") or []
                       if isinstance(guard, dict) and guard.get("path"))
        # ``citations.staleness`` echoes its tree argument into a JSON-serializable context;
        # the worktree path is a Path here, so stringify it before it reaches encode(context).
        return staleness(str(tree) if tree is not None else None, m.get("done_criteria") or [],
                         records=records, guards=guards)

    def test_files(self, tree):
        base = tree / "tests"
        return sorted(p.relative_to(tree).as_posix() for p in base.rglob("*.py")) if base.is_dir() else []

    def changed_test_modules(self, tree, base):
        """The unittest modules whose file changed since the task branched (kept for callers/tests)."""
        if not base:
            return set()
        try:
            head = self.git(tree, "rev-parse", "HEAD")
            changed = self.git(tree, "diff", "--name-only", self.diff_base(tree, base, head), "--",
                               "tests").splitlines()
        except Refused:
            return set()
        return {Path(path).stem for path in changed if path.endswith(".py")}

    def protection_test_modules(self, tree, m):
        """The test modules owned by the protection step: declared guard cases/paths and the
        protection commit's own test additions. Test ownership is derived from existing diff/guards;
        no extra ownership metadata is stored because the review already sees the same diff."""
        impl = m.get("impl") or {}
        paths = set()
        for guard in impl.get("guards") or []:
            if not isinstance(guard, dict):
                continue
            if isinstance(guard.get("path"), str) and guard["path"].endswith(".py"):
                paths.add(PurePosixPath(touchpoint_path(guard["path"])).stem)
            for part in str(guard.get("case") or "").split("."):
                if part.startswith("test_"):
                    paths.add(part)
        boundary = impl.get("protection_head")
        if str(boundary or ""):
            try:
                subject = self.git(tree, "show", "-s", "--format=%s", boundary)
                body = self.git(tree, "show", "-s", "--format=%b", boundary)
                if subject.startswith("test: ") and "Adds the regression sensors" in body:
                    changed = self.git(tree, "diff", "--name-only", str(boundary) + "^", boundary, "--",
                                       "tests").splitlines()
                    paths.update(Path(p).stem for p in changed if p.endswith(".py"))
            except Refused:
                pass
        if not paths:
            paths = set(self.changed_test_modules(tree, impl.get("base")))
        return paths

    def stale_guards(self, tree, guards):
        """The guard mutations whose ``old`` does not occur exactly once at head, with the file and the lines
        the next turn must copy."""
        stale = []
        if tree is None or not Path(tree).is_dir():
            return stale
        for guard in guards or []:
            mutation = (guard or {}).get("mutation")
            if not (isinstance(mutation, dict) and mutation.get("path") and mutation.get("old")):
                continue
            path = touchpoint_path(mutation["path"])
            parts = PurePosixPath(path).parts
            if not parts or PurePosixPath(path).is_absolute() or ".." in parts:
                continue
            fp = Path(tree) / path
            if fp.is_symlink() or not fp.is_file():
                continue
            try:
                content = fp.read_text(encoding="utf-8")
            except _READ_ERRORS:
                continue
            count = content.count(mutation["old"])
            if count != 1:
                first = content[:content.find(mutation["old"])].count("\n") + 1
                span = mutation["old"].count("\n") + 1
                hint = (line_excerpt(content, "%s:%d-%d" % (path, max(1, first - 3), first + span + 2))
                        if count else self.mutation_hint(tree, guard, mutation))
                stale.append((str(guard.get("case") or ""), count, hint, path))
        return stale

    def mutation_hint(self, tree, guard, mutation):
        """The lines a failed mutation preimage must match, read at the tree's current revision."""
        path = touchpoint_path((mutation or {}).get("path") or (guard or {}).get("path") or "")
        if not path:
            return ""
        try:
            content = (Path(tree) / path).read_text(encoding="utf-8")
        except _READ_ERRORS:
            return ""
        return line_excerpt(content, (guard or {}).get("path") or path)

    def merged_upstream(self, tree, base, head):
        """The tip of the upstream the branch sits on, or None when that is still the recorded base.

        A task that reaches merge, integrates main and then reworks carries main's commits on its branch; the
        newest merge's second parent is the most recent upstream tip, and excluding it keeps main's own test
        edits out of the integrity verdict and review diff. The second parent is read from the graph, so no
        branch name is assumed for that case.

        The upstream is found from origin/main rather than from the branch's first merge: once a branch is
        recreated or restacked on a newer main, main's own PR merge commits are on its first-parent chain too,
        and reading their second parent names another task's branch tip instead of the main tip. The merge-base
        with origin/main is the newest main commit the branch contains in both the merged and restacked cases.

        With no origin/main ref (a detached fixture), first-parent merges still name the upstream tip. Missing
        origin/main on a branch without merges falls back to the recorded base.

        A merge-base that is an ancestor of the recorded base is not a tip the branch merged: the base can be a
        local store-only commit that origin/main does not contain, so merge-base(base, origin/main) is the base's
        parent and diffing from it would sweep an entire store snapshot into the branch's own diff. Only an
        upstream not already contained in the recorded base counts."""
        try:
            upstream = self.git(tree, "merge-base", head, "origin/main")
        except Refused:
            merges = self.git(tree, "rev-list", "--first-parent", "--merges", base + ".." + head).split()
            return self.git(tree, "rev-parse", merges[0] + "^2") if merges else None
        if not upstream or upstream == base:
            return None
        try:
            self.git(tree, "merge-base", "--is-ancestor", upstream, base)
        except Refused:
            return upstream
        return None

    def diff_base(self, tree, base, head):
        """The base a branch's own change is diffed against.

        A branch that merged main carries all of main's commits since the original base; diffing ``base..head``
        would include every unrelated change main made (megabytes of diff in a review or implement context, and
        false scope). The newest upstream tip merged into the branch is the right base for the change itself, so
        use it when one exists; a branch that never merged main still diffs from its recorded base."""
        if not base or not head:
            return base
        try:
            upstream = self.merged_upstream(tree, base, head)
        except Refused:
            return base
        return upstream or base

    def integrity_boundary(self, task, tree, impl, head):
        """The commit the implement diff is judged against: a recorded protection head only while it is still an
        ancestor of the implement commit."""
        boundary = impl.get("protection_head")
        if boundary and head:
            try:
                self.git(tree, "merge-base", "--is-ancestor", boundary, head)
            except Refused:
                self.log("implement.protection_boundary_stale", issue=task["id"],
                         protection_head=boundary, head=head)
                boundary = None
        if not boundary and head:
            boundary = head + "^"
        return boundary

    def test_integrity(self, tree, base, head, declared=()):
        """The authoritative test-integrity verdict for an implementation, or None when the boundary commits
        are unknown so the model's label is left alone.

        Only the implementation's own commits are judged: a task that merges main mid-flight would otherwise
        show main's own test edits as "touched" and could never satisfy the verifier. New test files (and the
        task's own declared test touchpoints) are intact; editing or deleting any other existing test is
        touched. The final status per file is taken newest first."""
        if not base or not head:
            return None
        try:
            args = ["log", "--no-merges", "--name-status", "--pretty=format:", base + ".." + head]
            if upstream := self.merged_upstream(tree, base, head):
                args += ["--not", upstream]
            log = self.git(tree, *args, "--", "tests")
        except Refused:
            return None
        statuses = {}
        for line in log.splitlines():
            parts = line.split("\t")
            if len(parts) >= 2 and parts[0].strip():
                statuses.setdefault(parts[-1].strip(), parts[0].strip())   # newest commit wins
        return integrity_verdict("\n".join(f"{status}\t{path}" for path, status in statuses.items()), declared)

    def repo_files(self, tree):
        try:
            return self.git(tree, "ls-files").splitlines()[:2000]
        except Refused:
            return []

    def project_memory(self):
        """The declared project memories (project_memory); a missing key is reported, not assumed.

        ``context`` is also assembled on a Worker that was never through ``__init__`` (the citation fixture uses
        ``Worker.__new__``), and an unbound profile declares no memory: reading the profile must not raise there.
        """
        profile = getattr(self, "p", None) or {}
        out = {}
        for key in profile.get("project_memory", {}).get("required") or []:
            try:
                out[key] = self.store.recall(key)
            except Exception:
                out[key] = None
        return out

    def candidates(self, task):
        rows = self.store.list(labels=["sofa:q-" + QUEUE], status="open")
        return [{"id": r["id"], "title": r["title"], "description": (r["description"] or "")[:400]}
                for r in rows if r["id"] != task["id"]]

    def context(self, task, m, step, tree):
        impl = m.setdefault("impl", {})
        base = impl.get("base") or self.git(tree, "rev-parse", "HEAD")
        head = self.git(tree, "rev-parse", "HEAD")
        # Diff against the merged upstream tip when the branch integrated main, not the old base: diffing
        # base..head would include every main commit since the task branched.
        diff_error = ""
        try:
            diff = render_diff(tree, self.diff_base(tree, base, head), head,
                               context=DIFF_CONTEXT_LINES, limit=DIFF_CHAR_LIMIT)
        except Exception as exc:
            # A stub git fixture, an all-zero base or a lost worktree link cannot be rendered. The turn must
            # still run: base and head name the range, and an empty diff reads as missing evidence instead of
            # crashing the step (Promote.review guards the same call for the same reason). The typed failure also
            # travels inside the packet beside the empty diff, so a consumer can tell a failed render from a range
            # that carries no changes without reading the step log out of band.
            log = getattr(self, "log", None)
            if log:
                log("implement.diff_unrenderable", issue=task.get("id"), error=str(exc)[:200])
            diff = ""
            diff_error = (type(exc).__name__ + ": " + str(exc))[:200]
        ctx = dict(task=task["id"], title=task["title"], description=task["description"],
                   criteria=m.get("done_criteria", []), touchpoints=m.get("touchpoints", []),
                   scope_expansions=impl.get("scope_expansions", []),
                   base=base, head=head, diff=diff)
        if diff_error:
            ctx["diff_error"] = diff_error
        if m.get("operator_answer"):
            # A delivery step can also need the operator's recorded answer, e.g. a criterion that is a product
            # decision rather than a code fact.
            ctx["operator_answer"] = m["operator_answer"]
        if m.get("operator_guidance"):
            ctx["operator_guidance"] = m["operator_guidance"]
        if m.get("operator_retrospective"):
            ctx["operator_retrospective"] = m["operator_retrospective"]
        if m.get("parent") and step in ("verify-done", "implement", "referee"):
            # A criterion may bind a decision recorded on the parent item rather than on this task.
            try:
                parent = self.store.issue(m["parent"])["metadata"]["sofa"]
            except Exception:
                parent = {}
            if parent.get("operator_answer"):
                ctx["parent_operator_answer"] = parent["operator_answer"]
            if step == "referee" and parent.get("design"):
                ctx["design"] = parent["design"]
        if step in ("protect-tests", "implement", "verify-done"):
            ctx["sources"] = self.sources(tree, m)
            ctx["citation_gaps"] = self.citation_gaps(tree, m)
        if step in ("protect-tests", "implement", "reproduce"):
            ctx["test_files"] = self.test_files(tree)
        if step == "protect-tests":
            # The registered case names, so a guard references one that exists (or one the step itself adds)
            # instead of inventing a name the proof run cannot execute.
            # Collected fresh, not from the cache: a pre-fix collection left _FailedTest placeholders that made a
            # live case look unregistered, and the placeholder is a real signal (a module that cannot import yet)
            # that the pending-guard check needs, so it is kept and the inventory is simply recollected.
            ctx["test_inventory"] = self.test_inventory(tree)
            ctx["test_inventory_revision"] = self.test_inventory_revision(tree)
            ctx["guard_rejections"] = impl.get("guard_rejections", [])
            if impl.get("review_findings_to_address"):
                # A review finding the implementer may not resolve (it needs a protected guard strengthened)
                # is routed here; pass the findings so the guard is extended against the actual complaint.
                ctx["review_findings_to_address"] = impl["review_findings_to_address"]
            if impl.get("last_correction"):
                ctx["previous_attempt_failed"] = impl["last_correction"]
        if step == "reproduce":
            # A reproduce turn cannot read files: give it the repository map and the project memory, so the
            # test is written against the real module layout instead of a guessed API.
            ctx["repo_files"] = self.repo_files(tree)
            ctx["project_memory"] = self.project_memory()
            ctx["project_checks"] = self.p["project_checks"][self.p["project"]]["commands"]
            if impl.get("last_correction"):
                ctx["previous_attempt_failed"] = impl["last_correction"]
        if step == "implement":
            ctx["repo_files"] = self.repo_files(tree)
            ctx["project_memory"] = self.project_memory()
            from .improvements import drive_by_candidates
            observations = drive_by_candidates(getattr(self, "store", None), m.get("touchpoints", []))
            if observations:
                ctx["drive_by_observations"] = observations
            if impl.get("review_findings_to_address"):
                ctx["review_findings_to_address"] = impl["review_findings_to_address"]
            if impl.get("last_correction"):
                ctx["previous_attempt_failed"] = impl["last_correction"]
            if impl.get("verification"):
                ctx["previous_verification"] = impl["verification"]
        if step == "related-tasks":
            cands = self.candidates(task)
            impl["candidate_ids"] = ctx["candidate_ids"] = [c["id"] for c in cands]
            ctx["candidates"] = cands
        if step in ("protect-tests", "verify-done"):
            ctx["checks"], ctx["guards"] = impl.get("last_check"), impl.get("guards", [])
            ctx["guard_proofs"] = impl.get("guard_proofs", [])
            ctx["criterion_staleness"] = self.criterion_staleness(tree, m)
        if step == "verify-done":
            ctx["baseline"] = impl.get("baseline")
            ctx["guard_proofs"] = impl.get("guard_proofs", [])
            # The executed criterion records are the run behind each verdict; hand them to the verifier only
            # when they were bound to this candidate head, never a stale run from another revision.
            stored = impl.get("criterion_records") or {}
            ctx["criterion_records"] = stored.get("records") if stored.get("head") == head else None
            # Refreshed, then passed through: the protection-time snapshot can predate a case a done
            # criterion names, so the stored pair is recollected from this tree before the context reads it.
            impl["test_inventory"] = self.test_inventory(tree)
            impl["test_inventory_revision"] = self.test_inventory_revision(tree)
            ctx["test_inventory"] = impl.get("test_inventory", [])
            ctx["test_inventory_revision"] = impl.get("test_inventory_revision", "")
        if step in ("implement", "protect-tests", "referee") and impl.get("referee_directive"):
            ctx["referee_directive"] = impl["referee_directive"]
        if step == "referee":
            ctx["referee_request"] = impl.get("referee_request")
            ctx["referee_history"] = impl.get("referee_history", [])
            ctx["previous_attempt_failed"] = impl.get("last_correction")
            ctx["checks"], ctx["guards"] = impl.get("last_check"), impl.get("guards", [])
            ctx["guard_proofs"] = impl.get("guard_proofs", [])
            ctx["verification"] = impl.get("verification")
            ctx["review_findings_to_address"] = (impl.get("review_findings_to_address")
                                                 or (impl.get("adversarial_review") or {}).get("open") or {})
            ctx["repo_files"] = self.repo_files(tree)
            if isinstance(m.get("assessment"), dict):
                ctx["assessment"] = m["assessment"]
        return ctx

    # --- the step machine ----------------------------------------------------------------
    def advance(self, task):
        m = task["metadata"]["sofa"]
        step = m.get("next_step")
        need(step in CURSORS, "not an implementation cursor: " + repr(step))
        if step != "worktree" and not self.tree_exists(m):
            # A prior park or merge removed the worktree; recreate it before resuming mid-graph.
            self.ensure_worktree(task, m)
        run = output = None
        nxt, parked = None, False
        if step == "worktree":
            self.ensure_worktree(task, m)
            nxt = "related-tasks"
        elif step in MODEL:
            tree = self.tree_of(m)
            if step == "protect-tests":
                impl = m.setdefault("impl", {})
                report = self.run_checks(tree)
                impl["last_check"] = report
                if self.git(tree, "rev-parse", "HEAD") == (impl.get("base") or ""):
                    # The first protection starts at the base revision, so this full-suite run IS the baseline.
                    # Keep it as the evidence a "green at base" criterion is verified against: the later
                    # check-build runs overwrite last_check, so it would otherwise be lost.
                    impl["baseline"] = report
                if not report["passed"]:
                    # A first protection must start from a green tree. A rework re-runs protection on a tree
                    # that already carries the verifier's earlier tests; a red guard there is the verifier's
                    # to repair, not a reason to park before it gets a turn. Judge freshness by the tree itself:
                    # a committed protection test moves HEAD past the base, so a stale recorded head can no
                    # longer make a re-run look like a fresh (genuinely red base) start.
                    fresh = self.protect_is_fresh(impl, self.git(tree, "rev-parse", "HEAD"))
                    if fresh and self.rebase_baseline(task, tree, m):
                        report = self.run_checks(tree)
                        impl["last_check"] = report
                        if report["passed"]:
                            impl["baseline"] = report
                    if not report["passed"]:
                        if fresh:
                            m["park_reason"] = "baseline checks failed: " + self.diagnostics(report)
                            return self.project(task, m, None, parked=True)
                        self.log("implement.protect_baseline_red", issue=task["id"],
                                 reason=self.diagnostics(report))
            output, run = self.model_turn(task, step, self.context(task, m, step, tree))
            nxt = self.apply_model_step(task, m, step, output, tree)
            parked = nxt is None
        elif step == "check-build":
            tree = self.tree_of(m)
            impl = m.setdefault("impl", {})
            conflicts = self.integrate_main_before_checks(task, m, tree)
            if conflicts:
                if not self.resolve_check_build_conflict(task, m, tree, conflicts):
                    return self.project(task, m, None, parked=True)
            report = self.run_checks(tree)
            impl["last_check"] = report
            if not report["passed"]:
                # A failing case that the protection step added belongs to that step: the implementer may not
                # edit a sensor, so send the correction there instead of burning its turns on a test it cannot fix.
                failures = {name for check in report["checks"] for name in (check.get("failures") or [])}
                # A guard that errors on its own definition (a NameError/SyntaxError in the guard code) is the
                # protection step's bug; a guard that fails its assertion — or errors on missing production code
                # — is a contract the implementer must satisfy by changing production, not a sensor to rewrite.
                declared = guard_cases(m)
                routed = bool(failures & declared) and self.broken_guard(report)
                if not routed and failures:
                    # Test ownership is deterministic from the guard declarations and protection commit: a
                    # non-declared failing test in a protection-owned module is test-repair, while a new test
                    # file the implementer added after protection belongs to the implementer.
                    owned = self.protection_test_modules(tree, m)
                    non_guard = {f for f in failures if f not in declared}
                    if owned and non_guard:
                        inventory = self.test_inventory(tree)
                        routed = any(c.split(".")[-1] in non_guard and any(part in owned for part in c.split("."))
                                     for c in inventory)
                        if not routed:
                            routed = any(any(stem == name or name.startswith(stem + ".") or stem in name
                                             for stem in owned) for name in non_guard)
                if routed:
                    nxt = self.repair_guard(task, m, "check-build failed: " + self.diagnostics(report),
                                            nxt="protect-tests")
                else:
                    nxt = self.correct(task, m, "check-build failed: " + self.diagnostics(report),
                                       nxt="implement")
                parked = nxt is None
            else:
                impl["test_inventory"] = self.test_inventory(tree)
                impl["test_inventory_revision"] = self.test_inventory_revision(tree)
                # Run each done criterion at the revision the configured checks just verified, and bind the
                # records to that head: verify-done then judges a verdict against the run behind it instead of
                # trusting the reply's word for a criterion nobody executed.
                from .checks import run_criteria
                # The criteria mapping's values are the criterion definitions; its keys are bare ids, and
                # run_criteria refuses a bare id. Passing the keys made check-build raise
                # "invalid criterion: C4" on every fixture whose criteria were never executed.
                try:
                    rows = run_criteria(tree, list(criteria(m["done_criteria"]).values()),
                                        timeout=self.op["timeout"])
                except Refused as exc:
                    # A criterion the checks module cannot run leaves no record and must not fail a green
                    # check-build; verify-done then judges that criterion on the reply alone, as before.
                    rows = []
                    log = getattr(self, "log", None) or (lambda *a, **k: None)
                    log("implement.criteria_unrun", issue=task["id"], error=str(exc)[:200])
                try:
                    verified_head = self.git(tree, "rev-parse", "HEAD")
                except Refused:
                    verified_head = ""
                impl["criterion_records"] = {"head": verified_head,
                                             "records": {str(r.get("id")): r for r in rows}}
                # Execute each guard's mutation so a vacuous test cannot pass for the wrong reason. A rejected
                # mutation goes to its own list, so guard_proofs keeps only proofs and the gate still sees it.
                rejections = []
                proofs = impl["guard_proofs"] = self.prove_guards(tree, m, rejections)
                impl["guard_rejections"] = rejections
                gaps = guard_gaps(m, proofs, rejections, include_rejections=False)
                bad = [p for p in proofs if self.proof_needs_protection(p)]
                readable = any(isinstance(r, dict) for r in rejections or [])
                if bad or gaps or readable:
                    # The guard or its mutation is at fault, and only the protection step may change a guard
                    # test; send it back there to re-declare the sensor. One budget governs the whole message.
                    proof_part = (bounded_lines(self.proof_failures(bad).split(" | "), PROOF_TOTAL)
                                  if bad else "")
                    gaps_part = bounded_lines(gaps, GAP_TOTAL) if gaps else ""
                    remaining = CORRECTION_TOTAL - 60 - len(proof_part) - len(gaps_part)
                    stale_part = (self.stale_guard_failures(tree, rejections, max(CORRECTION_FLOOR, remaining))
                                  if readable else "")
                    message = bounded_lines([proof_part, gaps_part, stale_part], CORRECTION_TOTAL,
                                            tail="and %d more correction part(s)")
                    nxt = self.repair_guard(task, m, message, nxt="protect-tests")
                    parked = nxt is None
                else:
                    impl.pop("guard_repair_seen", None)
                    nxt = "verify-done"
        else:  # review-prepare
            tree = self.tree_of(m)
            self.prepare_review(task, m, tree)
            nxt = OUT_QUEUE
        projected = self.project(task, m, nxt, parked=parked)
        if run is not None:
            self.finalize(run, output)
        return projected

    def clear_untracked_store_snapshots(self, tree):
        """Remove untracked live-store snapshot files that would block a main merge.

        The live store is shared bookkeeping, not task code. When main adds a snapshot path that an older
        task worktree already carries as an untracked file, git refuses to merge before conflict handling
        can run. Drop only untracked files under store_commit.SCOPE; main's snapshot is authoritative, the
        same policy the tracked store-conflict resolution follows.
        """
        from .store_commit import SCOPE
        untracked = self.git(tree, "ls-files", "--others", "--exclude-standard").splitlines()
        removed = []
        root = Path(tree)
        for raw in untracked:
            rel = raw.strip()
            if not rel or not any(rel.startswith(prefix) for prefix in SCOPE):
                continue
            path = root / rel
            if path.is_symlink() or path.is_file():
                path.unlink()
                removed.append(rel)
        return removed

    def integrate_main_before_checks(self, task, m, tree):
        """Merge current origin/main into the task branch before model checks run.

        Returns the list of code-conflict paths when the merge cannot complete cleanly, otherwise [].
        A task branch cut before an unrelated shared fix must see that fix before check-build; the
        implement model returns edits only and cannot run git, so the operator instruction to merge main
        is carried out here. On conflict the merge is recorded and aborted for the merge-conflict resolver.
        """
        impl = m.setdefault("impl", {})
        try:
            self.git(tree, "-c", "core.sshCommand=ssh -F /dev/null", "fetch", "--quiet", "origin", "main")
            latest = self.git(tree, "rev-parse", "origin/main")
            before = self.git(tree, "rev-parse", "HEAD")
            if latest == before:
                return []
            try:
                self.git(tree, "merge-base", "--is-ancestor", latest, before)
                return []
            except Refused:
                pass
            self.clear_untracked_store_snapshots(tree)
            try:
                self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                         "merge", "--no-edit", "origin/main")
            except Refused:
                conflicts = [line.strip() for line in self.git(
                    tree, "diff", "--name-only", "--diff-filter=U").splitlines() if line.strip()]
                code_conflicts = [path for path in conflicts
                                  if path != ".sofa" and not path.startswith(".sofa/")]
                if not conflicts or code_conflicts:
                    try:
                        self.git(tree, "merge", "--abort")
                    except Refused:
                        pass
                    base = self.git(tree, "merge-base", before, latest)
                    prior = impl.get("merge_conflict") or {}
                    round_number = int(prior.get("round") or 0) + 1
                    impl["merge_conflict"] = {
                        "base": base, "ours": before, "theirs": latest,
                        "paths": code_conflicts, "round": round_number}
                    self.log("implement.main_integrate_conflict", issue=task.get("id"),
                             paths=code_conflicts)
                    return code_conflicts
                try:
                    self.git(tree, "checkout", "--theirs", "--", *conflicts)
                    self.git(tree, "add", "--", *conflicts)
                    self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                             "commit", "--no-edit")
                except Refused:
                    try:
                        self.git(tree, "merge", "--abort")
                    except Refused:
                        pass
                    return []
            merged = self.git(tree, "rev-parse", "HEAD")
            if merged == before:
                return []
            self.git(tree, "merge-base", "--is-ancestor", latest, merged)
            impl["head"] = merged
            self.log("implement.main_integrated", issue=task.get("id"), base=latest, head=merged)
            return []
        except Refused:
            return []

    def resolve_check_build_conflict(self, task, m, tree, paths):
        """Run the existing merge-conflict resolver turn for a check-build integration conflict."""
        from .promote import CONFLICT_CONTRACT, Promoter
        helper = Promoter(self.repo, self.state, self.store, self.ledger, self.op, self.p,
                          self.files, self.versions, self.stamp, self.path, self.log)
        impl = m.setdefault("impl", {})
        conflict = impl.get("merge_conflict") or {}
        base, ours, theirs = conflict.get("base"), conflict.get("ours"), conflict.get("theirs")
        related = helper.conflict_related_paths(tree, base, ours, paths)
        allowed = [*paths, *[p for p in related if p not in paths]]
        diffs = {p: {"base_ours": self.git(tree, "diff", base, ours, "--", p),
                     "base_theirs": self.git(tree, "diff", base, theirs, "--", p),
                     "ours_theirs": self.git(tree, "diff", ours, theirs, "--", p)} for p in allowed}
        history = [entry for entry in (impl.get("merge_conflict_history") or [])
                   if isinstance(entry, dict)]
        context = dict(task=task["id"], title=task.get("title") or "",
                       description=task.get("description") or "",
                       round=conflict.get("round"), base=base, ours=ours, theirs=theirs,
                       conflicts=list(paths), related_paths=related, editable_paths=allowed, diffs=diffs,
                       contents=helper._conflict_contents(tree, ours, theirs, allowed, diffs),
                       previous_attempts=history, outcomes=["resolved", "rework", "unresolvable"],
                       contract=CONFLICT_CONTRACT)
        out, run = helper.model_turn(task, "merge-conflict", context, process="validate-and-merge")
        helper.finalize(run, out)
        attempt = helper._conflict_attempt(out, conflict, paths, ours, theirs)
        impl["merge_conflict_history"] = [*history, attempt][-50:]
        self.log("implement.merge_conflict_turn", issue=task.get("id"),
                 outcome=out.get("outcome"), paths=list(paths))
        if out.get("outcome") != "resolved":
            reason = str(out.get("reason") or out.get("note") or "resolver did not resolve the conflict")
            impl["last_correction"] = "merge conflict not resolved: " + reason[:900]
            m["park_reason"] = "merge conflict needs resolution: " + reason[:700]
            return False
        edited = helper.apply_resolution(tree, allowed, out.get("edits") or [])
        if edited:
            self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                     "commit", "-m", "Resolve the conflict with main in " + ", ".join(edited))
        helper.merge_main_after_resolution(tree, allowed)
        merged = self.git(tree, "rev-parse", "HEAD")
        impl["head"] = merged
        impl.pop("merge_conflict", None)
        self.log("implement.merge_conflict_resolved", issue=task.get("id"), head=merged)
        return True

    def rebase_baseline(self, task, tree, m):
        """Fast-forward a stale base to origin/main before calling a red baseline fatal."""
        impl = m.setdefault("impl", {})
        base = impl.get("base") or self.git(tree, "rev-parse", "HEAD")
        head = self.git(tree, "rev-parse", "HEAD")
        if head != base:
            return False
        try:
            self.git(tree, "-c", "core.sshCommand=ssh -F /dev/null", "fetch", "--quiet", "origin", "main")
            latest = self.git(tree, "rev-parse", "origin/main")
        except Refused:
            return False
        if latest == head:
            return False
        moved = False
        try:
            self.git(tree, "merge", "--ff-only", "origin/main")
            # `merge --ff-only` to an ancestor reports success ("Already up to date") without moving HEAD,
            # so a fresh branch carrying a local store-only commit ahead of origin/main still needs the reset.
            moved = self.git(tree, "rev-parse", "HEAD") == latest
        except Refused:
            moved = False
        if not moved:
            # A fresh branch can sit on a local store-only snapshot commit that origin/main does not
            # contain, so ff-only refuses or is a no-op even though the branch has no task commits. The
            # worktree is clean at head == base, so moving the branch to origin/main discards no work and
            # replaces the stale base snapshot with the current one.
            try:
                if self.git(tree, "status", "--porcelain").strip():
                    return False
                self.git(tree, "reset", "--hard", "origin/main")
            except Refused:
                return False
            if self.git(tree, "rev-parse", "HEAD") != latest:
                return False
        impl["base"] = latest
        impl["head"] = latest
        self.log("implement.baseline_rebased", issue=task["id"], old_base=base, new_base=latest)
        return True

    def escalate_process_review(self, task, m, *, question, reason, resume):
        """File a process-review item for a repeated loop and signal the task should park.

        Returning None lets the caller park the task through the normal projection, so no second
        human-gate decision is asked about the task itself.
        """
        task_id = str(task.get("id") or "")
        detail = {
            "task": task_id,
            "title": str(task.get("title") or ""),
            "question": str(question)[:1500],
            "reason": str(reason)[:1500],
            "resume": str(resume or ""),
        }
        self.log("implement.process_review", issue=task_id, reason=detail["reason"][:400])
        created_id = None
        store = getattr(self, "store", None)
        if store is not None and hasattr(store, "create"):
            existing = None
            if hasattr(store, "list"):
                try:
                    for item in store.list(status="open"):
                        meta = ((item.get("metadata") or {}).get("sofa") or {})
                        pr = meta.get("process_review") if isinstance(meta, dict) else None
                        if isinstance(pr, dict) and pr.get("task") == task_id:
                            existing = item
                            break
                except Refused:
                    existing = None
            if existing is not None:
                created_id = existing.get("id")
            else:
                title = "Process review: repeated referee loop for " + task_id
                description = (
                    "A task returned to the referee with essentially the same question after its "
                    "previous decision, so the loop did not progress.\n\n"
                    "Task: %s — %s\nResume cursor: %s\nRepeated question: %s\nLast failure: %s\n\n"
                    "Review why this loop occurred and fix the process so it cannot repeat. "
                    "Do not make a decision on the original task."
                    % (task_id, detail["title"], detail["resume"], detail["question"], detail["reason"])
                )
                try:
                    revision = str(m.get("impl", {}).get("head") or "")
                    if not revision:
                        revision = self.git(self.repo, "rev-parse", "HEAD")
                except Refused:
                    revision = ""
                source = {"path": "internal", "revision": revision,
                          "entry_sha256": hashlib.sha256(description.encode("utf-8")).hexdigest()}
                try:
                    saved = store.create(
                        title=title, description=description, issue_type="task",
                        priority=2, labels=["sofa:q-internal-issues"],
                        metadata={"sofa": {"schema_version": 1, "source": source,
                                           "origin": {"kind": "process-review", "task": task_id},
                                           "process_review": detail}})
                    created_id = saved.get("id") if isinstance(saved, dict) else None
                except Refused:
                    created_id = None
        m.setdefault("impl", {})["process_review"] = {**detail, "issue": created_id}
        m["park_reason"] = "process review requested: repeated referee question: " + detail["reason"][:700]
        return None

    def request_referee(self, task, m, request):
        """Route one blocked decision to the referee unless it repeats an earlier question without progress.

        There is no lifetime round limit: a genuinely new question (different failure state or adjudication
        kind) is progress. Asking the same or a nearly identical question again means the previous answer
        did not move the loop, so the task is parked and a process-review item is escalated instead of
        spending another referee turn or asking the operator to decide the task again.
        """
        impl = m.setdefault("impl", {})
        question = referee_question(request)
        asked = list(impl.get("referee_questions") or [])
        if referee_question_repeats(asked, question):
            self.log("implement.referee_repeat", issue=task["id"], kind=request.get("kind"),
                     rounds=len(asked))
            return False
        rounds = int(impl.get("referee_rounds") or 0)
        impl["referee_rounds"] = rounds + 1
        impl["referee_questions"] = [*asked, question][-REFEREE_HISTORY:]
        impl["referee_request"] = dict(request, round=rounds + 1)
        self.log("implement.referee_requested", issue=task["id"], kind=request.get("kind"), round=rounds + 1)
        return True

    def escalate_to_referee(self, task, m, *, kind, reason, resume, question):
        """Send an automation escalation to the referee first.

        A repeated question is a process failure, not a task choice: it files a process-review item
        and returns None so the task parks instead of opening another task human-gate.
        """
        if self.request_referee(task, m, {"kind": kind, "reason": str(reason)[:1500], "resume": resume}):
            return "referee"
        return self.escalate_process_review(
            task, m, question=referee_question({"kind": kind, "reason": reason, "resume": resume}),
            reason=reason, resume=resume)

    def apply_model_step(self, task, m, step, out, tree):
        impl = m.setdefault("impl", {})
        if step == "referee":
            decision = out.get("decision")
            need(decision in ("allow_exception", "retry", "park"), "invalid referee decision")
            root_cause = text(out.get("root_cause"), "referee root cause")
            instruction = text(out.get("instruction"), "referee instruction")
            raw_paths = out.get("allowed_paths") or []
            need(isinstance(raw_paths, list), "referee allowed_paths must be an array")
            paths = []
            for raw in raw_paths:
                # A referee often names the file with a line range or symbol suffix (path:71-77);
                # touchpoint_path strips that suffix before the path-safety check. Directories and globs are
                # valid when the criteria require a whole group of files.
                path = safe_scope_path(touchpoint_path(str(raw)))
                if path and path not in paths:
                    paths.append(path)
            for path in paths:
                if path.startswith(".git/") or ".." in PurePosixPath(path).parts:
                    raise Refused("referee allowed path is unsafe: " + path)
                if not path.startswith("tests/") and tree is not None and not scope_path_exists(tree, path):
                    raise Refused("referee allowed path does not exist: " + path)
            req = impl.get("referee_request") or {}
            risk_review = req.get("kind") == "risk_approval"
            amended = None
            if decision != "park" and not risk_review and out.get("criteria") is not None:
                amended = list(criteria(out["criteria"]).values())
                m["done_criteria"] = amended
                # Old proofs and executed records described the previous criterion text; clear them so the
                # resumed check-build/protection proves and executes the amended contract.
                impl["guards"] = []
                impl["guard_proofs"] = []
                impl["guard_rejections"] = []
                impl.pop("criterion_records", None)
                impl.setdefault("criteria_amendments", []).append({
                    "round": req.get("round"), "root_cause": root_cause, "instruction": instruction,
                    "at": task.get("updated")})
            impl.setdefault("referee_history", []).append({
                "round": req.get("round"), "kind": req.get("kind"), "decision": decision,
                "root_cause": root_cause, "instruction": instruction, "allowed_paths": paths,
                "criteria_changed": amended is not None,
                "request": req.get("reason"), "at": task.get("updated")})
            if decision == "park":
                impl["referee_request"] = None
                resume = (req.get("resume") if req.get("resume") in CURSORS and req.get("resume") != "referee"
                          else "implement")
                combined = (root_cause + " " + instruction).lower()
                process_terms = ("process review", "process escalation", "process owner", "process loop",
                                 "process-level", "repeated loop", "repeated shared", "repeated shared-main",
                                 "shared repository breakage", "shared-main", "shared main", "shared test",
                                 "referee routing", "referee-dispatch", "workflow loop", "automation",
                                 "no progress", "repeated shared-breakage")
                if any(term in combined for term in process_terms):
                    self.log("implement.referee_process_review", issue=task.get("id"),
                             reason=root_cause[:300])
                    return self.escalate_process_review(
                        task, m, question=f"referee park: {instruction}",
                        reason=f"{root_cause} {instruction}", resume=resume)
                if isinstance(out.get("operator_gate"), dict):
                    from .decisions import validate_gate_details
                    try:
                        gate_details = validate_gate_details(out["operator_gate"])
                    except Refused as exc:
                        raise ValueError("operator_gate: " + str(exc)) from exc
                    return self.open_operator_gate(task, m, gate_details["decision"], resume,
                                                   details=gate_details)
                question = (f"Referee requests an operator decision for {task.get('id')}. Needed input: "
                            f"{instruction[:900]}. Root cause: {root_cause[:700]}. Resume cursor: {resume}. "
                            "Approve with the needed input to resume this step, or deny to park the task.")
                return self.open_operator_gate(task, m, question, resume)
            if decision == "allow_exception" and paths:
                added = apply_scope_expansion(
                    task, m, [{"path": p, "reason": "referee exception: " + root_cause} for p in paths],
                    "referee")
                if added:
                    self.log("implement.scope_expanded", issue=task["id"], step="referee", paths=added)
            # Any refereed continuation (retry or an allowed exception) grants one focused extra correction
            # round, not a fresh full budget: the next correction lands at the configured cap and a further
            # distinct question returns to the referee; a repeated question fails to the operator gate.
            # A release-time risk approval is not a correction round, so it leaves that budget untouched.
            if not risk_review:
                impl["corrections"] = max(0, self.correction_limit(m) - 1)
            impl["referee_directive"] = {"root_cause": root_cause, "instruction": instruction,
                                         "decision": decision, "paths": paths}
            impl["referee_request"] = None
            if risk_review:
                m["approval_required"] = False
                m["risk_approval"] = {
                    "decision": decision, "root_cause": root_cause, "instruction": instruction,
                    "risk": (m.get("assessment") or {}).get("change_risk"),
                    "at": task.get("updated")}
                resume = "worktree"
            else:
                resume = (req.get("resume") if req.get("resume") in CURSORS
                          and req.get("resume") != "referee" else "implement")
                if amended is not None:
                    resume = "check-build"
                elif resume == "protect-tests" and any(not p.startswith("tests/") for p in paths):
                    # A protection exception that grants production paths belongs to implement:
                    # protect-tests may only edit tests, so resuming there would be refused forever.
                    resume = "implement"
            self.log("implement.referee_decided", issue=task["id"], decision=decision, resume=resume,
                     allowed_paths=paths, criteria_changed=amended is not None)
            return resume
        if step == "related-tasks":
            related = out.get("related") or []
            need(set(related) <= set(impl.get("candidate_ids", [])), "related item was not offered")
            impl["related"] = related
            return "protect-tests"
        if step == "protect-tests":
            # Guard shape: {criterion, path, case, wrong_change}; wrong_change names the sensor, and an exact
            # mutation is optional fast path only, so no preimage is transcribed.
            expansions = parse_scope_expansion(out)
            expanded_paths = {entry["path"] for entry in expansions}
            declared_before = {touchpoint_path(str(t)) for t in m.get("touchpoints") or []}
            touchpoints_before = list(m.get("touchpoints") or [])
            expansion_records_before = list(impl.get("scope_expansions") or [])
            verdict = verdict_of(out.get("verdict"))
            need(verdict in ("protected", "protected-after-additions", "unprotected-with-reasons"),
                 "unknown protection verdict")
            if verdict == "unprotected-with-reasons":
                evidence = text(out.get("evidence"), "unprotected evidence")
                self.log("implement.guard_unprotected", issue=task["id"], reason=evidence[:400])
                question = ("Protection reports a touchpoint cannot be guarded for %s: %s. Provide a guard "
                            "strategy or accept the risk; the worktree and branch are preserved."
                            % (task["id"], evidence[:700]))
                return self.escalate_to_referee(task, m, kind="unprotected_criteria",
                                                reason=evidence, resume="protect-tests", question=question)
            edits, guards = optional_edits(out) or [], out.get("guards") or []
            if not isinstance(edits, list):
                return self.repair_guard(task, m, "edits must be an array", nxt="protect-tests")
            done = m.get("done_criteria") or []
            guards = [dict(g, criterion=canonical_guard_criterion(g.get("criterion"), done))
                      if isinstance(g, dict) else g for g in guards]
            verdict = normalized_verdict(verdict, edits)
            if edits:
                guard_edits(edits)
                if tree is not None:
                    for edit in edits:
                        path = touchpoint_path(str(edit.get("path") or ""))
                        if ((Path(tree) / path).exists() and path not in declared_before
                                and path not in expanded_paths):
                            return self.repair_guard(
                                task, m,
                                "editing existing test %s requires a scope_expansion entry naming the path and "
                                "reason; protected tests and pins may only change under a documented expansion"
                                % path, nxt="protect-tests")
                added = apply_scope_expansion(task, m, expansions, "protect-tests")
                if added:
                    self.log("implement.scope_expanded", issue=task["id"], step="protect-tests", paths=added)
                before = self.git(tree, "rev-parse", "HEAD")
                try:
                    self.write(tree, edits)
                except Refused as exc:
                    m["touchpoints"] = touchpoints_before
                    impl["scope_expansions"] = expansion_records_before
                    return self.repair_guard(task, m, "the guard edit did not apply: " + str(exc),
                                             nxt="protect-tests")
                self.commit(tree, self.commit_subject(task, m, protect=True), self.commit_body(task, m, protect=True),
                            paths=[e.get("path") for e in edits])
                report = self.run_checks(tree)
                if report["passed"] or guard_only_failures(report, guards):
                    impl["last_check"] = report
                    impl["head"] = self.git(tree, "rev-parse", "HEAD")
                    if not report["passed"]:
                        # The guard asserts an artifact this change creates, so it is red until implement
                        # (a regression sensor in the TDD sense). Keep it; the post-implement full-suite
                        # check must make it green, so this is never a way to leave a broken sensor.
                        impl["guard_pending"] = self.diagnostics(report)
                        failed = {name.split(".")[-1] for check in report.get("checks", [])
                                  for name in (check.get("failures") or [])}
                        # Record which cases were red so guard proofs know the feature is pending.
                        impl["pending_guard_cases"] = sorted(set(impl.get("pending_guard_cases") or []) | failed)
                        self.log("implement.guard_pending", issue=task["id"], reason=impl["guard_pending"])
                else:
                    # The verifier's added test is wrong; discard it rather than leave a red sensor. The test
                    # is protection-owned, so this is a test-repair turn, not an item correction. The scope
                    # expansion declared for that discarded edit is rolled back with it.
                    self.git(tree, "reset", "--hard", before)
                    m["touchpoints"] = touchpoints_before
                    impl["scope_expansions"] = expansion_records_before
                    impl["guard_failure"] = self.diagnostics(report)
                    self.log("implement.guard_discarded", issue=task["id"], reason=impl["guard_failure"])
                    return self.repair_guard(task, m,
                                             "the added guard test failed the checks: " + impl["guard_failure"],
                                             nxt="protect-tests")
            # The boundary the implement diff is judged against: the protection commit (or the head when the
            # protection step added nothing). verify-done's integrity comes from this, not the model.
            impl["protection_head"] = self.git(tree, "rev-parse", "HEAD")
            impl["test_inventory"] = self.test_inventory(tree)
            impl["test_inventory_revision"] = self.test_inventory_revision(tree)
            # A textual mutation is only an optional fast path; prose or a malformed mutation is dropped
            # instead of turning into a correction loop. The deterministic differential proof is authoritative.
            normalized = []
            for guard in guards:
                if not isinstance(guard, dict):
                    continue
                guard = dict(guard)
                mutation = guard.get("mutation")
                if not (isinstance(mutation, dict) and mutation.get("path") and mutation.get("old")
                        and isinstance(mutation.get("new"), str)):
                    guard.pop("mutation", None)
                normalized.append(guard)
            guards = normalized
            stale = self.stale_guards(tree, guards)
            if stale:
                # Fall back to the deterministic differential proof; never ask the model to copy a preimage.
                self.log("implement.guard_mutation_stale", issue=task["id"],
                         cases=[item[0] for item in stale])
            inventory = impl["test_inventory"]
            unknown = [g.get("case") for g in guards
                       if inventory and not self.known_case(g.get("case"), inventory)
                       and not self.pending_guard(g, inventory, tree)]
            if unknown:
                permitted = (", ".join(sorted({touchpoint_path(t) for t in m.get("touchpoints") or []}))
                             or "none declared")
                return self.repair_guard(task, m, unknown_case_message(unknown, inventory, permitted),
                                         nxt="protect-tests")
            impl["guards"] = dedupe_guards(guards)
            impl["referee_directive"] = None
            # The guard repair this protection turn answered is now addressed; the next implement
            # turn must not be told the old guard failure is still unfixed.
            impl["last_correction"] = None
            return "implement"
        if step == "implement":
            expansions = parse_scope_expansion(out)
            expanded_paths = {entry["path"] for entry in expansions}
            edits = optional_edits(out) or []
            if not edits:
                problem = implement_acknowledgement_problem(m, out, tree)
                if problem:
                    return self.correct(task, m, problem)
                noop = out.get("noop")
                if noop and not impl.get("implement_head") and self.head_of(tree):
                    # The noop advance claims the candidate head already satisfies the criteria, so the claim
                    # needs the commit it is about: a first turn that committed nothing cannot skip the edits
                    # and cite a head it never produced.
                    return self.correct(task, m, "a noop advance needs a recorded implement_head: the candidate "
                                                 "head must already be a commit this task produced; return the "
                                                 "edits the criteria require")
                impl["acknowledgement"] = {"criteria": out.get("criteria"), "noop": noop}
                if noop:
                    impl["noop"] = noop
                if isinstance(out.get("resolved"), dict):
                    impl["review_responses"] = out["resolved"]
                impl["referee_directive"] = None
                impl["last_correction"] = None
                self.log("implement.acknowledged", issue=task.get("id"),
                         criteria=[row.get("id") for row in out.get("criteria") or [] if isinstance(row, dict)])
                return "check-build"
            from .improvements import (drive_by_candidates, drive_by_within_bounds,
                                       remove_file_observation_ids)
            drive_ids, drive_edits = [], []
            raw_drive = out.get("drive_by")
            if raw_drive is not None:
                if not isinstance(raw_drive, list):
                    return self.correct(task, m, "drive_by must be an array of {observation, edits} objects")
                offered = {o["id"]: o for o in drive_by_candidates(self.store, m.get("touchpoints", []))}
                for entry in raw_drive:
                    if (not isinstance(entry, dict) or not isinstance(entry.get("observation"), str)
                            or not isinstance(entry.get("edits"), list) or not entry["edits"]):
                        return self.correct(task, m, "drive_by entry needs an observation id and nonempty edits")
                    observation = entry["observation"]
                    if observation not in offered:
                        return self.correct(task, m, "drive_by names an observation that was not offered: "
                                            + observation)
                    if observation in drive_ids:
                        return self.correct(task, m, "drive_by repeats an observation: " + observation)
                    drive_ids.append(observation)
                    drive_edits.extend(entry["edits"])
                if drive_edits:
                    base = impl.get("base") or self.git(tree, "rev-parse", "HEAD")
                    head = self.git(tree, "rev-parse", "HEAD")
                    stat = self.git(tree, "diff", "--numstat", self.diff_base(tree, base, head), head)
                    base_lines = 0
                    for row in stat.splitlines():
                        parts = row.split("\t")
                        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                            base_lines += int(parts[0]) + int(parts[1])
                    if not drive_by_within_bounds(drive_edits, m.get("touchpoints", []), base_lines,
                                                  observation_count=len(drive_ids)):
                        return self.correct(task, m, "drive-by fix exceeds the bounded small-edit budget "
                                                     "(same touchpoints, <=2 observations, <=50 lines or 10% "
                                                     "of the task diff); leave it in file memory")
                    edits = [*edits, *drive_edits]
            allowed = {touchpoint_path(t) for t in m.get("touchpoints", [])} | expanded_paths
            outside = [e.get("path") for e in edits
                       if not edit_in_scope(str(e.get("path") or ""), allowed, tree)]
            if outside:
                # A model that "fixes" a failing test by editing an existing file outside its criteria can
                # revert a recent main fix and loop check-build forever. Declared files and new tests are in
                # scope; edits to other existing files are not. An out-of-scope edit that is only an existing
                # test is a protected sensor: only protect-tests may change it, so route the rework there with
                # the findings instead of deadlocking the implementer on a test it can never edit.
                outside_tests = [p for p in outside if str(p).startswith("tests/")]
                if outside_tests and len(outside_tests) == len(outside):
                    return self.repair_guard(task, m, "the guard test(s) %s are protected and outside this task's "
                                                       "permitted files (%s); protect-tests must extend them"
                                             % (", ".join(sorted(set(map(str, outside_tests)))),
                                                ", ".join(sorted(allowed))), nxt="protect-tests")
                return self.correct(task, m, "the edit(s) %s are outside the task's permitted files (%s); "
                                             "implement only the linked criteria there, or add a new test file"
                                    % (", ".join(sorted(set(map(str, outside)))), ", ".join(sorted(allowed))))
            try:
                self.write(tree, edits)
            except Refused as exc:
                # A malformed edit is an output-contract failure, not a candidate correction. The model_turn
                # validator already asked once in the still-open session; if it still cannot apply, the
                # caller classifies this as output-contract and retries without charging the item budget.
                raise Refused("the proposed edit did not apply: " + str(exc)) from exc
            added = apply_scope_expansion(task, m, expansions, "implement")
            if added:
                self.log("implement.scope_expanded", issue=task["id"], step="implement", paths=added)
            # A corrective round changes the work, not the history: amend this task's implement commit (the
            # tip, since check-build commits nothing) instead of piling up identical commits on the branch.
            # Amend only an unpublished implement commit. Once the branch/PR head has been published, amending
            # it would rewrite remote history and the plain fast-forward push would rightly reject it.
            published_head = (impl.get("pull_request") or {}).get("head")
            amend = (impl.get("implement_head") is not None
                     and self.git(tree, "rev-parse", "HEAD") == impl["implement_head"]
                     and published_head != impl["implement_head"])
            impl["implement_head"] = impl["head"] = self.commit(
                tree, self.commit_subject(task, m), self.commit_body(task, m), amend=amend,
                paths=[e.get("path") for e in edits])
            if drive_ids and hasattr(self.store, "memory_put") and hasattr(self.store, "memory_keys"):
                remove_file_observation_ids(self.store, drive_ids)
            if isinstance(out.get("resolved"), dict):
                impl["review_responses"] = out["resolved"]
            impl["referee_directive"] = None
            return "check-build"
        if step == "verify-done":
            # Test integrity is the runner's call, diffed from the implement commit against the protection
            # commit (or the branch base when the protection boundary predates this code): the model's label is
            # advisory, so a mislabelled new-test-only change cannot deadlock the verifier into a correction the
            # implementer can never satisfy.
            # Judge the implement commit itself, not base..head: a task that merged main mid-flight would
            # otherwise show main's own test edits as "touched". The protection commit (recorded going forward)
            # is exact; the implement commit's parent is the fallback for a task that predates that record.
            head = impl.get("implement_head")
            stored = impl.get("criterion_records")
            if not isinstance(stored, dict):
                stored = {}
            if stored.get("head") and head:
                # A candidate whose criterion records were executed at another head is not accepted: the run
                # says nothing about this revision, so rework instead of letting the gate read it as evidence.
                # The candidate head is the current tree HEAD: a protection commit after the implement commit
                # (guard repair) moves HEAD without changing implement_head, and check-build ran at that HEAD.
                candidate = impl.get("head") or head
                git_fn = getattr(self, "git", None)
                if callable(git_fn):
                    try:
                        candidate = git_fn(tree, "rev-parse", "HEAD") or candidate
                    except Refused:
                        pass
                if stored["head"] != candidate:
                    return self.correct(task, m, "the stored criterion records were executed at %s, not at the "
                                                 "candidate head %s; re-run check-build on this head"
                                        % (stored["head"], candidate))
            records = stored.get("records") or {}
            boundary = self.integrity_boundary(task, tree, impl, head)
            declared = {touchpoint_path(t) for t in m.get("touchpoints", [])}
            computed = self.test_integrity(tree, boundary, head, declared)
            if computed and computed != out.get("integrity"):
                self.log("implement.integrity_reconciled", issue=task["id"],
                         reported=out.get("integrity"), computed=computed)
                out["integrity"] = computed
            verification = dict(out)
            verification.setdefault("criterion_staleness", self.criterion_staleness(tree, m))
            impl["verification"] = verification
            # An unproved criterion is an unmet one whatever the reply claims, so the guard gate runs before the
            # verification shape check: a candidate whose verdicts would all pass still goes back to the step
            # that owns the guard, never to the implementer. The acceptance check in Delivery.accept
            # (src/sofa/delivery.py) compares the same two sets, so a gap that reached here could never be
            # accepted anyway.
            gaps = guard_gaps(m, impl.get("guard_proofs", []), impl.get("guard_rejections") or [],
                              include_rejections=False)
            if gaps:
                return self.repair_guard(task, m, "guard proof does not cover every done criterion: "
                                         + bounded_lines(gaps, GAP_TOTAL), nxt="protect-tests")
            # The runner executes the criteria in its own worktree at the verified head and this step re-runs
            # them in its tree, so a ``pass`` verdict rests on a real run, never on the verifier's word.
            defined = criteria(m["done_criteria"])
            # The runner's own executor runs the criteria in this tree at the configured step timeout, the same
            # call the check-build branch makes; a Worker built without __init__ (a test seam) names no profile,
            # so the adapter's bounded default applies instead of raising on the missing key.
            op = getattr(self, "op", None)
            executions = run_criteria(tree, defined,
                                      timeout=op.get("timeout") if isinstance(op, dict) else None)
            out = dict(out, executions=executions)
            # The candidate's staleness note was recorded before the criteria ran; storing the reply alone
            # dropped it, so the persisted verification lost the block a later run and the review read.
            impl["verification"] = dict(verification, **out)
            # The gate raises when a pass cites no executed run. Keep that refusal as the correction's opening
            # cause instead of letting the step die on it, so the round names the row it refused; a refusal that
            # escaped as an exception reached neither the implementer nor the operator.
            refusal, passed_gate = "", True
            try:
                passed_gate = check_verification(out, criteria(m["done_criteria"]), records=records,
                                                 executions=executions)
            except Refused as exc:
                passed_gate, refusal = False, str(exc)
            if passed_gate:
                impl.pop("guard_repair_seen", None)
                return "verify-quality"
            # One durable message: the verifier's own non-pass evidence, the refused row, and each criterion's
            # recorded not-run cause. A not-run cause that reached no message stayed invisible to both.
            # The fresh run travels with the corrective text, so an executed nonzero exit behind a pass or an
            # unverifiable verdict is named there instead of being folded into the refused row alone.
            gaps = execution_gaps(executions)
            failures = self.verification_failures(out, records=executions)
            reason = " | ".join(part for part in (
                refusal[:200], gaps[:600], failures[:580]) if part)[:1400]
            # The park-or-rework classification reads the run check-build stored for this head, exactly as it
            # did before this change: a stored executed record refutes an unverifiable verdict and the round
            # reworks, while a candidate whose stored run says nothing keeps the unverifiable referee route the
            # pinned StepTests case requires. The fresh run stays evidence in the text and in the pass rule.
            if self.verification_unverifiable(out, records=records):
                # The verifier found no failed criterion; it could not obtain evidence. Ask the referee first
                # (it may repair a malformed criterion binding or direct protection); only a repeated question
                # or an explicit park opens the operator gate. The question keeps the recorded not-run causes
                # from execution_gaps, so an executor fault reads differently from a criterion nobody ran.
                question = (f"Criterion verification is unverifiable for {task.get('id')}: {reason[:900]}. "
                            "Provide the missing evidence or operator direction, then approve to resume "
                            "verify-done, or deny to park the task.")
                return self.escalate_to_referee(task, m, kind="unverifiable_criteria", reason=reason,
                                                resume="verify-done", question=question)
            return self.correct(task, m, reason)
        if step == "verify-quality":
            impl["prediction"] = self.check_prediction(out)
            return "review-prepare"
        raise Refused("not a model step: " + step)

    def check_prediction(self, out):
        # verify-quality is advisory (a prediction, not a gate), so its checklist must carry evidence but need
        # not match the item keys exactly: a model that keys it by criterion still produced a usable prediction.
        probability = out.get("probability")
        need(probability is None or (type(probability) in (int, float) and 0 <= probability <= 1),
             "invalid review probability")
        checklist = out.get("checklist")
        need(isinstance(checklist, dict) and checklist and all(text(v, "prediction evidence") for v in checklist.values()),
             "invalid review checklist")
        return out

    def correct(self, task, m, reason, *, nxt="implement"):
        impl = m.setdefault("impl", {})
        n = impl.get("corrections", 0) + 1
        limit = self.correction_limit(m)
        impl["corrections"], impl["last_correction"] = n, reason[:1500]
        self.log("implement.correct", issue=task["id"], reason=reason, round=n, limit=limit)
        if n > limit:
            full = f"Correction limit {limit} reached: {reason}"
            if self.request_referee(task, m, {"kind": "correction_limit", "reason": full[:1500],
                                               "resume": nxt}):
                return "referee"
            return self.escalate_process_review(
                task, m,
                question=referee_question({"kind": "correction_limit", "reason": full, "resume": nxt}),
                reason=full, resume=nxt)
        return nxt

    def repair_guard(self, task, m, reason, *, nxt="protect-tests"):
        """Route a guard/test-only failure to deterministic repair without charging correction budget.

        There is no fixed guard-repair budget: the state of the failure is the signal. A new failure state
        keeps the repair loop going (the guard owner is the exact step that can fix a test/guard); a state
        already seen means the loop made no progress or is oscillating, so it goes to a human gate with the
        worktree and branch preserved instead of parking the task in failed-work.
        """
        impl = m.setdefault("impl", {})
        state = {
            "head": impl.get("head"),
            "protection_head": impl.get("protection_head"),
            "guards": impl.get("guards") or [],
            "guard_proofs": impl.get("guard_proofs") or [],
        }
        signature = hashlib.sha256(encode({
            "next": str(nxt), "reason": str(reason)[:1500], "state": state}).encode("utf-8")).hexdigest()
        seen = list(impl.get("guard_repair_seen") or [])
        if signature in seen:
            question = ("Guard/test repair made no progress for %s; the referee must decide. Resume cursor: %s. "
                        "Last failure: %s" % (task.get("id"), nxt, str(reason)[:400]))
            return self.escalate_to_referee(task, m, kind="guard_repair_stalled", reason=reason, resume=nxt,
                                            question=question)
        impl["guard_repair_seen"] = [*seen, signature][-50:]
        impl["last_correction"] = str(reason)[:1500]
        log = getattr(self, "log", None) or (lambda *a, **k: None)
        log("implement.guard_repair", issue=task.get("id"), next=nxt, reason=str(reason)[:500])
        return nxt

    def open_operator_gate(self, task, m, question, resume, *, queue=QUEUE, details=None):
        """Open a human decision gate when automation needs operator input, preserving branch and worktree."""
        from .decisions import open_decision, validate_gate_details
        if resume not in CURSORS or resume == "referee":
            resume = "implement"
        if details is not None:
            details = validate_gate_details(details)
            question = details["decision"]
        policy = {"owner": self.op.get("owner") or "operator", "gate_seconds": 7 * 86400}
        store = getattr(self, "store", None)
        if store is not None and hasattr(store, "manual_gate") and hasattr(store, "gates_for"):
            open_decision(store, task, task.get("id") or "operator", question, policy, queue, resume,
                          details=details)
        else:
            # Lightweight test doubles without the gate store still get the durable decision shape.
            decision = {"id": None, "state": "waiting", "owner": policy["owner"], "question": question,
                        "queue": queue, "resume": resume, "answer": None, "actor": None}
            if details is not None:
                decision.update(details)
            m["decision"] = decision
        log = getattr(self, "log", None) or (lambda *a, **k: None)
        log("implement.operator_gate", issue=task.get("id"), resume=resume, reason=question[:400])
        return "human-gate"

    def open_guard_gate(self, task, m, question, resume):
        """Open a human decision gate for a stuck guard/test repair, preserving all work in place."""
        if resume not in CURSORS or resume == "worktree":
            resume = "protect-tests"
        return self.open_operator_gate(task, m, question, resume)

    @staticmethod
    def known_case(case, inventory):
        """A guard case may be written as the bare method name, Class.method, or the full collected id; accept
        any form whose trailing components match a registered case."""
        tail = str(case or "").split(".")[-2:]
        return bool(tail and any(entry.split(".")[-len(tail):] == tail for entry in inventory))

    @staticmethod
    def pending_guard(guard, inventory, tree=None):
        """A guard that names a case in a module which does not collect yet - its own new test imports production
        code the implement step has not written, or defines the case class conditionally on the new symbol. The
        case cannot be in the inventory until implement lands, so the unknown-case check must not refuse it
        (unittest reports an entirely unimportable module as a ``_FailedTest`` placeholder). A partially
        collected module is still pending when the named class and method are literally defined in the test file.
        """
        case = str((guard or {}).get("case") or "")
        module = case.rsplit(".", 2)[0] if case.count(".") >= 2 else ""
        path = str((guard or {}).get("path") or "")
        stem = PurePosixPath(path).stem if path.endswith(".py") else ""
        for entry in inventory or []:
            if not entry.startswith("unittest.loader._FailedTest."):
                continue
            if (module and entry.endswith("." + module)) or (stem and entry.rsplit(".", 1)[-1] == stem):
                return True
        if tree is not None and path.endswith(".py") and case.count(".") >= 2:
            fp = Path(tree) / touchpoint_path(path)
            class_name, method_name = case.split(".")[-2:]
            try:
                source = fp.read_text(encoding="utf-8", errors="replace") if fp.is_file() else ""
            except _READ_ERRORS:
                source = ""
            if (re.search(r"\bclass\s+" + re.escape(class_name) + r"\b", source)
                    and re.search(r"\bdef\s+" + re.escape(method_name) + r"\b", source)):
                return True
        return False

    def correction_limit(self, m):
        risk = (m.get("assessment") or {}).get("change_risk")
        limit = self.risk.get(risk, {}).get("verify_rounds_max")
        return limit if isinstance(limit, int) and limit > 0 else CORRECTION_DEFAULT

    def diagnostics(self, report):
        """The actionable lines of the first failing check: the failing case and its assertion or diagnostic, so
        a correction round can act on it instead of reading a bare traceback header."""
        for check in report.get("checks", []):
            if not check.get("passed"):
                lines = check.get("diagnostics") or ["no diagnostic"]
                return (check["name"] + ": " + " | ".join(lines[:3]))[:400]
        return "no diagnostic"

    @staticmethod
    def broken_guard(report):
        """Whether a failing check shows a guard whose own code is broken — a definition error — rather than a
        contract the change must meet. A definition error is the protection step's to fix; an assertion the
        implementer satisfies by changing production."""
        joined = " ".join(line for check in report.get("checks", [])
                          for line in (check.get("diagnostics") or []))
        return bool(re.search(r"\b(NameError|SyntaxError|IndentationError|ImportError)\b", joined))

    def verification_failures(self, out, records=None):
        """An explicit, actionable summary of what verify-done did not pass — each non-pass criterion with its
        own evidence — for the corrective round or the operator, never a fixed string."""
        parts = []
        integrity = out.get("integrity")
        if integrity and integrity != "sensors-intact":
            parts.append("test integrity is %s: do not edit the acceptance tests" % integrity)
        for c in out.get("criteria", []):
            if isinstance(c, dict) and c.get("verdict") != "pass":
                parts.append("%s %s: %s" % (c.get("id"), c.get("verdict"),
                                            " ".join(str(c.get("evidence") or "").split())[:500]))
        for c, record in contradicted_records(out, records):
            parts.append("%s %s contradicted by the executed criterion run: exit %s: %s"
                         % (c.get("id"), c.get("verdict"), record.get("exit"),
                            " ".join(str(record.get("command") or "no command").split())[:300]))
        return "verify-done failed: " + " | ".join(parts) if parts else "verify-done failed"

    def verification_unverifiable(self, out, records=None):
        """True when verify-done did not pass but nothing failed — only evidence was missing. The implementer
        cannot make that change, so it goes to a person instead of another corrective round."""
        criteria_ = [c for c in out.get("criteria", []) if isinstance(c, dict)]
        return (out.get("integrity") == "sensors-intact"
                and all(c.get("verdict") != "fail" for c in criteria_)
                and any(c.get("verdict") == "unverifiable" for c in criteria_)
                and not contradicted_records(out, records))

    # --- review and pull request ---------------------------------------------------------
    def prepare_review(self, task, m, tree):
        impl = m.setdefault("impl", {})
        base, head = impl.get("base"), self.git(tree, "rev-parse", "HEAD")
        # Keep only the diffstat in the record: the full diff is read live for review and would bloat the bead.
        # The stat is over the branch's own change, excluding any upstream main commits it integrated.
        impl["review"] = dict(base=base, head=head,
                              stat=self.git(tree, "diff", "--stat", self.diff_base(tree, base, head), head),
                              checks=impl.get("last_check"), verification=impl.get("verification"),
                              prediction=impl.get("prediction"), criteria=m.get("done_criteria", []))
        impl["pull_request"] = self.push_and_open(task, m, tree, head)

    def push_and_open(self, task, m, tree, head):
        branch = m["impl"]["branch"]
        # The worker runs in a user namespace where root-owned ssh_config.d fragments look mis-owned and
        # OpenSSH refuses them; -F /dev/null reads no user/system ssh_config and still uses the default key.
        # Publishing is always a plain fast-forward push (never --force or --force-with-lease): a remote
        # head that moved is refused so another actor's commits are never overwritten.
        # The refspec stays the branch name: that is the argv the initial open has always pushed.
        self.publish_branch(tree, branch, tracking=True, source=str(branch))
        info = dict(branch=branch, head=head, base=m["impl"]["base"], opened=False)
        remote, token = self.remote(), self.forge_token()
        if not (remote and token):
            info["note"] = "no forge token (operator.json forge_token_file or SOFA_FORGE_TOKEN)"
            return info
        api = forge.api_base(remote)
        headers = forge.headers(remote, token)
        number = url = None
        try:
            data, _ = local_json(api + "/pulls", headers,
                                 {"head": branch, "base": self.op.get("forge_base_branch", "main"),
                                  "title": task["title"], "body": self.review_body(task, m)}, 30)
            number, url = data.get("number"), data.get("html_url")
        except HTTPError as exc:
            raw = exc.read()
            body = raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
            existing = (self.find_pull_request(branch) or {}) if exc.code in (409, 422) else {}
            if existing.get("number"):  # a retry of a round that already opened the pull request
                number, url = existing.get("number"), existing.get("html_url")
                info["note"] = "pull request already open"
            else:
                # A misconfigured or under-scoped token must be visible, not a silently pushed branch.
                raise Refused("forge refused the pull request: HTTP %s %s" % (exc.code, body[:200])) from exc
        if not number:
            # `merge` refuses when the record claims an open pull request but names none, so a create that named
            # no number must never be recorded as opened. Adopt a forge pull request for the branch if one exists;
            # otherwise leave opened=False with a note, which parks the item for a person instead of holding it.
            existing = self.find_pull_request(branch) or {}
            number, url = existing.get("number"), existing.get("html_url") or url
        if number:
            info.update(opened=True, number=number, url=url)
        else:
            info["note"] = "the forge returned no pull-request number for branch " + branch
        return info

    def review_body(self, task, m):
        """A pull-request description a person can review without opening Store: the task, each criterion
        with the independent verdict and its evidence, the checks, and the change summary."""
        impl = m.get("impl", {})
        review = impl.get("review") or {}
        checks = (impl.get("last_check") or {}).get("checks") or []
        verification = impl.get("verification") or {}
        verdicts = {v.get("id"): v for v in verification.get("criteria", []) if isinstance(v, dict)}
        related = ", ".join(map(str, impl.get("related") or []))
        lines = ["## Task", "", f"**{task['title']}**", "", " ".join(task["description"].split()), "",
                 f"Work item `{task['id']}`" + (f"; related work: {related}" if related else "")]
        lines += ["", "## Done criteria and independent verdicts"]
        for c in m.get("done_criteria", []):
            v = verdicts.get(c.get("id")) or {}
            lines.append(f"- {VERDICT_MARK.get(v.get('verdict'), '❔ not checked')} **{c.get('id')}** — "
                         f"{c.get('check')} → {c.get('expected')}")
            if v.get("evidence"):
                lines += [f"  - {line}" for line in str(v["evidence"]).splitlines() if line.strip()]
        lines += ["", "## Checks on the candidate revision"]
        lines += [f"- {'✅' if c['exit'] == 0 and not c.get('diagnostics') else '❌'} {c['name']} (exit {c['exit']})"
                  for c in checks] or ["- (no check recorded)"]
        lines += ["", "## Independent review notes"]
        integrity = verification.get("integrity")
        lines.append(f"- Test integrity: {INTEGRITY.get(integrity, integrity or 'unknown')}")
        prediction = impl.get("prediction") or {}
        if prediction.get("probability") is not None:
            lines.append(f"- Predicted chance of passing review: {prediction['probability']}")
        handover = verification.get("handover") or {}
        if handover.get("next") and handover["next"] != "none":
            lines.append(f"- What review must still check: {handover['next']}")
        if review.get("stat"):
            lines += ["", "## Change", "```", review["stat"].strip(), "```"]
        return "\n".join(lines)

    def remote(self):
        return forge.remote(self.git, self.repo)

    # The forge caps a pull-request page at 50 regardless of the `limit` asked, so an old pull request for a
    # long-lived branch is not on page 1: walk the pages, or a 409 "already exists" is read as "none" and the
    # pull-request number is lost (sofa-e796460b's PR #80 sat on page 2 and merge held).
    PR_PAGE_LIMIT = 20

    def find_pull_request(self, branch):
        """The open pull request whose head is this branch, or None.

        Query open pull requests: a branch with an existing open PR is the only case push_and_open needs to
        adopt, and state=all becomes prohibitively slow on a forge with a long closed-PR history. Use the larger
        read timeout because the forge's PR listing is slow even when the page is small.
        """
        remote, token = self.remote(), self.forge_token()
        if not (remote and token and branch):
            return None
        api = forge.api_base(remote) + forge.pull_list_path(remote, "open")
        headers = forge.headers(remote, token)
        page_size = forge.pull_page_size(remote)
        for page in range(1, self.PR_PAGE_LIMIT + 1):
            data, _ = local_json(f"{api}&page={page}", headers, None, 60)
            rows = data if isinstance(data, list) else []
            for pr in rows:
                if (pr.get("head") or {}).get("ref") == branch:
                    return pr
            if len(rows) < page_size:
                break
        return None

    def forge_token(self):
        return forge.forge_token(self.op)

    def abandon_pull_request(self, task, m):
        """Close the task's pull request once; the marker makes a retry a no-op."""
        impl = m.get("impl")
        if not isinstance(impl, dict):
            impl = {}
        # The park drops the stale impl.pr_reconcile marker before any early return: an abandoned pull
        # request needs no reconciliation, and the promote pins read its absence after a park that had no
        # pull request at all.
        impl.pop("pr_reconcile", None)
        pr = impl.get("pull_request") or {}
        if pr.get("abandoned"):
            return
        number = pr.get("number")
        if not number:
            return
        remote, token = self.remote(), self.forge_token()
        if not (remote and token):
            return
        api = forge.api_base(remote)
        headers = forge.headers(remote, token)
        reason = str(m.get("park_reason") or ("Sofa abandoned this task: " + str(task.get("id") or "")))
        body = park_comment(reason)
        if pr.get("park_comment") != body and self.comment_park_reason(api, headers, number, body):
            pr["park_comment"] = body
        forge.local_json(api + "/pulls/%s" % number, headers, {"state": "closed"}, 30, method="PATCH")
        pr["abandoned"] = True

    def comment_park_reason(self, api, headers, number, body):
        """Post the park reason on the pull request; a refusal here never blocks the close.

        The first version of the park path propagated a refused comment POST before the close PATCH, so an
        abandoned pull request stayed open with no explanation even though the close would have succeeded, and
        an unescaped body rendered forge-note markup. The close is the authoritative state change, so every
        forge refusal here is logged and swallowed; the caller records the body it posted, so a later park of the same
        task does not repeat the comment.
        """
        try:
            forge.local_json(api + "/issues/%s/comments" % number, headers, {"body": body}, 30)
            return True
        except Refused as exc:
            # The module's own refusal channel: a forge that refuses the explanation is no reason to leave the
            # pull request open, so the refusal is recorded and the authoritative close below still runs.
            self.park_comment_failed(number, exc)
        except _READ_ERRORS as exc:
            # The transport channel: urllib's HTTPError is an OSError and an undecodable reply is the same class
            # of failure. Both caught forms are pinned - a caller catch outside Worker.git may name only Refused
            # or one of this module's error tuples (tests/sofa/test_implement_git_catch_pin.py), never raw OSError,
            # because a spelled OSError widens the git refusal catch that sensor keeps narrow.
            self.park_comment_failed(number, exc)
        return False

    def park_comment_failed(self, number, exc):
        """Record a refused park comment; a Worker built without a step log stays silent."""
        log = getattr(self, "log", None)
        if callable(log):
            log("implement.park_comment_failed", number=number, error=str(exc)[:200])

    def resume_pull_request(self, m):
        """Reopen an abandoned pull request and clear its marker, once."""
        pr = (m.get("impl") or {}).get("pull_request") or {}
        if not pr.get("abandoned"):
            return
        number = pr.get("number")
        if not number:
            pr.pop("abandoned", None)
            return
        remote, token = self.remote(), self.forge_token()
        if not (remote and token):
            # Keep the marker: clearing it would report the pull request as live while it is still closed.
            return
        api = forge.api_base(remote)
        forge.reopen(api, token, number)
        pr.pop("abandoned", None)

    def reproduce(self, task):
        """Reproduce one defect in a per-issue worktree: the model writes the minimal failing test, the runner
        runs the project checks on it, and that executed result — not a model claim — is the reproduction verdict.
        A test the runner cannot collect, or one that passes, is never silently accepted: it gets a corrective
        round and, if still untrustworthy, parks for inspection instead of closing the defect as unreproducible."""
        m = task["metadata"]["sofa"]
        need(m.get("next_step") == "reproduce", "not a reproduce cursor")
        tree = self.ensure_worktree(task, m)
        impl = m.setdefault("impl", {})
        baseline = self.run_checks(tree)
        impl["last_check"] = baseline
        if not baseline["passed"]:
            m["park_reason"] = "baseline checks failed: " + self.diagnostics(baseline)
            return self.project_reproduce(task, m, None)
        before_cases = set(self.test_inventory(tree))
        output, run = self.model_turn(task, "reproduce", self.context(task, m, "reproduce", tree),
                                      process="internal-defect")
        decision = str(output.get("decision") or "reproduced").strip().lower().replace("_", "-")
        if decision in ("not-reproduced", "not reproduced"):
            allowed = (self.p.get("steps", {}).get("reproduce", {}).get("not_reproduced_kinds")
                       or ["missing-information", "environment-mismatch", "not-in-current-build"])
            kind = str(output.get("not_reproduced_kind") or "").strip().lower().replace("_", "-")
            need(kind in allowed, "invalid not_reproduced_kind: " + repr(kind))
            detail = output.get("observed") or output.get("scenario") or "not reproduced"
            m["reproduction"] = dict(
                status="not-reproduced", kind=kind, reason=kind + ": " + detail, test_ref=None,
                observation=detail, scenario=output.get("scenario"), expected=output.get("expected"),
                observed=output.get("observed"), diagnostic_gaps=output.get("diagnostic_gaps") or [],
                environment_facts=output.get("environment_facts"),
                questions=output.get("questions_for_reporter"),
                external_info_needed=output.get("external_info_needed"),
                attempts=impl.get("reproduce_attempts", 0))
            self.log("implement.reproduce", issue=task["id"], status="not-reproduced", kind=kind,
                     detail=detail, attempts=m["reproduction"]["attempts"])
            self.finalize(run, output)
            return self.project_reproduce(task, m, "unreproducible-defects")
        edits = output.get("edits") or []
        need(edits, "reproduce returned no test")
        before = self.git(tree, "rev-parse", "HEAD")
        try:
            self.write(tree, edits)
        except Refused as exc:
            return self.reproduce_problem(task, m, tree, before, run, output,
                                          "the proposed test edit did not apply: " + str(exc))
        self.commit(tree, self.commit_subject(task, m, protect=True), self.commit_body(task, m, protect=True),
                    paths=[e.get("path") for e in edits])
        new_cases = sorted(set(self.test_inventory(tree)) - before_cases)
        after = self.run_checks(tree)
        impl["last_check"] = after
        verdict, detail = reproduction_verdict(new_cases, after, [e.get("path") for e in edits])
        if verdict in ("uncollected", "wrong-failure"):
            return self.reproduce_problem(task, m, tree, before, run, output,
                                          detail + "; " + self.diagnostics(after))
        if verdict == "green" and not impl.get("reproduce_attempts"):
            # The test ran and stayed green on the first try: the defect may still be real but this test does
            # not exercise it. One informed retry is worth the turn; a repeated pass is a genuine "not reproduced".
            return self.reproduce_problem(task, m, tree, before, run, output,
                                          "the new test passes on the unchanged tree, so it does not exercise "
                                          "the reported behavior; read the report and the supplied sources, and "
                                          "make the test fail for the reported symptom. If the symptom is "
                                          "genuinely gone from this revision, record that in `observed` "
                                          "instead of fabricating a failure")
        reproduced = verdict == "reproduced"
        m["reproduction"] = dict(
            status="reproduced" if reproduced else "not-reproduced",
            reason="" if reproduced else ("the new test passes on the current revision"
                                          if verdict == "green" else detail),
            test_ref=edits[0].get("path"), observation=detail,
            scenario=output.get("scenario"), expected=output.get("expected"), observed=output.get("observed"),
            diagnostic_gaps=output.get("diagnostic_gaps") or [],
            attempts=impl.get("reproduce_attempts", 0))
        self.log("implement.reproduce", issue=task["id"], status=m["reproduction"]["status"],
                 detail=detail, attempts=m["reproduction"]["attempts"])
        self.finalize(run, output)
        return self.project_reproduce(task, m, "internal-defects" if reproduced else "unreproducible-defects")

    def reproduce_problem(self, task, m, tree, before, run, output, reason):
        """A reproduction attempt whose test cannot be trusted: discard it, record why, and ask for another
        attempt (bounded). After the cap the item parks for a person — closing it as unreproducible on a test
        the runner never executed would be a false verdict."""
        self.git(tree, "reset", "--hard", before)
        impl = m.setdefault("impl", {})
        attempts = impl.get("reproduce_attempts", 0) + 1
        impl["reproduce_attempts"], impl["last_correction"] = attempts, reason[:1500]
        self.log("implement.reproduce_attempt_failed", issue=task["id"], attempt=attempts, reason=reason)
        self.finalize(run, output)
        if attempts >= REPRODUCE_ATTEMPTS:
            m["park_reason"] = ("reproduction produced no trustworthy failing test after %d attempts: %s"
                                % (attempts, reason))
            return self.project_reproduce(task, m, None)
        return self.project_reproduce(task, m, "reproduce")

    def project_reproduce(self, task, m, nxt):
        """Hand the reproduced defect to the defect planning graph, an unreproducible one to its queue with
        follow-up diagnostics, or another attempt back to the reproduce step."""
        remove = set(cursor_labels(task))
        if nxt is None:
            m["next_step"] = "parked"
            add = {"sofa:q-failed-work"}
        elif nxt == "reproduce":
            m["next_step"] = "reproduce"
            add = {"sofa:q-internal-defects", "sofa:next-reproduce"}
        elif nxt == "unreproducible-defects":
            m["next_step"] = "diagnostic-coverage"
            add = {"sofa:q-unreproducible-defects", "sofa:next-diagnostic-coverage"}
        else:
            m["next_step"] = "bisect-blame"
            add = {"sofa:q-internal-defects", "sofa:next-bisect-blame"}
        task["metadata"]["sofa"] = m
        self.store.update(task["id"], metadata=self.store_metadata(task, m), add=sorted(add - remove),
                          remove=sorted(remove - add), set={"assignee": None, "status": "open"},
                          guard={"assignee": ACTOR, "status": "in_progress"})
        return m["next_step"]

    def store_metadata(self, task, m):
        """Build the metadata patch for Store.update, nulling impl subkeys removed from the in-memory tree.

        The patch is computed against the stored impl so removed review findings/open entries/responses are
        actually deleted by the RFC merge instead of lingering as stale open work.
        """
        new_impl = m.get("impl")
        if not isinstance(new_impl, dict):
            return task["metadata"]
        try:
            old = ((self.store.issue(task["id"]).get("metadata") or {}).get("sofa") or {}).get("impl")
        except Exception:
            old = None
        if not isinstance(old, dict):
            return task["metadata"]
        cleaned = merge_patch_removed(old, new_impl)
        if cleaned is new_impl:
            return task["metadata"]
        metadata = dict(task["metadata"])
        metadata["sofa"] = {**m, "impl": cleaned}
        return metadata

    # --- projection ----------------------------------------------------------------------
    def project(self, task, m, nxt, *, parked=False):
        remove = set(cursor_labels(task))
        if parked or nxt is None:
            m["next_step"] = "parked"
            add = {"sofa:q-failed-work"}
            self.abandon_pull_request(task, m)
        elif nxt == "human-gate":
            m["next_step"] = "human-gate"
            add = {"sofa:waiting"}
        elif nxt == "worktree":
            m["next_step"] = "worktree"
            add = {"sofa:q-" + QUEUE}
        elif nxt == OUT_QUEUE:
            if m.get("impl", {}).get("polish"):
                # A polish rework fixes minor findings and merges without another review.
                m["next_step"] = "merge"
                add = {"sofa:q-pull-request", "sofa:next-merge"}
            else:
                # Every review pass begins with the risk audit; it validates actual risk and selects the
                # sufficient perspective subset before adversarial-review fans out.
                m["next_step"] = "risk-audit"
                add = {"sofa:q-pull-request", "sofa:next-risk-audit"}
        else:
            m["next_step"] = nxt
            add = {"sofa:q-" + QUEUE, "sofa:next-" + nxt}
        task["metadata"]["sofa"] = m
        self.log("implement.advanced", issue=task["id"], next=m["next_step"], labels=sorted(add))
        self.store.update(task["id"], metadata=self.store_metadata(task, m), add=sorted(add - remove),
                          remove=sorted(remove - add), set={"assignee": None, "status": "open"},
                          guard={"assignee": ACTOR, "status": "in_progress"})
        return m["next_step"]


def plan(repo, private, log, path, process, step):
    """Entry point for one controller-claimed implementation step (see project_planner.plan)."""
    from .project_planner import bindings, declared_profile
    need(process in PROCESSES, "unsupported implementation process: " + process)
    if process == "implement":
        need(step in CURSORS, "unknown implementation step: " + step)
    elif process == "internal-defect":
        need(step == "reproduce", "unknown defect step: " + step)
    else:
        need(step in VALIDATE_STEPS, "unknown validation step: " + step)
    cfg, template, _ = load_workflow(repo)
    op, p, files, versions, stamp = bindings(repo, cfg, template)[:5]
    # Checked before the stamp, and before any store or model work: a stale descriptor must be diagnosable by
    # name, not by the KeyError a later lookup would raise (dc-5/dc-6).
    declared_profile(profile_name(template))
    if stamp != os.environ["SOFA_CONFIG_PIN"]:
        raise Refused("project settings changed; drain and relaunch")
    iid = os.environ["SOFA_ISSUE_ID"]
    ledger = Ledger(ledger_path(repo))
    with serving(repo, os.environ) as store:
        task = store.issue(iid)
        m = task["metadata"]["sofa"]
        need(task["status"] == "in_progress" and task.get("assignee") == ACTOR and m.get("next_step") == step,
             "lost implementation claim")
        if process == "implement":
            Worker(repo, private, store, ledger, op, p, files, versions, stamp, path, log).advance(task)
        elif process == "internal-defect":
            Worker(repo, private, store, ledger, op, p, files, versions, stamp, path, log).reproduce(task)
        else:
            from .promote import Promoter
            Promoter(repo, private, store, ledger, op, p, files, versions, stamp, path, log).validate(task)
