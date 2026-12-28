"""One explicit, revision-pinned implementation/review transition in a private Chufu experiment."""

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple

from .review import finding_signature
from .candidate_checks import (REF, check_evidence, checks_pass, clean, git, inventory_evidence,
                               proof_evidence, run_checks, workspace)
from .decisions import offers, open_decision, validate_task
from .diff import DIFF_CHAR_LIMIT, DIFF_CONTEXT_LINES, render_diff
from .gateway import bridge
from diwan import CorrectionLimit, PROJECT_ACTOR, Refused, encode
from .model_values import canonicalize_step_output
from .planning import criteria, cursor_labels, edges, need, persist, seq, text
from .sandbox import CAPACITY_PROBE


EDIT = ("edits is an array of {path,old,new}: to change a file that already exists, give a non-empty old that "
        "matches that file exactly once; use an empty old only to create a file that does not yet exist.")
_DELIVERY_CONTRACT_TEXT = {
    "related-tasks": "Return related (task IDs from supplied relationships) and evidence.",
    "risk-audit": "Audit the actual revision-bound change against the classified risk and select the review "
                  "perspective subset that suffices to approve it. Return change_risk (low/medium/high/extreme; "
                  "never below the classified change_risk), perspectives (nonempty unique subset of the allowed "
                  "perspectives for the actual risk, always including review-behavior and review-test-evidence), "
                  "reviewers (positive integer within the risk and severity reviewer cap), rationale and "
                  "evidence naming what you inspected. Do not issue a merge verdict.",
    "reproduce": "Return decision reproduced or not-reproduced, scenario, expected, observed, and diagnostic_gaps "
                 "(array of text). For reproduced return edits: the minimal test that reproduces the defect, as "
                 "{path,old,new} (empty old creates a new test file); the runner runs the project checks on your "
                 "test: a test that does not fail is not a reproduction. For not-reproduced return edits: [] and "
                 "not_reproduced_kind: missing-information, environment-mismatch or not-in-current-build, naming "
                 "the missing evidence, environment fact or revision fact that prevented reproduction. " + EDIT,
    "protect-tests": "Return verdict protected, protected-after-additions or unprotected-with-reasons; "
                     "for unprotected-with-reasons also return a nonempty top-level evidence string naming "
                     "the missing guard and what is missing at each unguardable touchpoint (evidence only "
                     "inside guards or unguardable entries does not satisfy this); "
                     "guards: one {criterion,path,case,wrong_change,evidence} per criterion, plus an optional "
                     "mutation {path,old,new}. case is a registered unit test name from the supplied inventory, "
                     "or one your edits add; path names the test file and wrong_change states the plausible "
                     "wrong implementation behavior the guard catches. The runner proves each guard "
                     "deterministically by running its case at head and against the implementation reverted "
                     "(differential proof); an optional exact {path,old,new} mutation is only a fast path, and "
                     "a stale preimage falls back to the differential proof instead of a correction. The "
                     "permitted set is the task's declared touchpoints under tests/ plus the new-test allowance; every "
                     "edit must stay under tests/ and no edit to src/, config/ or any other production path is "
                     "permitted even when that path is declared or listed in scope_expansion (production changes "
                     "belong to implement). If the "
                     "inventory already holds a case for the criterion, return protected and reference that "
                     "case instead of adding a duplicate. Editing an existing protected test or pin is allowed "
                     "only when declared in scope_expansion ([{path, reason}]) and explained, and must never "
                     "weaken or delete an assertion. " + EDIT,
    "implement": "Implement the linked criteria in the permitted files. Return edits when changes are needed. "
                 "Edits may be empty or omitted when the reply carries per-criterion acknowledgement with "
                 "head evidence (path plus symbol or content excerpt, or file:line as a hint) that head "
                 "already satisfies the linked criteria; do not invent edits to fill the response. Declare "
                 "any needed path outside the permitted files in scope_expansion: an array of {path, reason} "
                 "objects. Line numbers in inputs are hints only; locate code by path, symbol or content. "
                 + EDIT,
    "referee": "Adjudicate the supplied failure or exception request. Return decision allow_exception, retry or "
               "park; root_cause (concise diagnosis with evidence); allowed_paths (array of repo-relative files, "
               "directories or globs needed for a visible, justified exception, empty otherwise); instruction "
               "(one actionable sentence); optional criteria (a replacement array preserving intent and assertion "
               "strength when a criterion binding is malformed); and when decision is park, operator_gate "
               "({problem, decision, consequences, options, alternatives}) written for a person: problem explains "
               "the situation and why automation is blocked, decision states the exact choice or input needed, "
               "consequences explains what follows from approval, denial and each tradeoff, options is a "
               "nonempty array of {label, answer, consequence} choices when the decision is multiple-choice "
               "(otherwise []), and alternatives explains why no fixed options exist or what alternatives were "
               "considered. Never grant unrelated paths and never weaken a regression guard merely to make "
               "verification pass.",
    "merge-conflict": "The runner integrated main into this branch and hit a conflict. You receive the three-way "
                      "diffs, exact line-numbered source windows from both ours and theirs around each hunk, and "
                      "previous attempts. Return outcome resolved, rework or unresolvable, edits, and reason. "
                      "resolved means the resolution is correct and complete, so the merge goes to review; edits "
                      "may replace a hunk, a whole conflicting method, or the complete ours file when a file is "
                      "shown complete. rework asks for implementation changes first. unresolvable preserves the "
                      "branch and retries within the conflict round cap without charging implementation "
                      "corrections. " + EDIT,
    "verify-done": "Return integrity sensors-intact or sensors-touched and criteria: one "
                   "{id,verdict:pass|fail|unverifiable,evidence} per supplied criterion. The runner computes the "
                   "integrity verdict from the implement diff, so report sensors-intact unless an existing "
                   "acceptance test was edited or deleted; scope is judged by the review, not here. Judge every "
                   "verdict against the executed criterion records: a pass contradicting an executed nonzero exit is "
                   "refused, never a pass, and a pass contradicted by its executed record never stands; beside the "
                   "executed-record-is-not-unverifiable rule, an executed record also refutes an unverifiable verdict.",
    "verify-quality": "Return probability (0 to 1 or null), and checklist mapping each assigned item to evidence. "
                      "Prediction only; do not issue LGTM.",
    "adversarial-review": "Review only your assigned perspective. Return verdict LGTM, reject or blocked, "
                          "change_risk (low, medium, high or extreme), evidence and findings: records with cause,attribution,location,scenario,expected,observed,"
                          "evidence,impact,likelihood,evidence-strength,source-trust,severity,disposition,status,owner,fix. "
                          "Every finding must be one of two actionable things, never a bare observation: a "
                          "defect in THIS change (attribution introduced or newly-exposed) that must be fixed "
                          "here; or a problem in pre-existing code this change did "
                          "not cause (attribution pre-existing-unrelated) that is filed as its own work item "
                          "and is never part of this pull request. A finding you cannot state as a fix or as a "
                          "new item does not belong in the report. The open findings decide your verdict: reject "
                          "only when at least one open in-scope finding has severity major, critical or unknown "
                          "(rate an unexecuted new path major or unknown when it must block); return LGTM when "
                          "nothing is open or only minor/trivial findings remain - the runner routes those to a "
                          "bounded polish pass and merge without another review; return blocked only when required "
                          "evidence or a perspective could not run. Never return reject for minor/trivial-only or "
                          "already-addressed findings. When implementer_responses is supplied, verify each prior "
                          "finding against head and the response: mark it addressed or follow-up when the demanded "
                          "change is present in head or it needs no implementer action (for example a runner-executed "
                          "measurement or a separate work item). Set each finding's status: open when the "
                          "implementer must still act on it; addressed when it is already fixed in head, no "
                          "longer applies, or needs no further action; follow-up when it is filed as its own "
                          "item. Only open findings force a rework, so an addressed or follow-up finding must "
                          "not be left open. When the input carries the previous round's findings, match each "
                          "one you still see to its original signature and report it under that same signature "
                          "— never a rephrased new one — with its current status (open or addressed), noting in "
                          "observed/evidence what changed. Copy the `cause` from previous_findings and re-state "
                          "under that same cause: the cause is the reviewer-declared stable token for the "
                          "problem, not the wording of a scenario, so a new cause is only for a problem the "
                          "previous round did not report, and call that out as divergence. When that previous "
                          "finding carries no `cause` (a round stored before this field existed), re-state it "
                          "without a cause so the signature falls back to attribution, location and scenario "
                          "and reproduces the stored signature. When the change you demand is a guard, "
                  "state it machine-readably: `demands_guard` names the guard case or criterion, and "
                  "`guard` (or `mutation`) carries the exact {path, old, new} edit, so a demanded guard "
                  "already live at head marks the finding addressed instead of costing another round.",
}


class StepSpec(NamedTuple):
    """One workflow step: prompt contract, process graph, successor and advance action."""

    contract: str
    process: str
    successor: str
    action: str = ""


# One ordered vocabulary for delivery. Contract steps carry prose; internal steps carry
# the successor the coordinator advances to. _advance, freeze_delivery and
# DELIVERY_CONTRACTS read this table, so consumers never copy names or the process mapping.
DELIVERY_STEPS = {
    "related-tasks": StepSpec(_DELIVERY_CONTRACT_TEXT["related-tasks"], "implement", "protect-tests", "related"),
    "risk-audit": StepSpec(_DELIVERY_CONTRACT_TEXT["risk-audit"], "validate-and-merge", ""),
    "reproduce": StepSpec(_DELIVERY_CONTRACT_TEXT["reproduce"], "internal-defect", ""),
    "protect-tests": StepSpec(_DELIVERY_CONTRACT_TEXT["protect-tests"], "implement", "implement", "protect"),
    "implement": StepSpec(_DELIVERY_CONTRACT_TEXT["implement"], "implement", "check-build", "implement"),
    "referee": StepSpec(_DELIVERY_CONTRACT_TEXT["referee"], "implement", ""),
    "merge-conflict": StepSpec(_DELIVERY_CONTRACT_TEXT["merge-conflict"], "validate-and-merge", ""),
    "verify-done": StepSpec(_DELIVERY_CONTRACT_TEXT["verify-done"], "implement", "verify-quality", "done"),
    "verify-quality": StepSpec(_DELIVERY_CONTRACT_TEXT["verify-quality"], "implement", "review-prepare",
                              "quality"),
    "adversarial-review": StepSpec(_DELIVERY_CONTRACT_TEXT["adversarial-review"], "validate-and-merge", "merge",
                                   "review"),
    "check-build": StepSpec("", "implement", "verify-done", "check"),
    "review-prepare": StepSpec("", "implement", "adversarial-review", "prepare"),
    "merge": StepSpec("", "validate-and-merge", "closed-successful", "merge"),
    "closed-successful": StepSpec("", "implement", "", "closed"),
}
DELIVERY_CONTRACTS = {step: spec.contract for step, spec in DELIVERY_STEPS.items() if spec.contract}


def _step_for_action(action: str) -> str:
    """The DELIVERY_STEPS name carrying ``action``; lookups follow a table rename."""
    for step, spec in DELIVERY_STEPS.items():
        if spec.action == action:
            return step
    raise ValueError("unknown delivery action: " + str(action))


# The two questions delivery may hand to a person. Both are unsettleable by a sensor: a blocked
# review has no evidence left to manufacture, and a merge approval is an owner decision. Routing an
# agent-settleable question through gate() would park the item behind a person for nothing.
PERSON_ONLY_GATES = frozenset({"adversarial-review", "merge"})
PERSON_ONLY_PREFIX = "Only a person can decide: "


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def freeze_delivery(settings, capacity, *, owner, local_models=()):
    """Additional operator-owned local deployments, never hosted aliases or paid fallback."""
    from .runner import freeze
    bundles = {}
    for step, spec in DELIVERY_STEPS.items():
        if not spec.contract:
            continue
        b = freeze(settings, capacity, process=spec.process, step=step,
                   gate_owner=text(owner, "decision owner"))
        local, = [r for r in b["routes"] if r["provider"] == "strata"]
        b["routes"] = [local] + [{**local, "model": text(m, "local model"), "version": m}
                                 for m in local_models if m != local["model"]]
        bundles[step] = b
    return bundles


def files_at(tree, revision):
    result = {}
    for entry in git(tree, "ls-tree", "-rz", revision).split("\0"):
        if entry:
            info, path = entry.split("\t", 1)
            mode, _, blob = info.split()
            result[path] = [mode, blob]
    return result


def render_diff_or_empty(tree, base, head, *, note=None):
    """The numbered diff a transition context carries, or "" when the range cannot be rendered.

    A fixture tree, an unknown revision or a lost worktree link must not abort a step: base and head still name
    the range, and an empty diff reads as missing evidence instead of crashing the transition. ``note`` receives
    the exception so the caller keeps the failure visible - a silent empty string cannot be told apart from a
    range that carries no changes.
    """
    try:
        return render_diff(tree, base, head, context=DIFF_CONTEXT_LINES, limit=DIFF_CHAR_LIMIT)
    except Exception as exc:
        if note is not None:
            note(exc)
        return ""


SOURCE_CHAR_LIMIT = 200_000


def _cat_file_argv(tree, *args: str) -> list[str]:
    """Single home for the git cat-file recipe; callers never hand-build it."""
    return ["git", "-C", str(tree), "cat-file", *args]


def blob_text(tree, sha) -> str:
    """Blob contents at a pinned revision as text; decode is decided here once."""
    return subprocess.check_output(_cat_file_argv(tree, "blob", sha)).decode()


def source_bodies(tree, revision, paths, *, limit=SOURCE_CHAR_LIMIT):
    """Pinned-revision bodies for the review packet, never a worktree read.

    The reviewer must see the base text of every diff-touched source. Bodies come from
    ``files_at`` plus a blob lookup at that revision, so a stale checkout cannot supply them.
    Paths absent from the revision, non-text modes and bodies over ``limit`` characters are
    skipped, never truncated: a missing key is visible to the reader, a clipped body is not.
    """
    files = files_at(tree, revision)
    bodies: dict[str, str] = {}
    for path in sorted(set(paths)):
        entry = files.get(path)
        if entry is None or entry[0] not in ("100644", "100755"):
            continue
        body = blob_text(tree, entry[1])
        if len(body) <= limit:
            bodies[path] = body
    return bodies


def checked_path(path):
    text(path, "workspace-relative path")
    parts = PurePosixPath(path).parts
    need(parts and PurePosixPath(path).as_posix() == path and not PurePosixPath(path).is_absolute()
         and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]*", p) and p not in ("build", "build.log")
                 for p in parts), "unsafe edit path: " + path)
    return path


def checked_scope_path(path):
    """A repo-relative scope pattern (concrete path, directory or glob) for a visible scope expansion."""
    text(path, "scope path")
    parts = PurePosixPath(path).parts
    need(parts and PurePosixPath(path).as_posix() == path and not PurePosixPath(path).is_absolute()
         and all(p not in (".", "..", ".git", "build", "build.log")
                 and re.fullmatch(r"[A-Za-z0-9_.*?\[\] -]+", p) for p in parts),
         "unsafe scope path: " + path)
    return path


def _glob_pattern(pattern):
    return any(ch in str(pattern) for ch in "*?[")


def path_in_scope(path, scope):
    """Whether an edit path matches a declared touchpoint/expansion (exact, directory or glob)."""
    normalized = touchpoint_path(path)
    for entry in scope or ():
        base = touchpoint_path(str(entry)).rstrip("/")
        if not base or base == ".":
            continue
        if normalized == base or normalized.startswith(base + "/"):
            return True
        if _glob_pattern(base) and fnmatch.fnmatchcase(normalized, base):
            return True
    return False


_NOT_NEEDED = frozenset({"none", "not needed", "not-needed", "n/a", "no edits needed"})


def optional_edits(output):
    """The reply's edit list, accepting an omitted field or an explicit "not needed" statement as empty."""
    raw = (output or {}).get("edits")
    if raw is None or (isinstance(raw, str) and raw.strip().lower() in _NOT_NEEDED):
        return []
    return raw


def touchpoint_path(raw):
    """The file a touchpoint names before any ``:line``/``:symbol`` or trailing ``(annotation)`` suffix."""
    value = re.split(r"\s+\(", str(raw).strip(), maxsplit=1)[0]
    return value.split(":", 1)[0].removeprefix("./").rstrip("/")


def criterion_artifact_gaps(defined, blobs, cases):
    """Criterion artifacts that name no file in the tree or collected case set, with criterion id and path.

    An artifact naming a module or case absent from the candidate tree, or absent from the inventory that
    protect-tests received, would send verification after a check that cannot run. Non-path artifact prose
    (no slash or a space) names no file, so it is left alone. Returns one report per criterion, naming both
    the criterion id and the path, so a correction can address either.
    """
    case_files = {c[1] for c in (cases or ())}
    case_names = {c[0] for c in (cases or ())}
    reported: list[str] = []
    for cid in sorted(defined, key=str):
        artifact = defined[cid].get("artifact")
        if not isinstance(artifact, str) or not artifact.strip():
            continue
        path = touchpoint_path(artifact)
        if not path or "/" not in path or " " in path:
            continue
        if path not in blobs:
            reported.append("%s: %s absent from tree" % (cid, path))
            continue
        # A ``:Case.test_case`` suffix names a case inside the module: the file presence alone must not
        # silence a criterion bound to a case the inventory never collected. A bare module path (no
        # suffix, or only a ``:line`` hint) is satisfied by the file being in the collected file set.
        suffix = artifact.split(":", 1)[1] if ":" in artifact else ""
        case = suffix if re.fullmatch(r"[A-Za-z_]\w*(?:\.\w+)+", suffix) else ""
        if case and case not in case_names:
            reported.append("%s: %s absent from inventory" % (cid, path))
        elif path not in case_files:
            reported.append("%s: %s absent from inventory" % (cid, path))
    return reported


def parse_scope_expansion(output):
    """Validate an explicit touchpoint expansion: ``scope_expansion: [{path, reason}, ...]``."""
    raw = (output or {}).get("scope_expansion")
    if raw is None or (isinstance(raw, str) and raw.strip().lower() in _NOT_NEEDED):
        return []
    need(isinstance(raw, list), "scope_expansion must be an array of {path, reason} objects")
    entries, seen = [], set()
    for entry in raw:
        need(isinstance(entry, dict), "each scope_expansion entry must be an object with path and reason")
        raw_path, reason = entry.get("path"), entry.get("reason")
        need(isinstance(raw_path, str) and raw_path.strip(), "each scope_expansion entry needs a nonempty path")
        need(isinstance(reason, str) and reason.strip(), "each scope_expansion entry needs a nonempty reason")
        path = checked_scope_path(touchpoint_path(raw_path.strip()))
        if path not in seen:
            entries.append({"path": path, "reason": reason.strip()})
            seen.add(path)
    return entries


def apply_scope_expansion(task, m, d, expansions, step):
    """Record documented touchpoint expansions on the task and refresh the delivery input digest."""
    if not expansions:
        return []
    impl = m.setdefault("impl", {})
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
                        "head": d.get("head"), "at": task.get("updated")})
    m["touchpoints"] = touchpoints
    impl["scope_expansions"] = records
    if "inputs" in d:
        d["inputs"] = digest([m["done_criteria"], m["assessment"], m["parent"], m["touchpoints"]])
    return added


def acknowledgement(output, defined, line_count):
    """Validate the acknowledgement that licenses an empty implement reply.

    An empty edit list claims head already satisfies every linked criterion, and the claim is only as
    good as the citation behind it: one entry per criterion, each naming an existing path in head,
    optionally with a ``:line`` hint. Parallel changes move line numbers, so the line hint is never
    required to be in range; the path must resolve. A missing, extra or unresolvable citation refuses
    here, so an unverified no-op cannot travel to the checks as though work had landed.
    """
    rows = seq(output.get("acknowledgement") or [], "per-criterion acknowledgement", empty=True)
    need(len(rows) == len(defined) and {r.get("id") for r in rows} == set(defined),
         "empty edits need exactly one acknowledgement per linked criterion")
    cited: dict[str, str] = {}
    for r in rows:
        where = text(r.get("evidence"), "acknowledgement evidence").strip()
        match = re.fullmatch(r"(.+?)(?::(\d+))?", where)
        path = match.group(1) if match else ""
        need(bool(path) and (line_count(path) or 0) > 0,
             "acknowledgement cites no existing file in head: " + where)
        cited[r["id"]] = where
    return cited


def commit_edits(tree, head, edits, scope, *, guards=False, expanded=()):
    """Build an isolated Git index. Invalid model output cannot partially edit a worktree."""
    clean(tree, head)
    current = files_at(tree, head)
    edits = seq(edits, "edits", empty=guards)
    if not edits:
        return head
    updates = {}
    for e in edits:
        path = checked_path(e["path"])
        old, new = e["old"], e["new"]
        need(path not in updates and isinstance(old, str) and isinstance(new, str) and old != new
             and (path_in_scope(path, scope) or path.startswith("test/")),
             "edit outside scope or duplicate: " + path)
        need(not guards or ((path not in current and path.startswith("test/"))
                            or (path_in_scope(path, expanded) and path.startswith("test/"))),
             "protection may only add new tests unless scope_expansion documents the existing test: " + path)
        if path in current:
            mode, blob = current[path]
            need(mode in ("100644", "100755") and old, "not an editable text blob: " + path)
            data = blob_text(tree, blob)
            need(data.count(old) == 1, "edit preimage is missing or ambiguous: " + path)
            content = data.replace(old, new, 1)
        else:
            need(not old and not any(str(p) in current for p in PurePosixPath(path).parents),
                 "new file has an invalid preimage or ancestor")
            mode, content = "100644", new
        need(not re.search(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-or-v1-|gh[pousr]_)[A-Za-z0-9]{16,}",
                           new), "possible secret in model edit")
        updates[path] = mode, git(tree, "hash-object", "-w", "--stdin", data=content.encode())
    import tempfile
    with tempfile.TemporaryDirectory(dir=tree.parent) as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        def index(*args):
            return subprocess.check_output(["git", "-C", tree, *args], env=env, text=True).strip()
        index("read-tree", head)
        for path, (mode, blob) in updates.items():
            index("update-index", "--add", "--cacheinfo", mode, blob, path)
        snapshot = index("write-tree")
    rev = git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost", "commit-tree", snapshot,
              "-p", head, "-m", "Protect acceptance sensors" if guards else "Implement linked criteria")
    from .recovery import current_operation
    if op := current_operation.get():
        rev = op.edit(tree, head, rev, digest(edits))
    git(tree, "checkout", "--quiet", "--detach", rev)
    return rev


def builtin_sensor(path):
    return (path.startswith("test/") or path.endswith((".sh", ".cmake", "CMakeLists.txt", "Suppressions"))
            or path in (".clang-tidy", "CMakePresets.json"))


def parse_verification(output, records=None):
    """One reading of a verify-done reply: its integrity label and normalized criterion rows.

    The gate, the failure lister and the unverifiable check consume this function, so how a criterion row
    is understood — its id, verdict, whitespace-collapsed evidence and whether an executed record with a
    nonzero exit contradicts it — is decided in one place instead of three traversals.
    """
    integrity = output.get("integrity")
    record_map = records if isinstance(records, dict) else {}
    raw_criteria = output.get("criteria")
    listed = [] if raw_criteria is None else seq(raw_criteria, "criterion verdicts", empty=True)
    rows = []
    for row in listed:
        if not isinstance(row, dict):
            continue
        cid = row.get("id")
        rec = record_map.get(cid) if isinstance(cid, str) else {}
        if not isinstance(rec, Mapping):
            rec = {}
        raw_evidence = row.get("evidence")
        evidence = " ".join(raw_evidence.split()) if isinstance(raw_evidence, str) else raw_evidence
        rows.append({
            "id": cid,
            "verdict": row.get("verdict"),
            "evidence": evidence,
            "contradicted": rec.get("status") == "executed" and rec.get("exit") not in (0, None),
            "record": rec,
        })
    return integrity, rows


def check_verification(output, defined, records=None, *, executions=None):
    """Gate the verify-done reply, cross-checked against the criterion records the runner executed.

    ``executions`` (keyword-only) maps a criterion id to ``{id, status, exit}`` for what the runner executed;
    ``records`` is the same map at the third positional slot the stored check-build callers already use, so an
    existing three-argument call keeps working and either caller can pass the run behind the verdict.
    ``None`` means the caller holds no run records at all. A ``pass`` on an ``executable`` criterion then needs a
    record with ``status == "executed"`` and ``exit == 0``: a missing mapping, a missing record and a ``not-run``
    record are all refused, so a folded verdict cannot stand in for a run nobody made. The positional ``records``
    slot keeps its contradiction check; only a definition that is a bare id set cannot express a kind, so that
    shape keeps the shape-only check. The strict execution requirement is carried by the keyword ``executions``
    (or by a call that supplied no record at all), so an older positional caller still sees a contradiction as
    ``False`` instead of a raised refusal.
    """
    # Read the two load-bearing fields defensively: a reply that dropped one is a clean refusal here, not a
    # KeyError, if it ever reaches this projection without being re-asked first.
    need(output.get("integrity") in ("sensors-intact", "sensors-touched", "out-of-scope"), "unknown test integrity")
    legacy = not isinstance(defined, dict)
    supplied = executions if isinstance(executions, dict) else (records if isinstance(records, dict) else {})
    # The keyword ``executions`` map is the runner's own run: a pass needs an executed zero exit, so a missing,
    # not-run or nonzero record is refused by name. The positional ``records`` slot keeps its contradiction check
    # and returns False instead of raising, which is what its stored callers and pins expect.
    required = executions if isinstance(executions, dict) else ({} if records is None else None)
    strict = not legacy and required is not None
    integrity, rows = parse_verification(output, supplied)
    listed = seq(output.get("criteria"), "criterion verdicts")
    ids = [r["id"] for r in rows]
    need(len(rows) == len(listed) == len(defined) and all(isinstance(i, str) for i in ids)
         and set(ids) == set(defined), "missing or duplicated criterion")
    for r in rows:
        need(r["verdict"] in ("pass", "fail", "unverifiable") and text(r["evidence"], "criterion evidence"),
             "invalid criterion verdict")
        # A verdict row citing an id the done criteria do not carry is a corrupted reply or record. Name it as a
        # refusal instead of raising a bare KeyError out of the projection, which aborts a merge with no reason.
        need(not isinstance(defined, dict) or r["id"] in defined, "criterion verdict outside the done criteria")
        criterion = defined[r["id"]] if isinstance(defined, dict) else None
        rec = r["record"]
        if (strict and isinstance(criterion, dict) and criterion.get("kind") == "executable"
                and r["verdict"] == "pass"):
            need(rec.get("status") == "executed" and rec.get("exit") == 0,
                 "criterion passed without an executed check: " + str(r["id"]))
    return (integrity == "sensors-intact"
            and all(r["verdict"] == "pass" and not r["contradicted"] for r in rows))


def _criteria_executor():
    """The runner-side criterion executor and why it is missing (``""`` when it is present).

    Imported inside the call rather than at module scope so a check module that itself imports this one still
    loads. A module that cannot be imported, or a helper that was renamed, is reported as a cause: the ``not-run``
    records then say why no run happened instead of degrading silently to "nothing was executed".
    """
    try:
        from . import checks as _checks
    except ImportError as exc:
        return None, "checks module unavailable: " + type(exc).__name__
    executor = getattr(_checks, "run_criteria", None)
    return executor, "" if executor is not None else "checks.run_criteria is missing or renamed"


CRITERION_TIMEOUT = 1800


def run_criteria(tree, defined, *, executor=None, timeout=None):
    """Execute each executable criterion in ``tree`` and return ``{id: {id, status, exit, reason?}}``.

    A criterion's ``check`` is prose, never a command, so nothing here feeds it to a shell: the run goes through
    the runner's own executor (``checks.run_criteria``) when one exists. Anything else - a non-``executable``
    kind, no executor, or an executor that raises - is recorded ``not-run`` rather than left out, because an
    absent record would be indistinguishable from a criterion that never needed a run, and the gate refuses a
    ``pass`` on both. Records are keyed per criterion id, so a refusal can name the criterion it refused, and a
    ``not-run`` record carries a ``reason`` (the executor's own, or the failure this adapter caught) so an operator
    can tell an executor fault from a criterion nobody ran: the gate reads only ``status`` and ``exit``.
    """
    if executor is not None:
        run, failure = executor, ""
    else:
        run, failure = _criteria_executor()
    produced = None
    if run is not None:
        # The run goes through the runner's own executor, never a shell: a criterion's ``check`` is prose. An
        # injected executor is this adapter's test seam and keeps the local ``(tree, defined)`` shape, while the
        # real ``checks.run_criteria`` is called exactly as the check-build branch calls it - the criterion-dict
        # list plus a bounded timeout - because that is the shape it indexes. Handing it the id->criterion mapping
        # recorded every executable criterion not-run, and the strict gate then refused every genuine pass.
        listed = list(defined.values()) if isinstance(defined, dict) else defined
        bound = timeout if isinstance(timeout, int) and timeout > 0 else CRITERION_TIMEOUT
        try:
            if executor is not None:
                produced = executor(tree, defined)
            else:
                produced = run(tree, listed, timeout=bound)
        except Exception as exc:
            # Fail closed, but name the cause: a deterministic executor fault must not read like a criterion that
            # simply was not executed, or the correction round carries nothing an implementer can act on.
            failure = "executor raised %s: %s" % (type(exc).__name__, str(exc)[:200])
            produced = None
    mapping = produced if isinstance(produced, dict) else {}
    if isinstance(produced, list):
        # The real executor answers with one row per criterion; key them by id so a refusal can address a row,
        # which is the conversion the check-build branch performs on its own run.
        mapping = {str(r["id"]): r for r in produced if isinstance(r, dict) and r.get("id") is not None}
    produced = mapping
    records = {}
    # Only a mapping keyed by criterion id can say which criteria are executable; a set-shaped argument names
    # the criteria but not their kind, so it yields no record instead of a TypeError on a set lookup.
    if not isinstance(defined, dict):
        return records
    for cid in sorted(defined, key=str):
        criterion = defined[cid]
        if not isinstance(criterion, dict) or criterion.get("kind") != "executable":
            continue
        rec = produced.get(cid)
        rec = rec if isinstance(rec, dict) else {}
        status = rec.get("status") if rec.get("status") in ("executed", "not-run") else "not-run"
        record = {"id": cid, "status": status, "exit": rec.get("exit") if status == "executed" else None}
        if status != "executed":
            # A not-run record names its cause: the executor's own reason when it gave one, else the failure this
            # adapter caught. check_verification reads only status and exit, so the gate contract is unchanged.
            record["reason"] = str(rec.get("reason") or failure or "the executor recorded no cause")[:300]
        records[cid] = record
    return records


def execution_gaps(executions):
    """The criteria the runner could not execute, each with its recorded cause, for a correction message.

    A ``not-run`` record keeps the reason ``run_criteria`` caught (the executor's own, or the failure the adapter
    saw), so the correction the implementer or operator reads names why no run happened instead of repeating the
    gate's generic refusal with no underlying cause anywhere in the durable state.
    """
    if not isinstance(executions, dict):
        return ""
    parts = []
    for cid in sorted(executions, key=str):
        rec = executions[cid]
        rec = rec if isinstance(rec, dict) else {}
        if rec.get("status") != "executed":
            parts.append("%s not-run: %s" % (cid, str(rec.get("reason") or "no cause recorded")[:200]))
    return "; ".join(parts)[:600]


def criterion_failures(output, records=None):
    """Every non-pass criterion, every pass an executed record contradicts, and a touched-integrity warning.

    A reply whose integrity is not ``sensors-intact`` also carries the do-not-edit-the-acceptance-tests clause,
    so the reason names the integrity problem as well as each criterion's own evidence. A fixed "unmet
    criterion" sentence gave the implementer nothing to act on; the verifier's own evidence is what the next
    turn or the operator needs (implement.Worker.verification_failures keeps the same shape). A contradicted
    pass carries no non-pass row, so without the stored ``records`` the reason for exactly the case this change
    exists to catch collapsed to "no criterion verdict" - no id, no run behind it.
    """
    integrity, rows = parse_verification(output, records)
    parts = []
    if integrity and integrity != "sensors-intact":
        parts.append("test integrity is " + str(integrity) + ": do not edit the acceptance tests")
    for row in rows:
        if row["verdict"] != "pass":
            parts.append("%s %s: %s" % (row["id"], row["verdict"],
                                        " ".join(str(row["evidence"] or "").split())[:400]))
            continue
        if row["contradicted"]:
            rec = row["record"]
            parts.append("%s pass contradicted by its executed record: status %s, exit %s, %s"
                         % (row["id"], rec.get("status"), rec.get("exit"),
                            " ".join(str(rec.get("reason") or rec.get("command") or "").split())[:200]))
    return " | ".join(parts) or "no criterion verdict"


def verification_unverifiable(output):
    """True when verify-done did not pass but nothing failed - only evidence was missing.

    The implementer cannot produce evidence no step can gather, so that reply parks for a person instead of
    spending a corrective round (implement.py:1242 applies the same rule on the other path).
    """
    integrity, rows = parse_verification(output)
    return (integrity == "sensors-intact" and bool(rows)
            and all(r["verdict"] != "fail" for r in rows)
            and any(r["verdict"] == "unverifiable" for r in rows))


def inventory(report):
    return inventory_evidence(report).names


def prove_guards(tree, head, guards, scope, base_check, **options):
    from .recovery import current_operation
    op = current_operation.get()
    proofs = []
    names = inventory(base_check)
    for guard in guards:
        name = text(guard["case"], "registered guard case")
        need(name in names and not builtin_sensor(guard["mutation"]["path"])
             and guard["mutation"]["path"] in scope, "mutation must challenge a registered test through task code")
        suffix = digest([op.id, head, guard])[:32] if op else uuid.uuid4().hex
        scratch = tree.parent / ("mutation-" + suffix)
        if op and scratch.exists():
            need(git(scratch, "rev-parse", "--path-format=absolute", "--git-common-dir") == str(tree.parent/"repo.git"),
                 "mutation workspace mismatch")
            op.prepare_tree(scratch, head)
        else:
            git(tree.parent / "repo.git", "worktree", "add", "--quiet", "--detach", str(scratch), head)
        try:
            mutant = commit_edits(scratch, head, [guard["mutation"]], scope)
            proof = run_checks(scratch, mutant, "check-build", confirm_failure=name, **options)
            evidence = proof_evidence(proof)
            need(evidence.proven, "mutation did not demonstrate a failing guard: " + evidence.location)
            # The head the proof executed at rides its record: a later round reads which revision a guard
            # was proven against instead of assuming the candidate it is reviewing now. Head is part of the
            # construction itself, so no proof can be appended without the revision it executed at.
            proofs.append(dict(criterion=guard["criterion"], case=name, mutation=mutant,
                               report=proof["directory"], head=head))
        finally:
            git(tree.parent / "repo.git", "worktree", "remove", str(scratch))
    return proofs


SEVERITY = ("trivial", "minor", "major", "critical", "unknown")
# "unknown" must stay in SEVERITY for validation, but it is a missing rating, not a severity. The
# worse-findings gate ranks known levels only, so an unrated re-review finding can never outrank a rated
# previous one and force the adversarial-review human gate (defect sofa-dde4e475).
SEVERITY_RANK = {name: rank for rank, name in enumerate(SEVERITY[:-1])}


def sev_rank(severity):
    """Known-only rank: an unrated finding sits below every known severity, never above them."""
    return SEVERITY_RANK.get(severity, -1)


def worsened(previous, findings):
    """True when this round's worst known severity outranks the previous round's worst known severity."""
    return bool(previous and findings
                and max(sev_rank(f["severity"]) for f in findings.values())
                > max(sev_rank(f["severity"]) for f in previous))


# The label a stored entry with no usable head reads as. Never the current candidate head: a prior round's
# revision is what tells rework whether the demand is already met, so a borrowed head would make an old
# finding look new and the loop would never converge.
UNKNOWN_HEAD = "unknown"


def stored_head(row):
    """The revision a stored entry recorded, or ``UNKNOWN_HEAD`` when it carries no usable label.

    A blank or non-text label is not a revision: reading one as a head would let a malformed row claim a
    candidate it never ran against, which is the exact confusion the label exists to prevent. A label is
    returned stripped, so a whitespace-padded head still reads as the revision it names.
    """
    head = row.get("head") if isinstance(row, Mapping) else None
    return head.strip() if isinstance(head, str) and head.strip() else UNKNOWN_HEAD


def labelled(rows):
    """Carry each stored entry's recorded head; an entry written before the label existed reads as unknown.

    Never substitute the current head: a prior finding's revision is what tells a rework round whether the
    demanded change is already in this candidate, and a borrowed head would make an old finding look new.
    """
    # A stored row that is not a mapping (a truncated or hand-edited record) reads as unknown head instead of
    # crashing the delivery loop: the finding still reaches the reader, which is the point of the label. A
    # stored container that is not a mapping is refused by name, never replaced with an empty label set, so a
    # malformed persisted field cannot hide every prior finding from the next round.
    need(isinstance(rows, Mapping), "stored findings are not a mapping")
    return {key: (dict(row, head=stored_head(row)) if isinstance(row, Mapping)
                   else dict(head=UNKNOWN_HEAD)) for key, row in rows.items()}


def review_result(reports, perspectives, *, clean_lgtm=True):
    """Aggregate the reviewer reports. ``clean_lgtm`` keeps Chufu's rule that an LGTM carries no findings; a
    project whose reviewers attach minor advisory findings to a pass sets it False and reads the per-reviewer
    verdict itself."""
    need(set(reports) == set(perspectives), "missing required perspective")
    occurrences = {}
    blocked = False
    for p in perspectives:
        r = reports[p]
        if isinstance(r, dict):
            canonicalize_step_output("adversarial-review", r)
        need(r["change_risk"] in ("low", "medium", "high", "extreme"), "missing reviewed risk")
        verdict = r["verdict"]
        text(r["evidence"], "review coverage")
        fs = seq(r["findings"], "review findings", empty=True)
        need(verdict in ("LGTM", "reject", "blocked") and (verdict != "reject" or fs)
             and (not clean_lgtm or verdict != "LGTM" or not fs), "review verdict lacks consistent findings")
        blocked |= verdict == "blocked"
        for f in fs:
            for k in ("attribution", "location", "scenario", "expected", "observed", "evidence", "impact",
                      "likelihood", "evidence-strength", "source-trust", "severity", "disposition", "owner", "fix"):
                text(f[k], k)
            need(f["severity"] in SEVERITY and f["attribution"] in
                 ("introduced", "newly-exposed", "pre-existing-unrelated"), "invalid finding classification")
            # Deduplicate by the reviewer-declared `cause`, not by the scenario wording: a restated finding that
            # copies the previous round's cause must land on the same signature, or the rework round reads its
            # own history as new work and never converges. A report that carries no cause keeps the scenario
            # component, so a stored finding from an earlier round still aggregates instead of being refused.
            cause = f.get("cause")
            if cause is not None:
                text(cause, "finding cause")
            # A reviewer that echoes the original signature (or the prior signature carried as cause) keeps the
            # finding on that signature even when its prose location was reworded; otherwise every restated
            # finding would look new and the rework loop would never converge.
            key = finding_signature(f)
            occurrences.setdefault(key, []).append(dict(f, signature=key))
    # Several reviewers reporting the same cause must not let whichever report was aggregated first erase a
    # later open one: keep the most severe still-open report if any reviewer kept it open, otherwise the most
    # severe report. The verdict is still the reviewer's own; this only preserves the finding they named.
    from .promote import finding_status
    findings = {}
    for key, items in occurrences.items():
        open_items = [f for f in items if finding_status(f) == "open"]
        pool = open_items or items
        chosen = max(pool, key=lambda f: sev_rank(f["severity"]))
        trail = []
        for item in items:
            for field in ("cause", "signature"):
                value = item.get(field)
                if isinstance(value, str) and value.strip() and value.strip() != key:
                    trail.append(value.strip())
        if len(items) > 1 and trail:
            chosen = dict(chosen, reviewed_responses=sorted(dict.fromkeys(trail)))
        findings[key] = chosen
    return ("blocked" if blocked else "reject" if findings else "LGTM"), findings


class DeliveryState(NamedTuple):
    """Typed view of one delivery; consumers read this instead of metadata['sofa']['delivery'].

    current_step is the stored cursor the delivery will run next (the store's next_step),
    including non-step cursors such as parked or human-gate;
    successor is the step after it read from DELIVERY_STEPS, empty for a non-step cursor.
    """

    current_step: str
    successor: str
    round: int
    base: str
    head: str
    open_findings: Mapping[str, Any]
    evidence: Mapping[str, Any]


class Delivery:
    """Trusted coordinator API. Never expose this object, Git refs or the ledger as model tools."""
    actor = "sofa-delivery"

    def __init__(self, state, ledger, store, bundles, *, gateway, traces, transport, select_route,
                 allow_crc_skip=False, approval_paths=(), approval_lines=None, output_cap=4096):
        self.state, self.ledger, self.store = Path(state).resolve(strict=True), ledger, store
        self.bundles, self.gateway, self.traces = bundles, gateway, traces
        self.transport, self.select_route = transport, select_route
        need(type(output_cap) is int and output_cap > 0, "expected positive output token cap")
        self.output_cap = output_cap
        self.rules = dict(allow_crc_skip=allow_crc_skip, approval_paths=list(approval_paths), approval_lines=approval_lines)
        need(approval_lines is None or type(approval_lines) is int and approval_lines >= 0, "invalid size gate")
        self.version = digest([bundles, self.rules, output_cap])
        with ledger.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS deliveries(item TEXT PRIMARY KEY,base TEXT,head TEXT UNIQUE,"
                       "repo TEXT,state TEXT,evidence TEXT)")

    def state_of(self, task) -> DeliveryState:
        """Typed delivery state read at the boundary, never decoded by consumers."""
        m = (task.get("metadata") or {}).get("sofa") or {}
        d = m.get("delivery") or {}
        cursor = m.get("next_step") or ""
        non_step = cursor in ("human-gate", "parked")
        spec = None if non_step else DELIVERY_STEPS.get(cursor)
        if cursor and not non_step and spec is None:
            raise ValueError("unknown delivery cursor: " + str(cursor))
        keys = ("baseline", "precheck", "verification", "prediction", "review", "criterion_records",
                "proofs", "guards", "protected", "merge_check", "approval_gate")
        return DeliveryState(current_step=cursor, successor=spec.successor if spec else "",
                             round=d.get("round", 0), base=d.get("base", ""), head=d.get("head", ""),
                             open_findings=d.get("open_findings") or {},
                             evidence={key: d[key] for key in keys if key in d})

    def current_step(self, iid) -> str:
        """The step a delivery will run next; consumers never copy step names."""
        return self.state_of(self.store.issue(iid)).current_step

    def delivery_state(self, iid) -> DeliveryState:
        """Typed state for one delivery id, read from the store by accessor."""
        return self.state_of(self.store.issue(iid))

    @classmethod
    def for_task(cls, state, ledger, store, bundles, *, ports=None):
        """Build a delivery for one task without hand-wiring every collaborator.

        ``ports`` is an optional object or mapping carrying gateway, traces, transport and select_route;
        omitted ports stay None, so a consumer that only drives a local transition does not recreate the runtime.
        """
        def port(name):
            if ports is None:
                return None
            if isinstance(ports, Mapping):
                return ports.get(name)
            return getattr(ports, name, None)
        return cls(state, ledger, store, bundles, gateway=port("gateway"), traces=port("traces"),
                   transport=port("transport"), select_route=port("select_route"))

    def capacity(self):
        limits = self.bundles[_step_for_action("implement")]["host_limits"]
        c = json.loads(subprocess.check_output([sys.executable, "-c", CAPACITY_PROBE, str(self.state)]))
        need(c["cpu"] >= limits["cpu"] and c["memory"] >= limits["memory_bytes"] + limits["min_free_memory_bytes"]
             and c["disk"] >= limits["workspace_bytes"] + limits["min_free_disk_bytes"], "insufficient host capacity")

    def claim(self):
        import fcntl
        with (self.state / "delivery.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.ledger.transaction() as db:
                self.ledger.check_holds(db)
                need(not self.ledger.active_event(db), "recovery event owns Chufu slot")
                paused, = db.execute("SELECT paused FROM pool").fetchone()
                need(not paused, "delivery admission paused: " + str(paused))
                need(not db.execute("SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled')").fetchone(),
                     "Chufu slot occupied; reconcile the active run first")
                from .planning import rows
                need(not rows(self.store, "--assignee", self.actor, "--status", "in_progress"), "delivery slot occupied")
                return self._claim()

    def _claim(self):
        self.capacity()
        result = offers(self.store, self.actor)
        if result["action"] != "claimed":
            return result
        task = self.store.issue(result["item"])
        m = task["metadata"]["sofa"]
        if "delivery" in m:
            need(m["delivery"]["route"] == "rework" and m["next_step"] == "implement", "invalid rework claim")
            return result
        validate_task(self.store, task)
        tree = workspace(self.state, task["id"])
        base = git(self.state / "repo.git", "rev-parse", REF)
        clean(tree, base)
        git(tree, "merge-base", "--is-ancestor", m["base"], base)
        p = self.bundles[_step_for_action("implement")]["policy"]
        risk = p["risk"][m["assessment"]["change_risk"]]
        sev = p["severity"].get(m["assessment"]["severity"], {})
        perspectives = list(dict.fromkeys(risk["review_perspectives"] + sev.get("review_extra_perspectives", [])))
        m["delivery"] = dict(version=self.version, workspace=tree.name, base=base, head=base, round=0, history=[],
                             route="implementation", perspectives=perspectives, cap=risk["verify_rounds_max"],
                             reviewers=min(sev.get("reviewers_max", risk["reviewers_max"]), risk["reviewers_max"]),
                             gate=m["approval_required"] or risk["human_gate"] == "required" or sev.get("human_gate") == "required",
                             inputs=digest([m["done_criteria"], m["assessment"], m["parent"], m["touchpoints"]]))
        m["next_step"] = "related-tasks"
        persist(self.store, task, remove=cursor_labels(task))
        return result

    def model(self, step, task, context, *, perspective=None, reviewer=0):
        from .runner import result
        b = self.bundles[step]
        d = task["metadata"]["sofa"]["delivery"]
        route = self.select_route(step, reviewer)
        need(route in b["routes"] and route["provider"] == "strata", "private source requires a pinned local deployment")
        pin = dict(delivery=True, step=step, item=task["id"], family=task["metadata"]["sofa"]["parent"],
                   base=d["base"], head=d["head"], round=d["round"], version=self.version,
                   perspective=perspective, context=digest(context), routes=[route], tokens=b["tokens"],
                   iterations=b["iterations"], allowance=1, reserve_usd=0, skill_version=b["skill_version"])
        key = digest(pin)
        with self.ledger.transaction() as db:
            old = db.execute("SELECT id FROM runs WHERE json_extract(pin,'$.delivery_key')=? "
                             "AND state IN ('publishing','done')", (key,)).fetchone()
            prior = db.execute("SELECT id,error_class FROM runs WHERE json_extract(pin,'$.delivery_key')=? "
                               "AND state IN ('failed','cancelled') ORDER BY rowid DESC LIMIT 1", (key,)).fetchone()
        from .failure import NON_WORK_CLASSES
        resumed_home = None
        session = None
        prior_id = prior[0] if prior else None
        prior_class = (prior[1] if len(prior) > 1 else None) if prior else None
        state = getattr(self, "state", None)
        if prior and state is not None and prior_class in {None, "transient", "interrupted", *NON_WORK_CLASSES}:
            prior_home = state / ("home-" + str(prior_id))
            if prior_home.is_dir():
                resumed_home = prior_home
                session = "ses_" + str(prior_id)
        from .recovery import current_operation
        op = current_operation.get()
        # claim_actor rides the actually-submitted copy (below) and must stay out of digest(pin):
        # delivery_key must remain byte-identical or the replay lookup above stops matching stored
        # publishing/done runs and this run re-admits a second metered turn.
        run = old[0] if old else self.ledger.admit(
            [dict(pin, delivery_key=key, recovery_event=op.id if op else None,
                  claim_actor=PROJECT_ACTOR)])
        if not old:
            try:
                if op:
                    op.provider_health(self.gateway, route)
                else:
                    self.gateway.health(route)
                prompt = b["prompt"] + ("\n" + b["perspectives"][perspective] if perspective else "")
                prompt += "\nRevision-bound inputs:\n" + encode(context)
                room = self.state / "model-cwd"
                room.mkdir(mode=0o700, exist_ok=True)
                cap = min(self.output_cap, route["max_output_tokens"])
                with bridge(self.ledger, run, route, "local", self.gateway, cap) as (url, turn):
                    raw = self.transport(cwd=room, home=resumed_home or (self.state / ("home-" + run)),
                                         session=session or ("ses_" + run),
                                         model="local", base_url=url, prompt=prompt, max_output_tokens=cap,
                                         timeout=b["timeout"])
                need(turn["charged"], "model output without settled receipt")
                self.ledger.complete(run, result(raw, b))
            except Exception as exc:
                if self.ledger.get(run)["state"] == "reserved":
                    if op and any(q["state"] == "settled" for q in self.ledger.usage(run)):
                        raise Refused("metered turn lacks a durable result: " + run) from exc
                    self.ledger.cancel(run, type(exc).__name__ + ": " + str(exc))
                raise
        row = self.ledger.get(run)
        if row["state"] == "publishing":
            self.traces.publish(row, self.ledger.usage(run))
            self.ledger.published(run)
        return json.loads(row["output"]), run

    def correct(self, task, step, reason):
        m = task["metadata"]["sofa"]
        d = m["delivery"]
        n = d["round"] + 1
        urgent = step in ("adversarial-review", "merge")
        retained = {key: d[key] for key in ("verification", "prediction", "review", "precheck", "merge_check",
                                             "approval_gate") if key in d}
        receipt = self.state / ("correction-" + digest([task["id"], n, step]) + ".json")
        receipt.write_text(encode(retained), encoding="utf8")
        d["history"].append(dict(step=step, head=d["head"], reason=reason, round=d["round"], evidence=str(receipt)))
        # The ledger keeps the round as its label and applies the cap; CorrectionLimit is its declared past-cap
        # signal. A ledger whose accounting cannot order the string label against the numeric cap raises
        # TypeError, and that must not crash the delivery loop: the risk cap (verify_rounds_max) decides, and the
        # round's history entry records that the ledger was bypassed, so a divergent accounting fault stays
        # visible in durable state instead of looking like a healthy round.
        exceeded, source = n > d["cap"], "delivery"
        try:
            self.ledger.correction(task["id"], str(n), d["cap"])
        except CorrectionLimit:
            exceeded, source = True, "ledger"
        except TypeError as exc:
            # Not corrected to CorrectionLimit by the ledger: decide from the risk cap, but keep the failure
            # (type and message) in durable state so a ledger accounting fault is visible instead of silent.
            d["history"][-1]["ledger_error"] = type(exc).__name__ + ": " + str(exc)[:200]
        else:
            # The ledger accepted the round. It decided the cap only when it agrees this round is past it; a
            # ledger that allowed a round delivery counts as past the cap did not veto, so the durable record
            # names delivery as the decider instead of contradicting the ledger's own allowing record.
            source = "ledger" if not exceeded else "delivery"
        d["history"][-1]["cap_source"] = source
        if exceeded:
            m.update(next_step="parked", park_reason=f"Correction limit {d['cap']}: {reason}")
            persist(self.store, task, actor=self.actor, remove=cursor_labels(task), add=["sofa:q-failed-work"])
            return
        d.update(round=n, route="rework" if urgent else "implementation")
        for key in ("verification", "prediction", "review", "precheck", "merge_check", "approval_gate"):
            d.pop(key, None)
        m["next_step"] = "implement"
        if urgent:
            persist(self.store, task, actor=self.actor, remove=cursor_labels(task), add=["sofa:q-rework"], priority=0)
        else:
            persist(self.store, task)

    # Open the one manual gate a person must answer for this exact head. The question is classified
    # before it is asked: only a blocked review and a merge approval reach a person
    # (PERSON_ONLY_GATES), so an agent-settleable question can never masquerade as one. The decision
    # records both the prefix and the head it is pinned to, so the resumed step cannot read an
    # approval of a different revision, and open_decision stays the single gate constructor (C4, C11).
    def gate(self, task, resume, question):
        m = task["metadata"]["sofa"]
        d = m["delivery"]
        need(resume in PERSON_ONLY_GATES, "gate needs a person-only question: " + str(resume))
        # Prefix the question first, so the pinned-head suffix stays the literal concatenation the C4
        # guard mutates; naming that concatenation in a local made its pre-change mutation stale at head.
        question = PERSON_ONLY_PREFIX + question
        key = digest([task["id"], d["head"], d["round"], len(d["history"]), resume])
        open_decision(self.store, task, key, question + " " + d["head"],
                      self.bundles[_step_for_action("implement")]["policy"], "pull-request", resume)
        m["decision"]["revision"] = d["head"]
        if "recovery_event" in m:
            m["decision"]["recovery_event"] = m["recovery_event"]
        if resume == "merge":
            d["approval_gate"] = m["decision"]["id"]
        m["decision"]["only_person"] = m["decision"]["question"]
        m["next_step"] = "human-gate"
        persist(self.store, task, actor=self.actor, add=["sofa:waiting"], remove=cursor_labels(task))

    def accept(self, task, tree):
        m = task["metadata"]["sofa"]
        # A durable record that lost its done criteria is refused by the candidate need below, never as a bare
        # KeyError out of accept before the gate runs: the gate needs the mapped criteria to judge any verdict,
        # and the acceptance call must reach it carrying the execution records it was given.
        m.setdefault("done_criteria", [])
        d = m["delivery"]
        base, head = d["base"], d["head"]
        clean(tree, head)
        files = files_at(tree, head)
        # The execution records travel with the verification reply: a ``pass`` on an executable criterion is
        # accepted only when the runner's own record shows that criterion executed and exited clean, and a stored
        # check-build record from this same head is the run behind the reply when the reply carries none. A
        # verification nobody executed refuses with the reason that names it, and the stored verification stays
        # bound to this head, so no accepted pass rests on the verifier's word alone.
        verification = d.get("verification") or {}
        records = d.get("criterion_records") or {}
        executions = verification.get("executions") if isinstance(verification, dict) else None
        if not isinstance(executions, dict) and isinstance(records, dict) and records.get("head") == head:
            stored = records.get("records")
            executions = stored if isinstance(stored, dict) else {}
        # A refusal (a pass with no executed record, a corrupted record) is missing evidence for this candidate,
        # never a crash out of accept, so it folds into the need below.
        try:
            checking = check_verification(d["verification"], criteria(m["done_criteria"]),
                                          records=records.get("records"), executions=executions)
            verified = bool(verification) and checking
        except Refused:
            verified = False
        need(base != head and d.get("proofs") and {g["criterion"] for g in d["proofs"]} == set(criteria(m["done_criteria"]))
             and d["review"]["verdict"] == "LGTM" and d["review"]["head"] == head
             and d["verification"]["head"] == head and records.get("head") == head
             and verified
             and all(files.get(p) == blob for p, blob in d["protected"].items()),
             "missing independent verification, protected sensor or LGTM on this candidate")
        need(review_result(d["review"]["reports"], d["perspectives"])[0] == "LGTM", "missing required review")
        for step, perspective, output in [("verify-done", None, d["verification"])] + [
                ("adversarial-review", p, r) for p, r in d["review"]["reports"].items()]:
            r = self.ledger.get(output["run"])
            pin = json.loads(r["pin"])
            need(r["state"] == "done" and (r["item"], r["step"], pin["head"], pin["round"]) ==
                 (task["id"], step, head, d["round"]) and pin["perspective"] == perspective and
                 all(output.get(k) == v for k, v in json.loads(r["output"]).items()), "unbound verification receipt")
        for key, phase in (("precheck", "check-build"), ("merge_check", "merge")):
            check = d[key]
            reason = "missing or stale runner check evidence"
            ready = checks_pass(check, head, phase) and inventory(d["baseline"]) <= inventory(check)
            need(ready, reason)
            try:
                stored = check_evidence(check)
            except (OSError, ValueError) as exc:
                raise Refused(reason) from exc
            need(stored.manifest == check, reason)
        if d["review"]["approval_required"]:
            gate = m.get("decision", {})
            need(gate.get("id") == d.get("approval_gate") and gate.get("revision") == head and
                 gate["resume"] == "merge" and gate["state"] == "approved" and gate["actor"] == gate["owner"] and
                 (gate["id"], "blocks") in edges(self.store, task["id"]) and
                 self.store.issue(gate["id"])["status"] == "closed", "missing approval of this reviewed revision")
        repo = self.state / "repo.git"
        proof = digest(d)
        with self.ledger.transaction() as db:
            row = db.execute("SELECT * FROM deliveries WHERE item=?", (task["id"],)).fetchone()
            if row:
                need((row["repo"], row["base"], row["head"], row["evidence"]) == (str(repo), base, head, proof),
                     "conflicting acceptance replay")
                if row["state"] == "accepted":
                    return
            else:
                need(git(repo, "rev-parse", REF) == base, "experiment target moved; no merge")
                db.execute("INSERT INTO deliveries VALUES(?,?,?,?,'prepared',?)",
                           (task["id"], base, head, str(repo), proof))
        with self.ledger.transaction() as db:
            if git(repo, "rev-parse", REF) != head:
                git(repo, "update-ref", REF, head, base)
            db.execute("UPDATE deliveries SET state='accepted' WHERE item=?", (task["id"],))

    def advance(self, item, *, open_review=None):
        import fcntl
        with (self.state / "delivery.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return self._advance(item, open_review)

    def _advance(self, iid, open_review):
        from .recovery import current_operation
        op = current_operation.get()
        with self.ledger.transaction() as db:
            self.ledger.check_holds(db)
            event = self.ledger.active_event(db)
            need(not event or op and (op.id, iid) == (event["id"], event["item"]), "recovery event owns Chufu slot")
            paused, = db.execute("SELECT paused FROM pool").fetchone()
            need(not paused, "delivery paused: " + str(paused))
        task = self.store.issue(iid)
        m = task["metadata"]["sofa"]
        step, d = m["next_step"], m["delivery"]
        # Carry the recorded head on every stored finding before any prompt is built; a row written before
        # the label existed reads as unknown, never as the candidate head this round is reviewing.
        if d.get("open_findings"):
            d["open_findings"] = labelled(d["open_findings"])
        # The stored review snapshot carries the same labels; an entry written before the label existed
        # reads as unknown here too, so a resumed blocked review never borrows the candidate head.
        if d.get("review", {}).get("findings"):
            d["review"]["findings"] = labelled(d["review"]["findings"])
        need(d["version"] == self.version and d["inputs"] == digest(
            [m["done_criteria"], m["assessment"], m["parent"], m["touchpoints"]]), "delivery inputs or policy changed")
        spec = DELIVERY_STEPS.get(step)
        action = spec.action if spec else ""
        if action == "closed":
            if task["status"] != "closed":
                self.store.close(iid, "Accepted experiment revision " + d["head"])
            return step
        need(step not in ("human-gate", "parked"), "task is parked or waiting")
        if not task.get("assignee") and "sofa:q-pull-request" in task["labels"]:
            from .planning import rows
            need(not rows(self.store, "--assignee", self.actor, "--status", "in_progress"), "delivery slot occupied")
            decision = m["decision"]
            need(decision["state"] == "approved" and decision["revision"] == d["head"] and decision["resume"] == step
                 and self.store.issue(decision["id"])["status"] == "closed", "review gate not resolved")
            claimed = self.store.claim_ready(self.actor, labels=["sofa:task-" + iid, "sofa:q-pull-request"])
            need(claimed, "candidate not ready after approval")
            task = self.store.issue(iid)
            task["metadata"]["sofa"] = m
        need(task["status"] == "in_progress" and task.get("assignee") == self.actor, "missing delivery claim")
        tree = workspace(self.state, iid)
        need(tree.name == d["workspace"], "workspace changed")
        head = d["head"]
        if op:
            op.prepare_tree(tree, head)
            m["recovery_event"] = op.id
        clean(tree, head)
        self.capacity()
        defined = criteria(m["done_criteria"])
        blobs = files_at(tree, head)
        scope = m["touchpoints"]
        def note_unrenderable(exc):
            # This surface has no step logger, so its history is the durable, operator-visible record: an empty
            # diff caused by a failed render stays distinguishable from a range that carries no changes.
            d["history"].append(dict(step=step, head=head, round=d["round"], note="diff unrenderable",
                                     error=(type(exc).__name__ + ": " + str(exc))[:200]))
        # The transition renders the range itself, with the numbered window and char bound, so this context
        # build is the one the criterion reads for Delivery._advance; a failed render still degrades to an
        # empty diff through the note below.
        try:
            diff = render_diff(tree, d["base"], head, context=DIFF_CONTEXT_LINES, limit=DIFF_CHAR_LIMIT)
        except Exception as exc:
            note_unrenderable(exc)
            diff = ""
        context = dict(task=iid, description=task["description"], criteria=m["done_criteria"], base=d["base"],
                       head=head, assessment=m["assessment"], touchpoints=scope, round=d["round"],
                       scope_expansions=(m.get("impl") or {}).get("scope_expansions") or [],
                       relationships=m["required_links"], previous=d["history"][-4:], diff=diff)
        context["sources"] = {p: blob_text(tree, blobs[p][1]) for p in
                              set(scope) | {g["path"] for g in d.get("guards", [])} if p in blobs}
        touched_src = [p for p in git(tree, "diff", "--name-only", "--no-renames", d["base"], head).splitlines()
                       if p.startswith("src/")]
        context["base_sources"] = source_bodies(tree, d["base"], touched_src)
        def invoke(name, **kwargs):
            out, run = self.model(name, task, context, **kwargs)
            d["history"].append(dict(step=name, head=head, round=d["round"], run=run))
            return dict(out, run=run)
        def check(phase):
            result = run_checks(tree, head, phase, timeout=self.bundles[_step_for_action("implement")]["timeout"],
                                allow_crc_skip=self.rules["allow_crc_skip"])
            if any(r["exit"] in (124, 126, 127, 137) for r in result["checks"]):
                d["history"].append(dict(step=step, head=head, round=d["round"],
                                         infrastructure="check interrupted or unavailable", evidence=result["directory"]))
                persist(self.store, task)
                raise Refused("check incomplete; inspect before retrying the same round: " + result["directory"])
            return result
        if action == "related":
            out = invoke(step)
            need(set(seq(out["related"], "related", empty=True)) <= {v[0] for v in m["required_links"]},
                 "invented relationship")
            d["related"] = dict(items=out["related"], evidence=text(out["evidence"], "related evidence"))
            nxt = DELIVERY_STEPS[step].successor
        elif action == "protect":
            baseline = check(_step_for_action("check"))
            context["baseline"] = d["baseline"] = baseline
            if not baseline["passed"]:
                m.update(next_step="parked", park_reason="Pre-implementation base checks failed: " + baseline["directory"])
                persist(self.store, task, actor=self.actor, remove=cursor_labels(task), add=["sofa:q-failed-work"])
                return "parked"
            collected_cases = inventory_evidence(baseline).cases
            context["unit_cases"] = [(name, source.removeprefix(str(tree) + "/"))
                                     for name, source in collected_cases]
            for c in defined.values():
                path = c["artifact"]
                if path in blobs and builtin_sensor(path):
                    context["sources"][path] = blob_text(tree, blobs[path][1])
            # A criterion artifact naming a test module or case no inventory or tree holds cannot be checked:
            # report each by criterion id and path in durable history so the gap is visible, never silent.
            d["artifact_gaps"] = criterion_artifact_gaps(defined, blobs, collected_cases)
            if d["artifact_gaps"]:
                d["history"].append(dict(step=step, head=head, round=d["round"],
                                         artifact_gaps=d["artifact_gaps"]))
            out = invoke(step)
            expansions = parse_scope_expansion(out)
            expanded_paths = {entry["path"] for entry in expansions}
            for entry in optional_edits(out) or []:
                path = checked_path(entry["path"])
                if path in blobs and not path_in_scope(path, scope) and not path_in_scope(path, expanded_paths):
                    need(False, "editing existing test %s requires a scope_expansion entry naming the path and "
                                "reason" % path)
            if expansions:
                apply_scope_expansion(task, m, d, expansions, "protect-tests")
                scope = m["touchpoints"]
                context["touchpoints"] = scope
                context["scope_expansions"] = (m.get("impl") or {}).get("scope_expansions") or []
            if out["verdict"] == "unprotected-with-reasons":
                m.update(next_step="parked", park_reason=text(out.get("evidence"), "unprotected criterion"))
                persist(self.store, task, actor=self.actor, remove=cursor_labels(task), add=["sofa:q-failed-work"])
                return "parked"
            need(out["verdict"] in ("protected", "protected-after-additions"), "unknown protection verdict")
            guards = seq(out["guards"], "pre-implementation guards")
            need({g["criterion"] for g in guards} == set(defined), "guard coverage incomplete")
            # The additions are the durable evidence and are validated below; the verdict label is bookkeeping,
            # so derive it from the edits instead of refusing a step whose label and edits disagree.
            out["edits"] = seq(optional_edits(out), "edits", empty=True)
            out["verdict"] = "protected-after-additions" if out["edits"] else "protected"
            for g in guards:
                checked_path(g["path"])
                text(g["evidence"], "guard evidence")
                text(g["wrong_change"], "guard counterexample")
                need(g["path"] in {e["path"] for e in out["edits"]} or
                     (g["case"], g["path"]) in context["unit_cases"], "guard does not match the registered source")
            need({g["path"] for g in guards} <= {p for p in blobs if builtin_sensor(p)} |
                 {e["path"] for e in out["edits"]}, "guard must name an existing or newly added test")
            head = commit_edits(tree, head, out["edits"], (), guards=True, expanded=expanded_paths)
            files = files_at(tree, head)
            sensors = {p for p in files if builtin_sensor(p)} | {g["path"] for g in guards}
            need(sensors <= files.keys() and all(builtin_sensor(g["path"]) for g in guards),
                 "guard does not resolve to committed sensor")
            if out["edits"]:
                baseline = run_checks(tree, head, _step_for_action("check"),
                                      timeout=self.bundles[_step_for_action("implement")]["timeout"],
                                      allow_crc_skip=self.rules["allow_crc_skip"])
                need(baseline["passed"], "new guard broke baseline")
                d["baseline"] = baseline
            d["proofs"] = prove_guards(tree, head, guards, scope, baseline,
                                       timeout=self.bundles[_step_for_action("implement")]["timeout"],
                                       allow_crc_skip=self.rules["allow_crc_skip"])
            d.update(head=head, guards=guards, protected={p: files[p] for p in sorted(sensors)})
            nxt = DELIVERY_STEPS[step].successor
        elif action == "implement":
            context.update(guards=d["guards"], related=d["related"], findings=d.get("open_findings", {}))
            # Label at the point of use too: the implementer reads each prior finding's own recorded
            # revision, never the candidate head this round compares against. The packet line above stays
            # byte-identical to the one the review guards pin; the label is applied to the built packet.
            context["findings"] = labelled(context["findings"])
            out = invoke(step)
            edits = seq(optional_edits(out), "edits", empty=True)
            expansions = parse_scope_expansion(out)
            if edits:
                if expansions:
                    apply_scope_expansion(task, m, d, expansions, "implement")
                    scope = m["touchpoints"]
                    context["touchpoints"] = scope
                    context["scope_expansions"] = (m.get("impl") or {}).get("scope_expansions") or []
                d["head"] = commit_edits(tree, head, edits, scope)
            else:
                # The contract allows an empty reply, but only as a cited no-op. Hold it to the same evidence
                # bar as any other claim, and commit nothing: head stays where the base put it.
                def head_lines(path):
                    entry = blobs.get(path)
                    if entry is None or entry[0] not in ("100644", "100755"):
                        return 0
                    return len(blob_text(tree, entry[1]).splitlines()) or 1
                d["history"][-1]["no_op"] = acknowledgement(out, defined, head_lines)
            nxt = DELIVERY_STEPS[step].successor
        elif action == "check":
            result = check(step)
            d["precheck"] = result
            changed = [p for p, v in d["protected"].items() if blobs.get(p) != v]
            if not result["passed"] or changed or not inventory(d["baseline"]) <= inventory(result):
                reason = ("protected sensor changed: " + ", ".join(changed) if changed else
                          "failed build or incomplete unit inventory: " + result["directory"])
                self.correct(task, step, reason)
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            # The configured checks passed, so the executable criteria are run at this same revision: their
            # records let verify-done's gate catch a verdict that contradicts what actually ran, and they are
            # bound to the head that ran them. A criterion that cannot run is recorded not-run, never a pass,
            # and no criterion is run at all when the checks failed above.
            # Resolved at call time through ``checks`` on purpose: the conformance cases patch
            # ``checks.run_criteria``, while the module-level ``run_checks`` name is patched on this module. The
            # alias also keeps this branch from shadowing the module-level ``run_criteria`` adapter below.
            from .checks import run_criteria
            executable = [c for c in m["done_criteria"] if isinstance(c, dict)]
            rows = run_criteria(tree, executable,
                                timeout=self.bundles[_step_for_action("implement")]["timeout"])
            d["criterion_records"] = {"head": head, "records": {r["id"]: r for r in rows}}
            nxt = DELIVERY_STEPS[step].successor
        elif action == "done":
            # The records check-build stored are the run behind each verdict; records bound to another revision
            # describe a run that is not this head, so the criteria are executed here instead.
            records = (d.get("criterion_records") or {}).get("records")
            executions = records
            if not isinstance(executions, dict) or (d.get("criterion_records") or {}).get("head") != head:
                # The criteria are re-run through the runner's executor with the configured step timeout, the
                # same call the check-build branch makes. A delivery object built without __init__ (a test seam)
                # names no bundle, so the adapter's bounded default applies instead of raising here.
                bundles = getattr(self, "bundles", None)
                configured = ((bundles.get(_step_for_action("implement")) or {}).get("timeout")
                              if isinstance(bundles, dict) else None)
                executions = globals()["run_criteria"](tree, defined, timeout=configured)
                records = executions
            context.update(checks=d["precheck"], guards=d["guards"], executions=executions)
            # The records travel with the verification reply so acceptance can re-read the run behind it.
            d["verification"] = dict(d.get("verification") or {}, head=head, executions=executions)
            out = invoke(step)
            d["verification"] = dict(out, head=head, executions=executions)
            # The gate raises when a pass cites no executed run; keep that refusal as the correction's opening
            # cause instead of failing the step, so the round names the row it refused.
            refusal = ""
            passed_gate = True
            try:
                passed_gate = check_verification(out, defined, records=records, executions=executions)
            except Refused as exc:
                passed_gate, refusal = False, str(exc)
            if not passed_gate:
                # The durable reason names the refused row, every non-pass or contradicted verdict, and why each
                # criterion did not run: a not-run cause that reached no correction or park message was invisible
                # to the implementer and the operator alike.
                gaps = execution_gaps(executions)
                failures = criterion_failures(out, executions)
                reason = " | ".join(part for part in (
                    refusal[:200], gaps[:600],
                    failures[:580] if failures != "no criterion verdict" else "") if part)[:1400]
                if verification_unverifiable(out):
                    # Nothing failed; the verifier could not obtain evidence. That is not a change the
                    # implementer can make, so it parks for a person instead of a blind corrective round.
                    m.update(next_step="parked", park_reason="verify-done unverifiable: " + reason)
                    persist(self.store, task, actor=self.actor, remove=cursor_labels(task),
                            add=["sofa:q-failed-work"])
                    return "parked"
                self.correct(task, step, "unmet criterion or test integrity: " + reason)
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            nxt = DELIVERY_STEPS[step].successor
        elif action == "quality":
            context.update(verification=d["verification"], checklist=self.bundles[step]["checklist"])
            out = invoke(step)
            p = out["probability"]
            need((p is None or type(p) in (int, float) and 0 <= p <= 1)
                 and set(out["checklist"]) == set(context["checklist"])
                 and all(text(v, "prediction evidence") for v in out["checklist"].values()), "invalid review prediction")
            d["prediction"] = dict(out, head=head)
            nxt = DELIVERY_STEPS[step].successor
        elif action == "prepare":
            need(type(open_review) is bool, "coordinator must decide whether to open review")
            if not open_review:
                self.correct(task, step, "coordinator declined to open review")
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            nxt = DELIVERY_STEPS[step].successor
        elif action == "review":
            reports = {}
            context.update(verification=d["verification"], checks=d["precheck"], previous_findings=d.get("open_findings", {}),
                           permissions="read-only", tokens=self.bundles[step]["tokens"])
            # Same rule for the reviewers' previous_findings packet: an unlabelled or blank stored row reads
            # as unknown head, so no reviewer is told a prior demand was made against this candidate. The
            # packet line above stays byte-identical to the one the review-delta guards pin; the label is
            # applied to the built packet, after it, never inline.
            context["previous_findings"] = labelled(context["previous_findings"])
            # A rework review must see what changed since the last review, not only the cumulative base->head
            # diff. A correction pops ``review`` from ``d``, so the last adversarial-review entry in ``history``
            # is the fallback source of the reviewed head; round 0 has neither and gets no fabricated delta.
            # The delta key stays absent, never an empty string, when there is no earlier reviewed head or the
            # head did not move; ``diff``, ``previous`` and ``previous_findings`` keep their existing shape.
            prior = d.get("review", {}).get("head")
            if not prior:
                reviewed = [h["head"] for h in d["history"]
                            if h.get("step") == "adversarial-review" and h.get("head")]
                prior = reviewed[-1] if reviewed else None
            context["previous_reviewed_head"] = prior or None
            if prior and prior != head:
                # An unreachable prior (pruned or rebased out of this workspace) must not abort the review
                # round: the delta key stays absent and the reason is visible, so the reviewers fall back to
                # the cumulative base->head diff instead of the delivery step crashing on a git error.
                reachable = subprocess.run(_cat_file_argv(tree, "-e", prior + "^{commit}"),
                                           capture_output=True).returncode == 0
                if reachable:
                    context["delta"] = git(tree, "diff", "--no-ext-diff", prior, head)
                else:
                    context["delta_unavailable"] = "previous reviewed head is missing here: " + prior
            previous = list(context["previous_findings"].values())
            for i, p in enumerate(d["perspectives"]):
                context["assigned_perspective"] = p
                reports[p] = invoke(step, perspective=p, reviewer=i % d["reviewers"])
            verdict, findings = review_result(reports, d["perspectives"])
            # Each stored finding carries the head its reviewer executed at; the aggregate signature is
            # computed without the label, so a restated finding still lands on its original signature.
            findings = {key: dict(f, head=head) for key, f in findings.items()}
            stats = git(tree, "diff", "--numstat", "--no-renames", d["base"], head).splitlines()
            size = sum(int(n) for line in stats for n in line.split("\t")[:2] if n.isdigit())
            required = d["gate"] or any(r["change_risk"] in ("high", "extreme") for r in reports.values())
            required |= any(fnmatch.fnmatchcase(line.split("\t", 2)[2], pattern)
                                        for line in stats for pattern in self.rules["approval_paths"])
            limit = self.rules["approval_lines"]
            required |= limit is not None and (size >= limit or any(s.startswith("-\t") for s in stats))
            d["review"] = dict(head=head, verdict=verdict, reports=reports, findings=findings, approval_required=required)
            d["open_findings"] = findings
            worse = worsened(previous, findings)
            if verdict == "blocked" or worse:
                self.gate(task, "adversarial-review", "Resolve missing review evidence or worsening findings for")
                return "human-gate"
            if verdict == "reject":
                self.correct(task, step, "review rejected " + ", ".join(findings))
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            if required:
                self.gate(task, "merge", "Approve reviewed candidate")
                return "human-gate"
            nxt = DELIVERY_STEPS[step].successor
        elif action == "merge":
            if "merge_check" not in d:
                d["merge_check"] = check(step)
                persist(self.store, task)
            if not d["merge_check"]["passed"]:
                self.correct(task, step, "failed merge checks: " + d["merge_check"]["directory"])
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            self.accept(task, tree)
            nxt = DELIVERY_STEPS[step].successor
        else:
            raise ValueError("unknown delivery step: " + step)
        m["next_step"] = nxt
        # A manual approval re-claim refreshed the native issue; publish the locally advanced cursor.
        task["metadata"]["sofa"] = m
        after = DELIVERY_STEPS.get(nxt)
        closing = after is not None and after.action == "closed"
        persist(self.store, task, remove=cursor_labels(task),
                actor=self.actor if closing else None)
        if closing:
            self.store.close(iid, "Accepted experiment revision " + head)
        return nxt
