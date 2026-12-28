"""Review a task's pull request and either merge it or send it back (Requirements §1g).

One worker per step, claimed from the pull-request queue: ``adversarial-review`` fans out one reviewer per
perspective the task's risk selects (all on the independent verifier, each a metered turn), then ``merge``
re-runs the project checks, merges through the forge API, closes the work item — which unblocks the tasks
that ``blocks``-depend on it — and removes the task's worktree. A failing review or merge sends the task back
to ``implement`` (rework) on its existing worktree; a correction limit opens a human gate for the operator.
"""

import ast
import hashlib
import importlib
import inspect
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError

from . import forge
from .citations import staleness
from .delivery import review_result
from .decisions import open_decision
from .diff import DIFF_CHAR_LIMIT, DIFF_CONTEXT_LINES, render_diff
from .gateway import local_json
from diwan import PROJECT_ACTOR as ACTOR, Refused, encode
from .model_values import (FINDING_STATUSES, REVIEW_VERDICTS, SEVERITIES,
                           canonical_enum, canonicalize_finding_fields, canonicalize_step_output)
from .planning import cursor_labels, need
from .implement import QUEUE, Worker, line_excerpt, touchpoint_path


def refusal_body(exc):
    """The forge's refusal body as text. `HTTPError.read()` returns bytes, and passing those into the JSON
    step log crashes the merge step instead of reporting the refusal."""
    raw = exc.read()
    return raw.decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)


# Codeberg/Gitea answers 405 both for a genuinely non-mergeable pull request (a conflict or a red required check)
# and for a repository that is momentarily busy ("Please try again later"). Only the first is the task's fault.
TRANSIENT_MERGE = re.compile(
    r"try again later|temporarily unavailable|momentarily|service unavailable"
    r"|internal server error|bad gateway|gateway timeout", re.IGNORECASE)


def merge_refusal_transient(code, body):
    """Whether a forge merge refusal is a momentary condition to retry rather than a non-mergeable pull request.

    A transient refusal must retry the merge step, not rework the implementation: treating "Please try again
    later" as a conflict threw away a whole implement/review cycle and could never converge."""
    return code >= 500 or code == 429 or bool(TRANSIENT_MERGE.search(body or ""))


REVIEW = "adversarial-review"
MERGE = "merge"
# A conflicted integration is its own cursor: the resolver turn runs between the failed merge and the
# re-review, so a conflict never parks the change and never forges the merge.
CONFLICT = "merge-conflict"
CONFLICT_CONTRACT = (
    "You resolve a merge conflict with main. For each conflicted path you are given the three-way diff "
    "(base..ours, base..theirs, ours..theirs), exact line-numbered excerpts of both this branch's file "
    "('ours') and main's file ('theirs') around each conflict hunk (or the complete file when small), and "
    "any previous resolution attempts. When this branch moved code from a conflicted file into new modules, "
    "those related branch modules are included under related_paths and are editable too so main's changes "
    "can be ported into them. Answer with outcome 'resolved' and an edits list of {path, old, new} "
    "substring replacements that leave the file free of conflict markers. An edit's 'old' may be a small "
    "hunk, a whole conflicting method, or the complete current file from 'ours'; prefer a whole-method or "
    "whole-file replacement when overlapping hunks cannot be reconciled line-by-line. Or answer with outcome "
    "'rework' and a reason naming why the conflict needs implementation changes first: the change is kept and "
    "retried after corrections. Or answer with outcome 'unresolvable' with a reason when this turn cannot "
    "reconcile the hunks: the branch is kept (never reset or discarded), no implementation correction is "
    "charged, and the resolver retries once with this context and history before escalating the conflict to "
    "an operator.")
# A conflict the resolver cannot clear after this many rounds is not text to reconcile: park it for a person
# with the reason, so a conflict that survived every resolution round stops mechanically instead of cycling paid
# merge/review rounds. Unresolvable turns stay inside these same rounds and never charge implementation
# corrections or reset the branch; only the conflict record's round cap bounds the retry.
CONFLICT_ROUNDS = 2
# Bound each conflicted side's source context so a large file cannot crowd out the resolver's answer. Small
# files arrive complete (allowing whole-file replacement); larger files arrive as exact line windows around
# the diff hunks, which are sufficient for whole-hunk exact edits.
CONFLICT_CONTEXT_LINES = 20
CONFLICT_SOURCE_CHAR_LIMIT = 24000
CONFLICT_HISTORY_LIMIT = 6
GATE_SECONDS = 7 * 86400
ATTRIBUTION = ("introduced", "newly-exposed", "pre-existing-unrelated")
SEVERITY = ("trivial", "minor", "major", "critical", "unknown")


def severity_rank(finding):
    """Where a finding's severity sits on SEVERITY, for the newcomer comparison.

    A review record persisted before `finding()` normalized it can carry a severity outside SEVERITY; ranking
    that as worse than `unknown` escalates it instead of raising ValueError inside the review step."""
    severity = finding.get("severity") if isinstance(finding, dict) else None
    severity = canonical_enum(severity, SEVERITIES)
    return SEVERITY.index(severity) if severity in SEVERITY else len(SEVERITY)
# A finding's own state: `open` needs work now, `addressed` is already fixed or no longer applies, `follow-up`
# is filed as its own item. Only `open` findings decide the review: a re-stated finding the implementer already
# closed is reported for the record but must not force another rework.
FINDING_STATUS = ("open", "addressed", "follow-up")
# A reviewer that fixed, closed or filed a finding says so in `owner`; read that when `status` is absent, so an
# older-style finding is still classified rather than counted as open.
_ADDRESSED_MARKERS = ("no further action", "not merge-blocking", "not merge blocking", "applied", "closed",
                      "already", "resolved", "addressed", "filed as", "follow-up", "follow up",
                      "separate work item", "已修复", "已解决", "已处理", "已关闭", "无需进一步操作",
                      "不阻塞合并", "另案处理", "另建工作项", "后续处理", "跟进")
# A resolution statement in `observed` opens with one of these; `observed` uses a prefix match, unlike the
# substring match _ADDRESSED_MARKERS applies to `fix`. Deliberate differences: `fixed` is an observed
# resolution form, while `applied` and `separate work item` stay fix-specific. A marker buried in prose
# that describes the defect ("the except clause swallows the error and takes no further action") does not
# close the finding, so a problem description is never mistaken for the resolution.
_RESOLVED_FORMS = ("already", "no further action", "not merge-blocking", "not merge blocking", "resolved",
                   "addressed", "fixed", "closed", "filed as", "follow-up", "follow up",
                   "已修复", "已解决", "已处理", "已关闭", "无需进一步操作", "不阻塞合并")


def finding_status(finding):
    """Whether a finding still needs work. Prefer the reviewer's explicit `status`; else read the owner's action
    statement, and for a model that emitted `status: none` for a restated resolved finding, also its observed
    result and fix text. Default `open`, so an unmarked finding is never silently dropped."""
    finding = finding or {}
    raw_status = finding.get("status")
    canonical_status = canonical_enum(raw_status, FINDING_STATUSES) if isinstance(raw_status, str) else raw_status
    status = " ".join(str(canonical_status or "").lower().split())
    if status in FINDING_STATUS:
        return status
    owner = " ".join(str(finding.get("owner") or "").lower().split())
    if any(m in owner for m in _ADDRESSED_MARKERS):
        return "addressed"
    if status == "none" and all(
            str(finding.get(key) or "").strip().lower() in ("", "none")
            for key in ("location", "scenario", "expected", "observed", "fix")):
        # A placeholder finding carries no actionable content; treating it as open would force a rework for a
        # finding the reviewer never stated.
        return "addressed"
    if not status or status == "none":
        # Read the resolution statement, not the problem description: an observed text that merely mentions a
        # marker describes a defect, so a marker only closes the finding from `fix` or from an observed text
        # that opens with a resolution form.
        fix = " ".join(str(finding.get("fix") or "").lower().split())
        observed = " ".join(str(finding.get("observed") or "").lower().split())
        if any(m in fix for m in _ADDRESSED_MARKERS) or any(observed.startswith(p) for p in _RESOLVED_FORMS):
            return "addressed"
    return "open"


# The four outcomes of a review, worst last. `accept` merges as-is; `polish` fixes the minor findings and
# merges without a new review; `rework` fixes the open findings and resubmits for review; `gate` needs a person.
DECISIONS = ("accept", "polish", "rework", "gate")
DECISION_TEXT = {
    "accept": "LGTM as is — merging.",
    "polish": "LGTM once the findings below are addressed. No new review: the implementer fixes them, "
              "the project checks re-run, and the pull request merges.",
    "rework": "Not good enough. Address the findings below and resubmit for review.",
    "gate": "This needs a human decision before it can merge.",
}
FINDING_KEYS = ("attribution", "location", "scenario", "expected", "observed", "evidence", "impact",
                "likelihood", "evidence-strength", "source-trust", "severity", "disposition", "status", "owner",
                "fix")


def metadata_patch(stored, current):
    """RFC 7386 merge patch turning the stored metadata into `current`.

    `store.update` merges the metadata payload key-by-key, so a key dropped from the Python dict keeps its stale
    stored value behind. Removed keys are therefore sent as explicit nulls, and an explicit None in `current`
    stays a delete."""
    if not isinstance(current, dict):
        return current
    stored = stored if isinstance(stored, dict) else {}
    patch = {}
    for key, value in current.items():
        patch[key] = metadata_patch(stored.get(key), value) if isinstance(value, dict) else value
    for key, value in stored.items():
        if key not in current and value is not None:
            patch[key] = None
    return patch


# A finding's `location` is `<path>` or `<path>:<line>[-<end>]`. Re-anchoring keeps the reviewer's path and
# clamps the line to the head file's own line count, so a previous round's location still points at head.
LOCATION = re.compile(r"^(?P<path>[^:\n]+?)(?::(?P<line>\d+)(?:-(?P<end>\d+))?)?$")


def reanchor(findings, tree=None, head=None):
    """Copy each finding with a `head_location` resolved against the head worktree.

    A review finding's line is written against the revision the reviewer saw, and this task's own rework commits
    move every later line down, so the implementer can be handed a location that no longer exists. Re-anchoring
    keeps the reviewer's path and clamps the line to the head file's line count. With no tree there is no head
    file to read, so the findings come back untouched; a head that could not be resolved leaves the revision
    unstamped rather than inventing one.
    """
    if not isinstance(findings, dict) or not findings or tree is None:
        return findings
    root = Path(tree)
    out = {}
    for key, finding in findings.items():
        if not isinstance(finding, dict):
            out[key] = finding
            continue
        anchored = dict(finding)
        location = str(finding.get("location") or "").strip()
        match = LOCATION.match(location)
        path = match.group("path") if match else ""
        count = 0
        if path and not path.startswith("/") and ".." not in path.split("/"):
            fp = root / path
            # A malformed path (an embedded NUL, an unencodable byte) makes the stat itself raise ValueError;
            # that is an unreadable location like any other, so the probe degrades instead of aborting a whole
            # dispatch round.
            try:
                probe = fp.is_file() and not fp.is_symlink()
            except (OSError, ValueError):
                probe = False
            if probe:
                try:
                    count = len(fp.read_text(encoding="utf-8").splitlines())
                except (OSError, UnicodeDecodeError, ValueError):
                    count = 0
        # Only a line the reviewer actually wrote is re-anchored: a path-only location carries no line to
        # clamp, so stamping ":1" would assert a precision the reviewer never gave and point the implementer at
        # line 1 of a whole-file finding. A line whose file is gone at head keeps the path without a stale
        # number, so both shapes agree.
        line = match.group("line") if match else None
        target = location
        if match and count and line:
            start = min(max(1, int(line)), count)
            end = match.group("end")
            target = ("%s:%d-%d" % (path, start, min(int(end), count)) if end
                      else "%s:%d" % (path, start))
        elif match:
            target = path
        anchored["head_location"] = target
        if head:
            anchored["head_revision"] = head
        out[key] = anchored
    return out


def last_check_counts(last_check):
    """The passed/total numbers an impl `last_check` block records, in the shape staleness() reads.

    staleness() takes its expected counts from records["counts"], while the implement step stores the whole
    block ({passed, checks: [{counts}]}). Handing the block over unchanged made every count claim unresolved:
    the pass skipped it and the reviewer packet carried no drift note for a stale "N passed" criterion.
    """
    if not isinstance(last_check, dict):
        return None
    counts = last_check.get("counts")
    if isinstance(counts, dict) and counts:
        return counts
    checks = last_check.get("checks")
    for check in checks if isinstance(checks, list) else []:
        if isinstance(check, dict) and isinstance(check.get("counts"), dict) and check["counts"]:
            return check["counts"]
    return None


class Promoter(Worker):
    @staticmethod
    def _accepts(fn, *names):
        """Whether a callable accepts every requested keyword parameter.

        A subclass or test double written against the historical two-argument or four-argument signature
        still runs: a positional-only catch-all does not accept keywords, and an uninspectable callable
        keeps the historical call instead of assuming the new parameters.
        """
        try:
            params = inspect.signature(fn).parameters
        except (TypeError, ValueError):
            return False
        kinds = {name: p.kind for name, p in params.items()}
        if any(kind is inspect.Parameter.VAR_KEYWORD for kind in kinds.values()):
            return True
        return all(kinds.get(name) in (inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                       inspect.Parameter.KEYWORD_ONLY)
                   for name in names)

    def perspectives(self, m, head=None):
        """The review perspectives the task's risk and severity select, and the reviewer cap.

        A valid risk-audit record for the reviewed head narrows this to its approved subset; without one the
        profile's risk/severity defaults remain authoritative.
        """
        from .improvements import review_perspectives_for
        policy = {"risk": self.risk, "severity": self.severity}
        audit = (m.get("impl") or {}).get("risk_audit")
        if head is None:
            head = getattr(self, "_review_head", None)
        if head is not None and (not isinstance(audit, dict) or audit.get("head") != head):
            audit = None
        return review_perspectives_for(policy, m.get("assessment") or {}, audit)

    def validate(self, task):
        m = task["metadata"]["sofa"]
        step = m.get("next_step")
        if step == "risk-audit":
            return self.risk_audit(task, m)
        if step == REVIEW:
            return self.review(task, m)
        if step == MERGE:
            return self.merge(task, m)
        if step == CONFLICT:
            return self.resolve_conflict(task, m)
        raise Refused("not a validate-and-merge cursor: " + repr(step))

    def risk_audit(self, task, m):
        """Verify actual change risk against classification and select the sufficient review subset."""
        from .improvements import validate_risk_audit
        tree = self.tree_of(m)
        impl = m.setdefault("impl", {})
        head = self.git(tree, "rev-parse", "HEAD")
        context = dict(self.context(task, m, "risk-audit", tree),
                       assessment=m.get("assessment") or {},
                       risk=self.risk, severity=self.severity)
        out, run = self.model_turn(task, "risk-audit", context, process="validate-and-merge")
        self.finalize(run, out)
        audit = validate_risk_audit(self.risk, self.severity, m.get("assessment") or {}, out)
        audit["head"] = head
        impl["risk_audit"] = audit
        self.log("implement.risk_audit", issue=task["id"], head=head,
                 classified=audit["classified_risk"], actual=audit["change_risk"],
                 raised=audit["raised"], perspectives=audit["perspectives"], reviewers=audit["reviewers"])
        if audit["raised"]:
            self.log("implement.risk_raised", issue=task["id"], classified=audit["classified_risk"],
                     actual=audit["change_risk"], reason=audit["rationale"][:300])
        return self.project_validate(task, m, REVIEW)

    def stale_guards_at_head(self, guards, tree, head, proofs=()):
        """Mark each guard whose declared optional mutation preimage is absent at head.

        A guard whose deterministic differential proof passed is live regardless of an optional textual
        mutation; a stale fast path is ignored, not presented as a stale sensor. Without a passing proof
        an absent/unreadable preimage is still annotated with the head text for a reader.
        """
        proven = {(str(p.get("case") or ""), str(p.get("criterion") or ""))
                  for p in (proofs or []) if isinstance(p, dict) and p.get("proof") == "pass"}
        annotated = []
        for guard in guards or []:
            if not isinstance(guard, dict):
                annotated.append(guard)
                continue
            guard = dict(guard)
            for key in ("stale", "head_excerpt", "stale_against"):
                guard.pop(key, None)
            if (str(guard.get("case") or ""), str(guard.get("criterion") or "")) in proven:
                annotated.append(guard)
                continue
            mutation = guard.get("mutation")
            raw = mutation.get("path") if isinstance(mutation, dict) else None
            old = mutation.get("old") if isinstance(mutation, dict) else None
            path = touchpoint_path(raw) if isinstance(raw, str) and raw.strip() else ""
            if not (isinstance(old, str) and old and path and not path.startswith("/")
                    and ".." not in path.split("/")):
                annotated.append(guard)
                continue
            fp = Path(tree) / path
            try:
                content = fp.read_text(encoding="utf-8") if fp.is_file() and not fp.is_symlink() else None
            except (OSError, UnicodeDecodeError):
                content = None
            if content is not None and old in content:
                annotated.append(guard)
                continue
            excerpt = line_excerpt(content, "%s:1-20" % path) if content is not None else ""
            # A readable file can still yield no excerpt (it is empty, or every line is blank), and telling the
            # reader it is unreadable sends the re-declaration against a file state that is not the one at head.
            note = ("no readable `%s` at head %s" % (path, head or "unknown") if content is None
                    else "no content in `%s` at head %s" % (path, head or "unknown"))
            guard["head_excerpt"] = excerpt or note
            guard["stale"] = True
            guard["stale_against"] = head or ""
            annotated.append(guard)
        return annotated

    @staticmethod
    def demanded_guard(finding):
        """The guard the finding itself asks for, or None: only its own {path, old} demand counts.

        A live guard that happens to sit in the same file is not a demand, so it can never mark an
        unrelated finding addressed.
        """
        if not isinstance(finding, dict):
            return None
        for key in ("guard", "mutation"):
            value = finding.get(key)
            if (isinstance(value, dict) and isinstance(value.get("path"), str) and value["path"].strip()
                    and isinstance(value.get("old"), str) and value["old"]):
                return value
        return None

    @staticmethod
    def demanded_reference(finding):
        """The criterion a finding declares it demands, or '' when it names none."""
        value = finding.get("demands_guard") if isinstance(finding, dict) else None
        return value.strip() if isinstance(value, str) and value.strip() else ""

    def demanded_guard_at_head(self, finding, guards, tree, head):
        """Whether the guard this finding itself demands is demonstrably live at head.

        Two evidence-tied channels, both anchored on the finding's own demand. A declared
        `demands_guard` criterion must match a live guard's case or criterion exactly. A finding's
        own {path, old} demand counts as applied only when its preimage is *consumed* at head - the
        demanded fix landed - so a still-applying preimage reads open, and a missing or unreadable
        target never reads addressed. Sharing a file with a live guard is not evidence: an unrelated
        open finding in a guarded file must keep blocking the merge.
        """
        if not isinstance(finding, dict):
            return False
        live = [g for g in guards or [] if isinstance(g, dict) and not g.get("stale")]

        def live_guard(criterion):
            return any(criterion == str(g.get("case") or "") or criterion == str(g.get("criterion") or "")
                       for g in live)

        reference = self.demanded_reference(finding)
        if reference and not live_guard(reference):
            return False
        demanded = self.demanded_guard(finding)
        if demanded is None:
            return bool(reference)
        wanted = self.demanded_reference(demanded) or reference
        if not wanted or not live_guard(wanted):
            # A demanded preimage without its declared live guard is not evidence the fix landed.
            return False
        raw = demanded.get("path")
        path = touchpoint_path(raw) if isinstance(raw, str) and raw.strip() else ""
        if not path or path.startswith("/") or ".." in path.split("/"):
            return False
        # Read the demanded path at the revision the caller named, so the at-head claim is anchored by
        # the `head` argument itself instead of resting entirely on the caller handing over the right
        # worktree. A refused head read is unreadable at-head evidence, never a licence to decide the
        # claim from another revision's bytes: only a worker with no repository (a helper-only double)
        # falls back to the working tree it was handed.
        content = None
        if head and getattr(self, "repo", None) is not None:
            try:
                content = self.git(tree, "show", "%s:%s" % (head, path))
            except Refused:
                return False
        else:
            target = Path(tree) / path
            try:
                content = (target.read_text(encoding="utf-8")
                           if target.is_file() and not target.is_symlink() else None)
            except (OSError, UnicodeDecodeError, ValueError):
                content = None
        if content is None:
            return False
        return demanded["old"] not in content

    def mark_addressed_at_head(self, finding, guards, tree, head):
        """Mark the finding addressed only when the guard it itself demands is live at head.

        An explicit reviewer `open` status is never overwritten: the reviewer saw this head and said
        the work is still needed, and no proximity to a live guard here may silence that.
        """
        if not isinstance(finding, dict):
            return finding
        if " ".join(str(finding.get("status") or "").lower().split()) == "open":
            return finding
        if not self.demanded_guard_at_head(finding, guards, tree, head):
            return finding
        marked = dict(finding)
        marked["status"] = "addressed"
        marked["deduped"] = True
        return marked

    def resume_at_entry(self, task, m):
        """Reopen a pull request a park closed, before review or merge reads the record.

        A parked task's pull request was PATCHed to state=closed, so the forge refuses to merge it until it is
        reopened. A refused reopen is not a reason to fail this step: Worker.resume_pull_request keeps the
        abandoned marker on the record when the forge refuses, so the next attempt retries, and the step reports
        the refusal instead of dying before it can do any work.
        """
        try:
            self.resume_pull_request(m)
        except Refused as exc:
            self.log("implement.resume_refused", issue=task.get("id"), error=str(exc)[:200])

    def review(self, task, m):
        self.resume_at_entry(task, m)
        tree = self.tree_of(m)
        impl = m.setdefault("impl", {})
        previous = impl.get("adversarial_review") or {}
        if isinstance(previous, dict):
            # A stored open entry that is not a record (a legacy null or scalar) proves no approved
            # severity. Drop such entries once here so the prompt, convergence and the operator-approval
            # lapse check all treat that signature as unapproved instead of ranking against an empty dict.
            for stale_key in ("open", "findings"):
                if isinstance(previous.get(stale_key), dict):
                    previous = {**previous, stale_key: {k: v for k, v in previous[stale_key].items()
                                                       if isinstance(v, dict)}}
        base, head = impl.get("base"), self.git(tree, "rev-parse", "HEAD")
        # A risk audit recorded at another head cannot select this turn's reviewers. The shallow view
        # carries the filtered audit even for a subclass or test double that keeps the historical
        # `perspectives(m)` signature; the real method also receives the explicit turn head.
        audit = (m.get("impl") or {}).get("risk_audit")
        view = m
        if head is not None and (not isinstance(audit, dict) or audit.get("head") != head):
            view = {**m, "impl": {**(m.get("impl") or {}), "risk_audit": None}}
        select = self.perspectives
        if self._accepts(select, "head"):
            names, _reviewers = select(view, head=head)
        else:
            names, _reviewers = select(view)
        if impl.get("guards"):
            # The reviewer judges live sensors, so each guard is read at head before the packet is assembled.
            impl["guards"] = self.stale_guards_at_head(impl["guards"], tree, head,
                                                       impl.get("guard_proofs") or [])
        # The reviewers judge the cited criteria themselves, so the staleness pass runs on the same head
        # beside the guard refresh; the block joins the packet and never rewrites the criteria.
        last_check = impl.get("last_check")
        records = dict(last_check) if isinstance(last_check, dict) else {}
        counts = last_check_counts(records)
        if counts is not None and not isinstance(records.get("counts"), dict):
            records["counts"] = counts
        # The worktree path is a Path here; JSON-encode the context stringifies it, so pass the same text
        # the verifier context carries instead of leaving a PosixPath that fails encode(context).
        impl["criterion_staleness"] = staleness(
            str(tree), m.get("done_criteria") or [], records=records,
            guards=[g["path"] for g in impl.get("guards") or []
                    if isinstance(g, dict) and isinstance(g.get("path"), str) and g["path"].strip()])
        previous_open = {}
        for signature, entry in self.previous_open_set(previous).items():
            if isinstance(entry, dict):
                # Carry the old signature as the stable cause when an older record has no cause yet, so an
                # echoed restatement lands on the same signature instead of looking like a new finding.
                prior = dict(entry)
                prior.setdefault("signature", signature)
                if not prior.get("cause"):
                    prior["cause"] = signature
                previous_open[signature] = prior
        diff_error = ""
        try:
            diff = render_diff(tree, self.diff_base(tree, base, head), head,
                               context=DIFF_CONTEXT_LINES, limit=DIFF_CHAR_LIMIT)
        except Exception as exc:
            # An unrenderable diff (a fixture tree, an unknown revision, a lost worktree link) must not abort
            # the review: base and head still name the range, and an empty diff reads as missing evidence
            # instead of a crashed step. GuardProofsCompositionTests builds a stub-git fixture whose tree
            # render_diff cannot render, and this call runs for every review. The fault is logged and the typed
            # failure rides in the packet, so an empty diff caused by a failed render is traceable in-context
            # instead of reading as no work.
            log = getattr(self, "log", None)
            if log:
                log("promote.diff_unrenderable", issue=task.get("id"), error=str(exc)[:200])
            diff = ""
            diff_error = (type(exc).__name__ + ": " + str(exc))[:200]
        # Collect at the tree under review instead of forwarding the snapshot recorded at protection time:
        # a case added after that snapshot was judged against a stale list. A completed collection is
        # forwarded as-is, even when it is empty: list truthiness cannot tell a tree with zero cases from a
        # collector failure, and the cached snapshot it fell back to carried the very placeholder rows the
        # reviewer must not see.
        inventory = self.test_inventory(tree)
        inventory_revision = self.test_inventory_revision(tree)
        context = dict(task=task["id"], title=task["title"], description=task["description"],
                       criteria=m.get("done_criteria", []),
                       touchpoints=m.get("touchpoints", []),
                       scope_expansions=impl.get("scope_expansions", []),
                       base=base, head=head,
                       diff=diff,
                       verification=impl.get("verification"), guards=impl.get("guards", []),
                       # Refused guard records travel beside the proofs: without them a reviewer judges
                       # protection from a packet that hides a stale mutation the rework must re-declare.
                       guard_rejections=impl.get("guard_rejections", []),
                       guard_proofs=impl.get("guard_proofs", []), test_inventory=inventory,
                       # The revision the inventory was collected from travels beside the list: a bare list
                       # reads as fresh, so a reviewer cannot tell a stale snapshot from a new collection.
                       # It is read from the same tree the list came from, so the pair describes one
                       # collection; str(... or "") hands text for an explicit null, never None posing as a
                       # revision.
                       test_inventory_revision=str(inventory_revision or ""),
                       implementer_responses=impl.get("review_responses"),
                       checks=(impl.get("last_check") or {}).get("checks"),
                       criterion_staleness=impl.get("criterion_staleness"),
                       # Only the previous round's still-open findings are worth restating. Passing every
                       # accumulated finding (including hundreds of addressed echoes) floods the prompt and makes
                       # reviewers re-emit resolved history under fresh signatures.
                       # Both stored shapes are read the way review_convergence reads them - membership, not
                       # truthiness - so a record carrying both keys with an empty open set hands over {} and
                       # not the addressed echoes. A legacy record keyed by "findings" is still supported, and
                       # handing the reviewers nothing would make a restated finding read as growth.
                       previous_findings=reanchor(previous_open, tree, head))
        if diff_error:
            context["diff_error"] = diff_error
        # Reuse the existing keyed per-step carry store for the long review fan-out: a completed
        # perspective is durable under head/base/names/checks/inventory, so a timeout or restart resumes
        # at the first unfinished perspective instead of paying for the finished ones again.
        from . import carry
        review_key = carry.input_key(
            REVIEW, head=head, base=base, names=list(names),
            checks=json.dumps((impl.get("last_check") or {}).get("checks"), sort_keys=True, default=str),
            test_inventory=json.dumps(impl.get("test_inventory") or [], sort_keys=True),
            # A same-head rework round has no new commit, so corrections is the input that tells this
            # round apart from the one it corrects; without it the pre-rework verdicts are replayed.
            corrections=json.dumps(impl.get("corrections", 0), sort_keys=True, default=str))
        carried = carry.load(m, REVIEW, review_key)
        reports, last_run = {}, None
        for name in names:
            raw = carried.get(name)
            if isinstance(raw, str):
                try:
                    saved = json.loads(raw)
                except (TypeError, ValueError):
                    saved = None
                # Only a report that carries a verdict is a finished perspective. A verdict-less
                # saved value would let the merged set look complete and a review write a verdicts
                # map containing None, so it is re-run like a missing one.
                if isinstance(saved, dict) and saved.get("verdict"):
                    reports[name] = saved
                    continue
            out, run = self.model_turn(task, REVIEW, dict(context, assigned_perspective=name),
                                       process="validate-and-merge", perspective=name)
            self.finalize(run, out)
            reports[name], last_run = out, run
            if hasattr(self.store, "update"):
                try:
                    carry.put(self.store, task, REVIEW, review_key, name, json.dumps(out), cap=200000)
                except Exception as exc:  # noqa: BLE001 - carry is an optimisation; review still completes
                    self.log("implement.review_carry_failed", issue=task["id"], perspective=name,
                             error=str(exc)[:200])
        for report in reports.values():
            if isinstance(report, dict) and isinstance(report.get("findings"), list):
                report["findings"] = [self.mark_addressed_at_head(f, impl.get("guards") or [], tree, head)
                                      for f in report["findings"]]
        decision, in_scope, out_of_scope = self.decide(reports, names)
        raw_findings = [f for report in reports.values() if isinstance(report, dict)
                        and isinstance(report.get("findings"), list)
                        for f in report["findings"] if isinstance(f, dict)]
        # A pre-existing finding is out of scope only when the reviewed base shows the problem was already there.
        # Probe each out-of-scope finding once before filing it: a finding whose path or symbol is absent at the
        # base is introduced by this change after all, so it belongs in scope and must not become a follow-up item.
        # The probe needs the head to tell a renamed path from a newly added one; pass the review turn's head
        # explicitly so a second turn or a filing outside review cannot reuse a stale head.
        scope = self.scope_by_base
        if self._accepts(scope, "head"):
            in_scope, out_of_scope, base_probes = scope({**in_scope, **out_of_scope}, base, head=head)
        else:
            in_scope, out_of_scope, base_probes = scope({**in_scope, **out_of_scope}, base)
        # The probe results travel to record_observation/file_followup so a filed item states the result that
        # was actually measured; re-probing after scoping could disagree with the review record it belongs to.
        if any(result == "absent" for result in base_probes.values()):
            # Only a finding the base actually moved in scope may change the route. Re-routing on every review
            # overrode the outcome decide() had already computed, so a step that resumed with a decided outcome
            # was silently re-routed behind that decision. The moved set is a superset of decide()'s in-scope set
            # and decide() adds nothing beyond route(), so the recomputed route can only be stricter; keeping the
            # stricter of the two makes that explicit and never drops an adjustment decide() applied.
            rerouted = self.route_review(in_scope, {n: reports[n].get("verdict") for n in names})
            decision = self.stricter(decision, rerouted)
        if m.get("operator_merge_approved") and decision != "accept":
            # The operator already approved merging this task as-is through a review gate. Subsequent
            # reviews (for example after a merge-conflict resolution) must honor that decision instead of
            # re-gating or reworking the same findings forever.
            self.log("implement.review_operator_merge_approved", issue=task["id"], prior=decision)
            decision = "accept"
        # Only a finding that still needs work is passed to the implementer or counts toward escalation. A
        # re-stated finding the implementer already fixed, closed or filed is reported for the record but is not
        # work, so it must not drive another rework or an escalation.
        open_findings = {k: f for k, f in in_scope.items() if finding_status(f) == "open"}
        observe = self.record_observation
        if self._accepts(observe, "head", "probes"):
            follow_ups = [observe(task, m, key, f, head=head, probes=base_probes)
                          for key, f in out_of_scope.items()]
        else:
            follow_ups = [observe(task, m, key, f) for key, f in out_of_scope.items()]
        addressed = sum(1 for f in in_scope.values() if finding_status(f) == "addressed")
        # Restatements of one finding are grouped by cause and signature within this round. A group of n
        # open findings counts n-1 collapsed restatements, so 3->2 and 2->1; grouping does not depend on
        # a previous round's keys, and addressed/follow-up findings never count.
        groups = {}
        for f in raw_findings:
            if f.get("attribution") == "pre-existing-unrelated":
                continue
            if finding_status(f) != "open":
                continue
            cause = str(f.get("cause") or f.get("signature") or "").strip()
            if not cause or cause.lower() == "none":
                continue
            groups[cause] = groups.get(cause, 0) + 1
        collapsed = sum(n - 1 for n in groups.values() if n > 1)
        counts = {"collapsed_restatements": collapsed, "already_addressed": addressed}
        self.log("implement.review_counts", issue=task["id"], **counts)
        # Review-payload size facts: history is the stored previous round, carried is what the prompt
        # actually handed the reviewers, and bytes is the encoded context length so unbounded growth is
        # visible without reading the stored finding set by hand.
        prior_findings = previous.get("findings") if isinstance(previous, dict) else None
        context_counts = {"history": len(prior_findings)
                          if isinstance(prior_findings, (dict, list, tuple, str)) else 0,
                          "carried": len(previous_open),
                          "open": len(open_findings),
                          "addressed": addressed,
                          "follow_up": len(out_of_scope),
                          "bytes": len(encode({k: v for k, v in context.items()
                                               if k != "assigned_perspective"}).encode("utf-8"))}
        impl["adversarial_review"] = dict(head=head, base=base, decision=decision, reviewers=names,
                                          verdicts={n: reports[n].get("verdict") for n in names},
                                          findings=in_scope, open=open_findings,
                                          out_of_scope=out_of_scope, follow_ups=follow_ups,
                                          base_probes=base_probes,
                                          collapsed_restatements=collapsed,
                                          already_addressed=addressed,
                                          context_counts=context_counts)
        self.log("implement.review_context", issue=task["id"], **context_counts)
        self.log("implement.review", issue=task["id"], decision=decision, perspectives=names,
                 findings=sorted(in_scope), open=sorted(open_findings), follow_ups=follow_ups,
                 **counts)
        number = (impl.get("pull_request") or {}).get("number")
        posted_key = impl.get("review_posted_key")
        # Round identity is the carry key, not the head: a same-head rework round has a new key,
        # so the prior round's posted marker cannot shield this round's crash window.
        impl["review_pending_key"] = review_key
        if number and posted_key != review_key:
            if self.comment(number, self.review_report(m, decision)):
                impl["review_posted_key"] = review_key
        if decision == "accept":
            # An accepted review closes the current rework intent. Explicit nulls are required: metadata updates
            # are RFC 7386 merge patches, so dropping the key in Python would leave the stored stale value behind
            # and make a later implement correction (verify-done, merge conflict) chase findings already accepted.
            impl["review_findings_to_address"] = None
            impl["polish"] = None
            return self.project_validate(task, m, MERGE)
        if decision == "polish":
            return self.send_to_polish(task, m)
        if decision == "rework":
            impl["review_findings_to_address"] = open_findings
            reason, survived = self.review_convergence(previous, open_findings)
            impl["adversarial_review"]["survived"] = survived
            if reason:
                # Another rework gets its chance first; only a growing open set, or a finding that has outlived
                # N rework rounds, goes to a person.
                self.log("implement.review_escalated", issue=task["id"], reason=reason, now=len(open_findings))
                self.comment((impl.get("pull_request") or {}).get("number"),
                             "_Review escalated: %s. A person must decide whether to keep reworking or merge "
                             "as-is._" % reason)
                question = ("Review needs a human decision for %s: %s; decide whether to keep reworking or merge "
                            "as-is." % (task["id"], reason))
                return self.escalate_review(task, m, question, last_run, reason, "review_escalation")
            return self.send_to_rework(task, m, self.finding_summary(open_findings))
        question = "Review needs a human decision for " + task["id"] + ": " + json.dumps(in_scope)[:400]
        return self.escalate_review(task, m, question, last_run, question, "review_decision")

    @staticmethod
    def previous_open_set(record):
        """The previous round's still-open set, read the same way by the prompt and the convergence check.

        Only a missing or `None` `open` falls back to `findings` (a record persisted before `open` existed); a
        resolved merge can hand back `open: None`, and `k not in None` raised TypeError inside the convergence
        check, so the escalation never ran and a major newcomer was silently dropped. An explicit `{}` is NOT
        absent: it means the previous round left nothing open, so every finding open now is a newcomer and must
        not be masked by the wider `findings` map. A record of any other shape (a non-dict) likewise degrades to
        an empty set here rather than raising in the comparison."""
        if not isinstance(record, dict):
            return {}
        source = record.get("open")
        if source is None:
            source = record.get("findings")
        if not isinstance(source, dict):
            source = {}
        return source

    @staticmethod
    def review_convergence(prior, open_findings, limit=2):
        """Why a rework review should go to a person, or None. A finding the reviewer re-states as still open gets
        another rework — immediate escalation is not for that. Escalate on a genuinely new problem: a newcomer - a
        finding the previous round did not have, or one whose severity worsened - at major, critical or unknown;
        minor-only growth stays in rework. Also escalate when a finding has survived `limit` consecutive rework
        rounds. Returns (reason, survived)."""
        if prior.get("decision") != "rework":
            return None, {}
        previous_open = Promoter.previous_open_set(prior)
        newcomers = [f for k, f in open_findings.items()
                     if k not in previous_open or severity_rank(f) > severity_rank(previous_open[k])]
        worst = ""
        for newcomer in newcomers:
            # Both sides of the comparison rank through severity_rank, so an out-of-vocabulary severity
            # (a reviewer emitting "high") escalates as unknown instead of raising ValueError here.
            rank = severity_rank(newcomer)
            severity = SEVERITY[rank] if rank < len(SEVERITY) else "unknown"
            if severity in ("major", "critical", "unknown") and (
                    not worst or SEVERITY.index(severity) > SEVERITY.index(worst)):
                worst = severity
        if worst:
            if len(open_findings) > len(previous_open):
                return ("the open findings grew from %d to %d and include a new %s finding"
                        % (len(previous_open), len(open_findings), worst)), {}
            # A worsened restatement keeps the count equal; "grew from 1 to 1" would be a false claim in the
            # gate text a person reads, so name the worsening instead of growth.
            return ("the open findings did not grow (%d now, %d before) but include a finding that worsened "
                    "to %s" % (len(open_findings), len(previous_open), worst)), {}
        survived = dict(prior.get("survived") or {})
        stale = 0
        for sig in open_findings:
            survived[sig] = survived.get(sig, 0) + 1
            stale += survived[sig] >= limit
        if stale:
            return "%d finding(s) survived %d rework rounds without being resolved" % (stale, limit), survived
        return None, survived

    @staticmethod
    def finding_summary(findings):
        """The reviewer findings as explicit, fixable text for the corrective round — never the signature keys."""
        parts = []
        for f in findings.values():
            fix = " ".join(str(f.get("fix") or f.get("scenario") or "").split())[:300]
            parts.append("%s %s: %s" % (f.get("severity"), f.get("location"), fix))
        return "review rejected: " + " | ".join(parts) if parts else "review rejected"

    def review_report(self, m, decision):
        """The review as Markdown, posted onto the pull request so a reader sees what the reviewers found."""
        review = (m.get("impl") or {}).get("adversarial_review") or {}
        findings = review.get("findings") or {}
        verdicts = review.get("verdicts") or {}
        lines = [f"## Sofa independent review — **{decision.upper()}**", "",
                 f"Reviewers: {', '.join(review.get('reviewers') or []) or 'none'}"]
        if verdicts:
            lines.append("Verdicts: " + ", ".join(f"{k}={v}" for k, v in sorted(verdicts.items())))
        counts = (review.get("collapsed_restatements"), review.get("already_addressed"))
        if any(c is not None for c in counts):
            lines.append("Findings: collapsed_restatements=%s, already_addressed=%s"
                         % (counts[0] if counts[0] is not None else 0,
                            counts[1] if counts[1] is not None else 0))
        base = review.get("base")
        if base:
            lines.append("Reviewed base: `%s`" % base)
        probes = review.get("base_probes") or {}
        if probes:
            lines.append("Base probe: " + ", ".join("%s=%s" % (k, v) for k, v in sorted(probes.items())))
        lines += ["", DECISION_TEXT.get(decision, decision)]
        out_of_scope = review.get("out_of_scope") or {}
        if not findings and not out_of_scope:
            lines += ["", "No findings were recorded."]
        if findings:
            lines += ["", f"{len(findings)} finding(s) about this change:"]
            for f in findings.values():
                lines.append(f"- **{f.get('severity')}** · {f.get('attribution')} · `{f.get('location')}`")
                for key, label in (("scenario", "scenario"), ("expected", "expected"),
                                   ("observed", "observed"), ("fix", "fix")):
                    if f.get(key) and f[key] != "none":
                        lines.append(f"  - {label}: {' '.join(str(f[key]).split())[:600]}")
        if out_of_scope:
            lines += ["", f"No findings about this change. {len(out_of_scope)} pre-existing issue(s) in "
                      "neighbouring code were filed as separate work items and are not part of this pull request:"]
            follow = list(review.get("follow_ups") or [])
            for i, f in enumerate(out_of_scope.values()):
                bead = follow[i] if i < len(follow) else None
                title = bead.get("title") if isinstance(bead, dict) else None
                ident = bead.get("id") if isinstance(bead, dict) else bead
                lines.append("- **%s** · %s%s" % (f.get("severity"), title or f.get("location") or "",
                                                  (" — `%s`" % ident) if ident else ""))
        stale = [g for g in (m.get("impl") or {}).get("guards") or []
                 if isinstance(g, dict) and g.get("stale")]
        if stale:
            lines += ["", "Stale guard(s): the declared mutation preimage is absent at head, so the guard no "
                      "longer guards this change and must be re-declared against it."]
            for g in stale:
                mutation = g.get("mutation") if isinstance(g.get("mutation"), dict) else {}
                lines.append("- **%s** (%s) `%s` is stale against `%s` (guard `%s`): %s" % (
                    g.get("case"), g.get("criterion"), mutation.get("path") or g.get("path"),
                    g.get("stale_against") or review.get("head") or "head", g.get("path"),
                    " ".join(str(g.get("head_excerpt") or "").split())[:600]))
        return "\n".join(lines)[:20000]

    def comment(self, number, body):
        """Post a review comment and report whether the forge accepted it.

        The caller records the round as announced only on True: a failed send must stay owed on the next
        attempt instead of the marker suppressing the retry.
        """
        if not number:
            return False
        remote, token = self.remote(), self.forge_token()
        if not (remote and token):
            return False
        try:
            local_json(self.api(remote) + f"/issues/{number}/comments",
                       forge.headers(remote, token), {"body": body}, 60)
        except Exception as exc:
            self.log("review.comment_failed", number=number, error=str(exc))
            return False
        return True

    def followup_title(self, finding, task):
        """A concise, human-understandable title: what the item asks for (the fix) or what is wrong (the
        scenario) — never the file/line, and without a prefix (the review origin is in the body and metadata)."""
        for key in ("fix", "scenario"):
            value = " ".join(str(finding.get(key) or "").split()).rstrip(".")
            if value and value != "none":
                return value[:80].rsplit(" ", 1)[0] + "…" if len(value) > 80 else value
        return "Review follow-up in " + (" ".join(str(finding.get("location") or "").split())[:80]
                                         or task["title"][:80])

    @staticmethod
    def legacy_followup_ref(finding):
        """The older `sofa:review-finding:<triple digest>` key a follow-up filed before the cause key carries:
        exactly `sha256("<attribution>|<location>|<scenario>")`, in that field order, a falsy field rendered as the
        empty string. Read-only; nothing stored is re-keyed, and the recipe is pinned literally in the tests so a
        changed separator or field order cannot silently stop every pre-cause-key follow-up from deduping.

        A malformed finding (not a record) is treated as empty fields by the triple recipe and then rejected by
        the all-empty guard, returning None instead of raising AttributeError: this runs inside file_followup,
        and a raise there aborts the whole review step instead of filing the finding."""
        record = finding if isinstance(finding, dict) else {}
        triple = "|".join(str(record.get(k) or "") for k in ("attribution", "location", "scenario"))
        # No attribution, location or scenario means no older key to match: an all-empty digest could coincide
        # with an item filed from a blank finding (a wrong de-dup), so defer to the cause ref instead.
        if not triple.strip("|"):
            return None
        return "sofa:review-finding:" + hashlib.sha256(triple.encode()).hexdigest()

    def find_followup(self, ref, *legacy_refs):
        """The already-filed follow-up for a finding, so a re-review does not file a duplicate.

        The idempotency key changed shape once, so a stored item can carry either `sofa:review-finding:<cause
        key>` or the older `sofa:review-finding:<triple digest>`. Both are probed: reading only the new shape
        filed a second item for a finding already filed. The stored ref is never rewritten."""
        refs = {r for r in (ref, *legacy_refs) if r}
        try:
            rows = self.store.list()
        except Exception as exc:
            # Fail-open on purpose: a probe that raised would abort the whole review step, not just this filing.
            # It is logged because the caller then files the finding again, so a duplicate caused by a broken
            # list() must read as such in the run log instead of looking like a first filing.
            self.log("review.followup_probe_failed", ref=ref, error=str(exc))
            return None
        for r in rows or []:
            # A row that is not a record, or carries no id, cannot be the filed item. Skip it instead of raising
            # AttributeError/KeyError here: a probe that raises aborts the whole review step instead of filing
            # this finding's follow-up, and the caller only expects a match or None.
            if not isinstance(r, dict) or not r.get("id"):
                continue
            if r.get("external_ref") in refs:
                # A match on the older triple-digest key is the runtime proof that the legacy probe is live, so
                # it is logged: a real re-review of an already-filed item then demonstrates the path.
                if r["external_ref"] != ref:
                    self.log("review.followup_legacy_ref_matched", ref=r["external_ref"], item=r["id"])
                return {"id": r["id"], "title": r.get("title") or ""}
        return None

    def record_observation(self, task, m, key, finding, head=None, probes=None):
        """Record an out-of-scope observation in the cited source file's memory.

        Real Ottoman stores carry file-scoped observation notes; lightweight test doubles without the memory
        API keep the legacy follow-up filing path so the review projection remains testable.
        """
        from .improvements import record_review_finding

        def file_note():
            if self._accepts(self.file_followup, "head", "probes"):
                return self.file_followup(task, m, key, finding, head=head, probes=probes)
            return self.file_followup(task, m, key, finding)

        if not (hasattr(self.store, "memory_put") and hasattr(self.store, "memory_keys")):
            return file_note()
        observation = record_review_finding(self.store, task, finding, key=key)
        if observation is None:
            return file_note()
        self.log("review.observation_recorded", issue=task["id"], path=observation["path"],
                 observation=observation["id"])
        return {"id": "observation:" + observation["id"], "title": observation.get("scenario", "")[:120]}

    def file_followup(self, task, m, key, finding, head=None, probes=None):
        """A finding the change did not cause becomes its own trusted intake item, not a reason to hold this
        pull request. It carries the same `source` metadata `sofa file` gives, so intake accepts it. Idempotent
        on the finding's signature, so a re-review does not file the same item twice."""
        from .project import declared_profile
        from .project_config import load_workflow
        from .profile import load_profile
        ref = "sofa:review-finding:" + key
        # The external_ref is the idempotency key a re-review looks the earlier item up by, so it must keep the
        # documented shape exactly: a ref that drifts (a changed prefix or suffix) never matches the record it
        # filed and silently creates a duplicate work item instead of returning the first one.
        need(ref.startswith("sofa:review-finding:") and ref.removeprefix("sofa:review-finding:") == key,
             "review follow-up ref is not sofa:review-finding:<signature>: " + ref)
        _, template, _ = load_workflow(self.repo)
        # A template that declares neither `profile` nor `planner` is refused here, before any profile is
        # loaded; a non-mapping template is refused the same way, not left to raise AttributeError. The
        # normalization is project.declared_profile's, so this call site and `sofa file` cannot drift apart.
        name = declared_profile(template)
        source = (load_profile(name=name)[0].get("source") or {}).get("path") or "internal"
        base = (m.get("impl") or {}).get("base")
        need(isinstance(base, str) and re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", base),
             "review has no reviewed full base commit: " + repr(base))
        # Object ids are lowercase hex; record the canonical spelling so the anchor matches the base the
        # review diff was taken from, whichever case a caller supplied.
        revision = base.lower()
        # The head the review was taken at, recorded beside the reviewed base: a follow-up that named only
        # the base could not say which revision the cited problem was observed on. It is passed by the
        # review turn, never a fresh git read, which a rework would have moved. The worker attributes are
        # read only for callers that still stage a turn that way; review itself never writes them.
        if head is None:
            head = getattr(self, "_review_head", None)
        head_revision = str(head or "")
        # The probe result scope_by_base measured for this signature; a filing outside review measured none,
        # so it says so instead of claiming a presence no probe established.
        if probes is None:
            probes = getattr(self, "_review_probes", None)
        probe = str((probes or {}).get(key) or "unprobed")
        number = (m.get("impl", {}).get("pull_request") or {}).get("number")
        body = ("Independently found by the review of %s%s and filed rather than fixed there.\n\n"
                "severity: %s\nattribution: %s\nlocation: %s\nscenario: %s\nexpected: %s\nobserved: %s\n"
                "evidence: %s\nsuggested fix: %s\nbase revision: %s\nbase probe: %s"
                % (task["id"], (" (pull request #%s)" % number) if number else "", finding.get("severity"),
                   finding.get("attribution"), finding.get("location"), finding.get("scenario"),
                   finding.get("expected"), finding.get("observed"), finding.get("evidence"), finding.get("fix"),
                   revision, probe))
        metadata = {"sofa": {"schema_version": 1, "source": {
            "path": source, "revision": revision,
            "entry_sha256": hashlib.sha256(body.encode()).hexdigest()},
            "origin": {"kind": "review-finding", "task": task["id"], "pull_request": number,
                       "signature": key, "severity": finding.get("severity"),
                       "attribution": finding.get("attribution"),
                       "location": finding.get("location"),
                       "base_revision": revision, "head_revision": head_revision}}}
        title = self.followup_title(finding, task)
        # Same finding signature -> the exact item a re-review filed. A different signature describing the same
        # problem at the same place, or the same problem in the same words (a review across several pull requests
        # re-finds one defect) -> an existing item too: add this occurrence's evidence to it instead of filing a
        # second copy that intake would only close as a duplicate later.
        legacy = self.legacy_followup_ref(finding)
        # Both ref shapes are probed on every filing attempt and the probe is logged: that record is the
        # executed evidence a real re-review leaves, so the legacy key's coverage never rests on a mutation run
        # alone. A call site that dropped the legacy ref would log legacy=None before filing a duplicate.
        self.log("review.followup_probe", issue=task["id"], ref=ref, legacy=legacy)
        existing = self.find_followup(ref, legacy)
        if existing:
            # Which probe matched, recorded: a re-review of an already-filed item leaves an executed trace that
            # the stored ref shape was actually read, instead of that coverage resting on a docstring claim.
            self.log("review.followup_reused_ref", issue=task["id"], item=existing["id"], ref=ref, legacy=legacy)
            return existing
        from .planning import add_occurrence, already_filed
        problem = already_filed(self.store, title, body, location=finding.get("location"))
        if problem:
            add_occurrence(self.store, problem["id"], body)
            self.log("review.followup_reused", issue=task["id"], followup=problem["id"],
                     severity=finding.get("severity"))
            return {"id": problem["id"], "title": problem.get("title") or title}
        saved = self.store.create(title=title[:200], description=body, issue_type="chore", external_ref=ref,
                                  labels=["sofa:q-internal-issues"], metadata=metadata)
        try:
            self.store.link(saved["id"], task["id"], "discovered-from")
        except Exception as exc:
            self.log("review.followup_link_failed", item=saved["id"], error=str(exc))
        self.log("review.followup_filed", issue=task["id"], followup=saved["id"],
                 severity=finding.get("severity"), pr_base=revision)
        return {"id": saved["id"], "title": saved.get("title") or title}

    @staticmethod
    def stricter(first, second):
        """The stricter of two review outcomes, so a recomputation never weakens a decided one. The ordering is
        DECISIONS: accept < polish < rework < gate."""
        return first if DECISIONS.index(first) >= DECISIONS.index(second) else second

    def route_review(self, in_scope, verdicts):
        """The four-way outcome from findings already scoped to this change. `verdicts` is a set of verdict words
        or a mapping keyed by perspective whose values are those words; both name the same verdicts. Reading a
        mapping's keys instead of its values lost every verdict review passes, so a blocked reviewer could not
        gate the change after the route split. This must not be named `route`: Worker.route(step, meta) selects
        the model route model_turn calls before inference."""
        open_severities = {f.get("severity", "unknown") for f in in_scope.values() if finding_status(f) == "open"}
        verdicts = {canonical_enum(v, REVIEW_VERDICTS)
                    for v in (verdicts.values() if isinstance(verdicts, dict) else (verdicts or ()))}
        if "blocked" in verdicts or "critical" in open_severities:
            return "gate"
        if "reject" in verdicts or open_severities & {"major", "unknown"}:
            return "rework"
        if open_severities & {"minor", "trivial"}:
            return "polish"
        return "accept"

    def decide(self, reports, names):
        """Turn the reviewer reports into one of the four outcomes (in scope) plus the findings they filed
        as out-of-scope follow-ups. A reasoner rarely matches the classification enums exactly, so each
        finding is normalized rather than failing the whole review. Attribution sets scope — a finding the
        change did not cause (`pre-existing-unrelated`) becomes a new work item, not a reason to hold this
        PR. The severities of the *open* in-scope findings and the verdicts then drive the route:
        critical / any blocked   -> gate (a person)
        major / unknown / reject -> rework (fix, then review again)
        minor / trivial          -> polish (fix, checks re-run, merge without a new review)
        nothing open             -> accept (merge as is)"""
        for name in names:
            report = reports[name]
            if isinstance(report, dict):
                canonicalize_step_output("adversarial-review", report)
            raw = report.get("findings") if isinstance(report.get("findings"), list) else []
            normalized = []
            for f in raw:
                if not isinstance(f, dict):
                    continue
                item = self.finding(f)
                # A finding with no location, scenario, expectation, observation or fix is an empty placeholder
                # (some reviewers emit {attribution, severity, evidence:'...'} or an all-"none" object). It cannot
                # be acted on and must not force rework or exhaust the correction budget.
                if any(item.get(k) not in ("", "none") for k in
                       ("location", "scenario", "expected", "observed", "fix")):
                    normalized.append(item)
            report["findings"] = normalized
            if report.get("change_risk") not in ("low", "medium", "high", "extreme"):
                report["change_risk"] = "medium"
            if report.get("verdict") not in ("LGTM", "reject", "blocked"):
                report["verdict"] = "blocked"
            if not isinstance(report.get("evidence"), str) or not report["evidence"].strip():
                report["evidence"] = "none"
            if report["verdict"] == "reject" and not report["findings"]:
                report["verdict"] = "blocked"
        _, findings = review_result(reports, names, clean_lgtm=False)
        # Key by the finding's stable cause when it carries one: a restatement with reworded location or
        # scenario must land on the previous signature, not look like a new finding.
        def key_for(key, item):
            for name in ("cause", "signature"):
                value = item.get(name)
                if isinstance(value, str) and value.strip() and value.strip().lower() != "none":
                    return value.strip()
            return key
        findings = {key_for(k, f): f for k, f in findings.items()}
        in_scope = {k: f for k, f in findings.items() if f["attribution"] != "pre-existing-unrelated"}
        out_of_scope = {k: f for k, f in findings.items() if f["attribution"] == "pre-existing-unrelated"}
        # Only a finding that still needs work decides the route: a re-stated finding the implementer already
        # fixed, closed or filed is not work. So a round of LGTM verdicts whose in-scope findings are all
        # addressed is accept, not rework.
        verdicts = {reports[n].get("verdict") for n in names}
        return self.route_review(in_scope, verdicts), in_scope, out_of_scope

    def scope_by_base(self, findings, base, head=None):
        """Split findings by whether the reviewed base already contains their path and symbol. An out-of-scope
        finding whose probe is absent is this change's own defect: move it in scope, force attribution to
        'introduced', keep the prior attribution and re-derive status as open. Present and unprobed stay out."""
        in_scope, out_of_scope, probes = {}, {}, {}
        for signature, finding in findings.items():
            if finding.get("attribution") != "pre-existing-unrelated":
                in_scope[signature] = finding
                continue
            probe = self.probe_base
            if head is not None and self._accepts(probe, "head"):
                result = probe(finding, base, head=head)
            else:
                result = probe(finding, base)
            probes[signature] = result
            self.log("implement.review_base_probe", signature=signature, location=finding.get("location"),
                     path=self.finding_path(finding), symbol=self.finding_symbol(finding), result=result,
                     base=base)
            if result == "absent":
                moved = dict(finding)
                moved["reclassified_from"] = finding.get("attribution") or "pre-existing-unrelated"
                moved["attribution"] = "introduced"
                moved["status"] = "open"
                in_scope[signature] = moved
            else:
                out_of_scope[signature] = finding
        return in_scope, out_of_scope, probes

    @staticmethod
    def finding_path(finding):
        """The file a finding cites, without its line suffix or backticks."""
        location = str((finding or {}).get("location") or "").strip().strip("`")
        path = location.split(":", 1)[0].strip()
        return path if path and path != "none" else ""

    @staticmethod
    def finding_symbol(finding):
        """The symbol a finding cites, trimmed like finding_path: a backtick-wrapped token is never a
        substring of the base text, so the probe said 'absent' and reworked a pre-existing defect."""
        return str((finding or {}).get("symbol") or "").strip().strip("`").strip() or "none"

    def probe_base(self, finding, base, head=None):
        """Whether the finding's path and symbol exist at the reviewed base: present, absent, or unprobed.
        An absent path or symbol means the change introduced the problem. An unusable base, a location that
        names no repo path, or a base blob that yields no text proves neither, so the finding stays out of
        scope rather than being blamed on this change: a false 'absent' moved a pre-existing finding into
        scope and reworked a pull request on evidence that does not exist."""
        path = self.finding_path(finding)
        symbol = self.finding_symbol(finding)
        if head is None:
            # Compatibility for callers that still stage a turn head on the worker; review no longer
            # writes it, so an earlier turn's head can never leak into this one.
            head = getattr(self, "_review_head", None)
        if not self.is_repo_path(path) or not (isinstance(base, str) and re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", base)):
            return "unprobed"
        try:
            self.git(self.repo, "cat-file", "-e", base)
        except Refused:
            return "unprobed"
        try:
            text = self.git(self.repo, "show", "%s:%s" % (base, path))
        except Refused:
            # The cited path is absent at the base, but that alone does not prove the change introduced it:
            # a rename moves a pre-existing defect to a new path. Ask the base..head diff what happened to
            # the path; a rename is re-probed at the path it came from, and an unreadable answer proves
            # neither presence nor absence.
            return self.probe_renamed(path, symbol, base, head)
        if symbol == "none":
            return "present"
        if not text.strip():
            # A base blob with no text shows no symbol present and none absent either; reporting 'absent' here
            # read an unreadable lookup as proof the change introduced the symbol.
            return "unprobed"
        return "present" if symbol in text else "absent"

    def probe_renamed(self, path, symbol, base, head):
        """Whether a refused base lookup is a rename of a pre-existing path: present, absent, or unprobed.

        A finding cites the head path where the problem is observed, so a change that renamed the file makes
        `git show base:<head path>` refuse; mapping that refusal to 'absent' blamed the rename for a defect that
        already existed and reworked the pull request. With the head known, the base..head diff says whether the
        path was added (absent) or renamed from a base path, and the symbol is re-probed at that path.
        Without a usable head the two cannot be told apart, so the answer is 'unprobed'.
        """
        if not (isinstance(head, str) and re.fullmatch(r"(?:[0-9a-fA-F]{40}|[0-9a-fA-F]{64})", head)):
            # Missing evidence must not take the blame-the-change direction: without a head a new path and a
            # renamed one are indistinguishable, so the finding stays out of scope and is filed as a follow-up.
            return "unprobed"
        try:
            # No pathspec here: git limits the diff by pathspec *before* rename detection, so asking for
            # `-- <head path>` turns the rename into a plain add of the new path and the base path it came
            # from never appears. That read a renamed defect as absent at the base and reworked the pull
            # request for a pre-existing problem. Read the whole name-status list and pick this path out.
            status = self.git(self.repo, "diff", "--name-status", "-M", base, head)
        except Refused:
            return "unprobed"
        for line in status.splitlines():
            fields = line.split()
            if len(fields) < 2:
                continue
            kind = fields[0][:1]
            if kind == "A" and len(fields) == 2 and fields[1] == path:
                return "absent"
            if kind in ("R", "C") and len(fields) >= 3 and fields[2] == path:
                try:
                    old_text = self.git(self.repo, "show", "%s:%s" % (base, fields[1]))
                except Refused:
                    return "unprobed"
                if symbol == "none":
                    return "present"
                if not old_text.strip():
                    return "unprobed"
                return "present" if symbol in old_text else "absent"
        return "unprobed"

    @staticmethod
    def is_repo_path(path):
        """Whether a finding's location names a repo-relative file: a path with a directory and no whitespace.
        A free-text location ("line 12 of promote") would otherwise be looked up, fail, and read as absent."""
        return bool(path) and "/" in path and not path.startswith("/") and not any(c.isspace() for c in path)

    @staticmethod
    def finding(raw):
        out = {k: (raw[k] if isinstance(raw.get(k), str) and raw[k].strip() else "none") for k in FINDING_KEYS}
        canonicalize_finding_fields(out)
        if out["attribution"] not in ATTRIBUTION:
            out["attribution"] = "introduced" if "introduc" in out["attribution"] else "pre-existing-unrelated"
        if out["severity"] not in SEVERITY:
            out["severity"] = "unknown"
        # A reviewer can restate the same finding under reworded fields; cause/signature travel with the
        # normalized record so the decision keys it by the stable cause instead of the new wording.
        for key in ("cause", "signature"):
            value = raw.get(key)
            if isinstance(value, str) and value.strip() and value.strip().lower() != "none":
                out[key] = value.strip()
        return out

    def merge(self, task, m):
        self.resume_at_entry(task, m)
        impl = m.setdefault("impl", {})
        pull = impl.get("pull_request") or {}
        # The resolver turn and the post-integration push both read impl["branch"]; a resumed task can carry
        # the branch only on the pull request record, so normalize it before re-opening or pushing.
        if pull.get("branch"):
            impl["branch"] = pull["branch"]
        if not pull.get("number") and pull.get("opened") and pull.get("branch"):
            # The record claims a pull request but names no number. Adopt a forge pull request for the branch if
            # one exists; otherwise the open was lost (or the forge closed it), so re-open it rather than refuse
            # every attempt and hold the item. push_and_open re-pushes under a lease and opens the pull request.
            existing = (self.find_pull_request(pull["branch"]) or {}) if pull.get("opened") else {}
            if existing.get("number"):
                pull = impl["pull_request"] = {**pull, "number": existing["number"],
                                               "url": existing.get("html_url"), "opened": True}
            else:
                if not self.tree_exists(m):
                    self.ensure_worktree(task, m)
                tree = self.tree_of(m)
                pull = impl["pull_request"] = self.push_and_open(task, m, tree,
                                                                 self.git(tree, "rev-parse", "HEAD"))
        number = pull.get("number")
        if pull and not pull.get("opened") and pull.get("note"):
            # A missing forge credential is a configuration fault, not a transient one: park with the reason
            # so the operator configures it instead of retrying until the item is held for inspection.
            m["park_reason"] = "cannot open a pull request: " + str(pull["note"])
            return self.project_validate(task, m, None, parked=True)
        need(pull.get("opened") and number, "no pull request to merge")
        # Read the forge first: a retry after a merge whose close failed must not need the worktree again.
        state = self.pull_request_state(number)
        if not state.get("merged"):
            if not self.tree_exists(m):
                self.ensure_worktree(task, m)
            tree = self.tree_of(m)
            # A crash between the reject record and its reset leaves the worktree on the rejected head, and the
            # rescheduled rework then meets the same conflict again. Complete the pending reset here, on the
            # re-entry path, so the next integrate_main starts from the tip it was meant to start from.
            self.finish_rejected_reset(tree, impl)
            # Integrate main before asking the forge to merge: a branch that has fallen behind cannot be
            # merged, and a blind rework on the same base would keep the conflict forever.
            integrated, conflicts = self.integrate_main(tree)
            if conflicts:
                # One writer records the conflict: conflict_cursor keeps the record keys, the round cap and the
                # park behaviour identical for the integration path and the forge-refusal probe.
                return self.conflict_cursor(task, m, tree, conflicts, number)
            report = self.run_checks(tree)
            impl["merge_check"] = report
            if not report["passed"]:
                self.comment(number, "Sofa did not merge this pull request: the candidate checks failed — "
                             + self.diagnostics(report) + ". It is returned to implementation.")
                return self.send_to_rework(task, m, "merge checks failed: " + self.diagnostics(report))
            if integrated:
                impl["head"] = self.git(tree, "rev-parse", "HEAD")
                self.push_branch(tree, m)
            if state.get("state") != "open":
                return self.send_to_rework(task, m, "pull request is closed without a merge")
            if not self.merge_pull_request(task, number):
                # A 405/423 refusal does not say which it is: a red required check or a real conflict. Sending
                # a conflict back to implementation reproduces it on the same base forever, so probe the merge
                # locally and route a conflicting trial to the same merge-conflict outcome integrate_main uses.
                # The probe's tri-state decides the route: a non-empty list of conflicted paths goes to the
                # resolver, while [] (clean trial) and None (the probe could not run) keep the ordinary rework.
                probed = self.trial_merge_conflicts(tree)
                if probed:
                    self.log("merge.trial_merge_conflicted", issue=task["id"], paths=probed)
                    return self.conflict_cursor(task, m, tree, probed, number)
                if getattr(self, "forge_unavailable", False):
                    reason = ("pull request could not be merged: forge unavailable (no remote or token); "
                              "local trial merge " + ("could not run" if probed is None else "was clean"))
                else:
                    reason = "pull request could not be merged (conflict or checks)"
                self.comment(number, "Sofa did not merge this pull request: " + reason
                             + ". It is returned to implementation.")
                return self.send_to_rework(task, m, reason)
        self.refresh_main()
        self.cleanup(m)
        impl["polish"] = None
        self.close_item(task, m, f"Merged pull request #{number}: {task['title']}")
        self.log("implement.merged", issue=task["id"], number=number)
        return "closed-successful"

    def finish_rejected_reset(self, tree, impl):
        """Finish a reset the reject path recorded but never ran.

        resolve_conflict persists the reject record, projects the rework, and only then resets the worktree; a
        crash in that window left the record naming the rejected head while the branch still sat on it, and no
        re-entry path replayed the reset, so the rescheduled rework reproduced the same conflict until the round
        cap parked it. Only a worktree still exactly at the recorded rejected head is moved, so a rework that
        already committed is never discarded here."""
        conflict = impl.get("merge_conflict") or {}
        rejected = conflict.get("rejected_head")
        if conflict.get("outcome") != "rejected" or not rejected:
            return
        try:
            head = self.git(tree, "rev-parse", "HEAD")
        except Refused as exc:
            self.log("implement.merge_conflict_reset_failed", error=str(exc))
            return
        if head != rejected:
            return
        try:
            self.git(tree, "reset", "--hard", conflict.get("theirs") or "origin/main")
        except Refused as exc:
            self.log("implement.merge_conflict_reset_failed", head=head, error=str(exc))
            return
        self.log("implement.merge_conflict_reset_resumed", head=head)

    def trial_merge_conflicts(self, tree):
        """Whether origin/main really conflicts with the head, probed in a scratch worktree of that head.

        A forge 405/423 refusal does not say which it is: a red required check or a real conflict. Sending a
        conflict back to implementation reproduces it on the same base forever, so probe the merge locally
        instead of guessing from the refusal. Returns the conflicting paths, [] for a clean trial merge, or
        None when the probe itself could not run — an unknown trial is never reported as a conflict, and the
        task tree is never touched."""
        scratch = ""
        added = False
        self._sweep_trial_worktrees()
        try:
            head = self.git(tree, "rev-parse", "HEAD")
            scratch = tempfile.mkdtemp(prefix="sofa-trial-merge-")
            # git worktree add refuses an existing path; mkdtemp creates it, so remove the empty directory
            # before registering the scratch worktree. The finally still deletes it on every path.
            Path(scratch).rmdir()
            self.git(self.repo, "worktree", "add", "--detach", scratch, head)
            added = True
            # The probe reads origin/main in its own scratch worktree, never in the task tree: the fetch and
            # the trial merge below cannot move the head the pull request points at.
            self.git(scratch, "-c", "core.sshCommand=ssh -F /dev/null", "fetch", "--quiet",
                     "origin", "main")
            try:
                self.git(scratch, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                         "merge", "--no-edit", "origin/main")
            except Refused:
                conflicts = [p for p in self.git(scratch, "diff", "--name-only", "--diff-filter=U").splitlines()
                             if p.strip()]
                try:
                    self.git(scratch, "merge", "--abort")
                except Refused:
                    pass
                return conflicts
            return []
        except (Refused, OSError) as exc:
            # Every probe call sits inside this guard, not just the fetch: a worktree that cannot be added, a
            # rev-parse or unmerged-path diff that fails, or a full disk has observed nothing, so it reports
            # unknown (None) instead of a conflict the probe never saw.
            self.log("merge.trial_merge_unavailable", error=str(exc))
            return None
        finally:
            if scratch and not added:
                shutil.rmtree(scratch, ignore_errors=True)
            elif scratch:
                try:
                    self.git(self.repo, "worktree", "remove", "--force", scratch)
                except (Refused, OSError) as exc:
                    self.log("merge.trial_merge_cleanup_failed", tree=scratch, error=str(exc))
                    self._drop_trial_worktree(scratch)
                else:
                    # A git wrapper that reports success without deleting the real scratch directory (test
                    # fakes do) must not leak the directory; rmtree is a no-op when remove already deleted it.
                    shutil.rmtree(scratch, ignore_errors=True)

    def _sweep_trial_worktrees(self):
        """Reclaim scratch worktrees a killed probe left registered in the shared repository."""
        try:
            listing = self.git(self.repo, "worktree", "list", "--porcelain")
        except (Refused, OSError) as exc:
            self.log("merge.trial_merge_sweep_failed", error=str(exc))
            return
        stale = []
        now = time.time()
        for line in str(listing).splitlines():
            if not line.startswith("worktree "):
                continue
            path = line[len("worktree "):].strip()
            if not Path(path).name.startswith("sofa-trial-merge-"):
                continue
            try:
                age = now - Path(path).stat().st_mtime
            except OSError:
                age = None
            # An hour keeps a concurrently running probe safe while still reclaiming killed runs.
            if age is None or age > 3600:
                stale.append(path)
        for path in stale:
            shutil.rmtree(path, ignore_errors=True)
        if stale:
            try:
                self.git(self.repo, "worktree", "prune")
            except (Refused, OSError) as exc:
                self.log("merge.trial_merge_sweep_failed", error=str(exc))

    def _drop_trial_worktree(self, scratch):
        """Delete a scratch worktree after git refused to remove it, and prune its stale registration."""
        shutil.rmtree(scratch, ignore_errors=True)
        try:
            self.git(self.repo, "worktree", "prune")
        except (Refused, OSError) as exc:
            self.log("merge.trial_merge_prune_failed", tree=scratch, error=str(exc))

    def conflict_cursor(self, task, m, tree, conflicts, number):
        """Record a conflict with main and route to the resolver turn, or park it at the round cap.

        A conflict is a state, not a dead end: record it machine-readably and hand the conflicted paths to
        the resolver turn, whose resolution re-enters review. Parking here threw away a whole implement/review
        cycle for a conflict the next integration would reproduce. conflict_cursor is the writer of the
        conflict record for both entry points: merge()'s integration path and the forge-refusal probe route
        through it, so the record keys, the round cap and the park behaviour have one definition. The only
        other assignment is resolve_conflict's unresolvable outcome, which amends the stored record with
        outcome "rejected" and rejected_head before the reset."""
        impl = m.setdefault("impl", {})
        prior_round = int((impl.get("merge_conflict") or {}).get("round") or 0)
        # Provenance is read fresh on every attempt, so a parked record never pairs this attempt's paths with
        # an earlier round's base/ours/theirs.
        record = {"paths": list(conflicts),
                  "base": self.git(tree, "merge-base", "HEAD", "origin/main"),
                  "ours": self.git(tree, "rev-parse", "HEAD"),
                  "theirs": self.git(tree, "rev-parse", "origin/main")}
        if prior_round >= CONFLICT_ROUNDS:
            # A conflict that outlived the resolver rounds on an unchanged main needs a person. If main moved
            # since that conflict was recorded, give the resolver one fresh round against the new base instead
            # of parking a conflict whose inputs no longer exist. Main advances constantly (the runner stores
            # its own snapshots on main), so a new main tip alone is not a fresh conflict input: only a change
            # to one of the conflicted paths can change the hunks the resolver failed on.
            try:
                latest_theirs = self.git(tree, "rev-parse", "origin/main")
            except Refused:
                latest_theirs = None
            previous_theirs = (impl.get("merge_conflict") or {}).get("theirs")
            changed_paths = []
            if latest_theirs and previous_theirs and latest_theirs != previous_theirs:
                try:
                    changed_paths = [p for p in self.git(tree, "diff", "--name-only",
                                                         previous_theirs, latest_theirs, "--",
                                                         *conflicts).splitlines()
                                     if p.strip() and p.strip() in conflicts]
                except Refused:
                    # Fail closed: an unmeasurable staleness check is not evidence that the conflicted paths
                    # changed. The cap parks the conflict instead of granting paid rounds indefinitely.
                    changed_paths = []
            if changed_paths:
                self.log("implement.merge_conflict_fresh_base", issue=task["id"],
                         old_theirs=previous_theirs, new_theirs=latest_theirs, paths=changed_paths)
                prior_round = 0
            else:
                # The same conflict survived the resolver's rounds: no further turn can reconcile it, so stop
                # with the conflict named instead of spending another merge/review cycle. The record stays so
                # the operator (and a resumed run) can read what actually conflicted.
                impl["merge_conflict"] = {**record, "round": prior_round}
                m["park_reason"] = ("unresolvable merge conflict with main after %d round(s): %s"
                                    % (prior_round, ", ".join(conflicts)))
                self.comment(number, "Sofa could not reconcile the conflict with main in "
                             + ", ".join(conflicts) + " after %d resolution round(s). A person must decide."
                             % prior_round)
                self.log("implement.merge_conflict_parked", issue=task["id"], paths=list(conflicts),
                         round=prior_round)
                return self.project_validate(task, m, None, parked=True)
        impl["merge_conflict"] = {**record, "round": prior_round + 1}
        self.comment(number, "Sofa hit a merge conflict with main in " + ", ".join(conflicts)
                     + ". A resolution turn reconciles these paths and the result returns for review.")
        self.log("implement.merge_conflict", issue=task["id"], paths=list(conflicts),
                 round=prior_round + 1)
        return self.project_validate(task, m, CONFLICT)

    @staticmethod
    def _conflict_ranges(diff):
        """The new-side line ranges of one unified diff, used to window real file contents around hunks."""
        ranges = []
        for match in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", diff or "", re.M):
            start = int(match.group(1))
            count = int(match.group(2) or 1)
            ranges.append((max(1, start), max(1, start) if count <= 0 else start + count - 1))
        return ranges

    @staticmethod
    def _content_excerpts(text, ranges, *, radius=CONFLICT_CONTEXT_LINES,
                          limit=CONFLICT_SOURCE_CHAR_LIMIT):
        """Exact line slices of `text` for the conflict resolver.

        A file within the budget arrives complete so a whole-file replacement is possible. A larger file
        arrives as merged line windows around each diff hunk, keeping each slice an exact substring of the
        real file so a model-provided `old` still matches once.
        """
        if not text:
            return []
        lines = text.splitlines(keepends=True)
        if not lines:
            return []
        if len(text) <= limit:
            return [{"start": 1, "end": len(lines), "complete": True, "text": text}]
        if not ranges:
            ranges = [(1, min(len(lines), 60))]
        windows = []
        for start, end in ranges:
            low, high = max(1, start - radius), min(len(lines), end + radius)
            if low <= high:
                windows.append((low, high))
        merged = []
        for low, high in sorted(windows):
            if merged and low <= merged[-1][1] + 1:
                merged[-1] = (merged[-1][0], max(merged[-1][1], high))
            else:
                merged.append((low, high))
        excerpts, left = [], limit
        for low, high in merged:
            chunk = "".join(lines[low - 1:high])
            if len(chunk) > left:
                if excerpts:
                    break
                chunk = chunk[:left]
            excerpts.append({"start": low, "end": high, "complete": low == 1 and high == len(lines),
                             "text": chunk})
            left -= len(chunk)
            if left <= 0:
                break
        return excerpts

    def _raw_conflict_git(self, tree, *args):
        """Exact git stdout for reading file blobs; None when the tree/git cannot answer so callers fall back."""
        if not Path(tree).is_dir():
            return None
        try:
            proc = subprocess.run(
                ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
                 "-C", str(tree), *[str(arg) for arg in args]],
                capture_output=True, text=True, errors="replace")
        except (OSError, subprocess.SubprocessError):
            return None
        return proc.stdout if proc.returncode == 0 else None

    def _conflict_text(self, tree, revision, path):
        if not revision:
            return ""
        raw = self._raw_conflict_git(tree, "show", "%s:%s" % (revision, path))
        if raw is not None:
            return raw
        try:
            return str(self.git(tree, "show", "%s:%s" % (revision, path)))
        except Refused:
            return ""

    def conflict_related_paths(self, tree, base, ours, paths):
        """Branch-added modules that a conflicted file imports after a code extraction.

        A branch that split one module into helpers leaves git only the original file as conflicted;
        main's changes must land in the extracted modules, so the resolver may edit those too.
        Only modules changed on the branch since the merge base are included, never unrelated files.
        """
        if not (base and ours):
            return []
        try:
            changed = {line.strip() for line in self.git(
                tree, "diff", "--name-only", base, ours).splitlines() if line.strip()}
        except Refused:
            changed = set()
        if not changed:
            return []
        related = []
        seen = {str(path) for path in paths}
        queue = list(seen)
        while queue:
            current = queue.pop(0)
            if not current.endswith(".py"):
                continue
            text = self._conflict_text(tree, ours, current)
            if not text:
                continue
            try:
                parsed = ast.parse(text)
            except SyntaxError:
                continue
            for node in ast.walk(parsed):
                if not isinstance(node, ast.ImportFrom) or not node.level:
                    continue
                names = [node.module] if node.module else [alias.name for alias in node.names]
                parent = PurePosixPath(current).parent
                for _ in range(node.level - 1):
                    parent = parent.parent
                for name in names:
                    if not name:
                        continue
                    target = (parent / PurePosixPath(*name.split("."))).as_posix() + ".py"
                    if target in seen or target not in changed:
                        continue
                    if not (Path(tree) / target).is_file():
                        continue
                    seen.add(target)
                    related.append(target)
                    queue.append(target)
        return related

    def _conflict_contents(self, tree, ours, theirs, paths, diffs):
        contents = {}
        for path in paths:
            fp = Path(tree) / path
            try:
                ours_text = (fp.read_bytes().decode("utf-8", "replace")
                             if fp.is_file() and not fp.is_symlink() else None)
            except OSError:
                ours_text = None
            if ours_text is None:
                ours_text = self._conflict_text(tree, ours, path)
            theirs_text = self._conflict_text(tree, theirs, path)
            pair = diffs.get(path) or {}
            contents[path] = {
                "ours": self._content_excerpts(ours_text, self._conflict_ranges(pair.get("base_ours"))),
                "theirs": self._content_excerpts(theirs_text,
                                                 self._conflict_ranges(pair.get("base_theirs"))),
            }
        return contents

    @staticmethod
    def _conflict_attempt(out, conflict, paths, ours, theirs):
        edits = []
        raw_edits = out.get("edits") if isinstance(out.get("edits"), list) else []
        for edit in raw_edits[:8]:
            if isinstance(edit, dict) and edit.get("path"):
                edits.append({"path": str(edit["path"]),
                              "old": str(edit.get("old") or "")[:240],
                              "new": str(edit.get("new") or "")[:240]})
        reason = str(out.get("reason") or out.get("note") or "")
        return {"round": conflict.get("round"), "head": str(ours or ""),
                "theirs": str(theirs or ""), "paths": list(paths),
                "outcome": str(out.get("outcome") or ""), "reason": reason[:600],
                "edits": edits}

    @staticmethod
    def _normalized_reason(value):
        return " ".join(str(value or "").lower().split())

    def _repeated_unresolvable(self, history, attempt):
        if attempt.get("outcome") != "unresolvable":
            return False
        reason = self._normalized_reason(attempt.get("reason"))
        return any(prev.get("outcome") == "unresolvable"
                   and prev.get("paths") == attempt.get("paths")
                   and prev.get("head") == attempt.get("head")
                   and prev.get("theirs") == attempt.get("theirs")
                   and self._normalized_reason(prev.get("reason")) == reason
                   for prev in history if isinstance(prev, dict))

    @staticmethod
    def _is_store_snapshot_path(path):
        """True when a conflicted path is live store snapshot data, not source code."""
        from .store_commit import SCOPE
        return any(str(path).startswith(prefix) for prefix in SCOPE)

    def resolve_conflict(self, task, m):
        """Resolve the conflict main brought in, then return the change to review.

        The turn sees the three-way diffs and exact source windows from both conflicted sides, plus any
        previous attempts, so it can replace a conflicting method or whole file instead of guessing from
        diffs. The turn is confined to the recorded conflicted paths, so it cannot "fix" a file main never
        touched. A resolution is written, committed, re-checked and pushed before review re-runs: merging it
        directly would ship a change no reviewer has seen. An unresolvable turn preserves the branch and
        retries within the conflict round cap without charging implementation corrections or resetting it."""
        impl = m.setdefault("impl", {})
        conflict = impl.get("merge_conflict") or {}
        paths = [str(p) for p in conflict.get("paths") or [] if p]
        # A legacy conflict record may contain only live-store snapshot paths. Those are not code:
        # retrying integrate_main resolves them automatically by taking main's snapshot.
        if paths and all(self._is_store_snapshot_path(path) for path in paths):
            self.log("implement.merge_conflict_store_only", issue=task["id"], paths=paths)
            return self.merge(task, m)
        need(paths, "no conflicted paths recorded to resolve")
        tree = self.tree_of(m)
        base, ours, theirs = conflict.get("base"), conflict.get("ours"), conflict.get("theirs")
        related = self.conflict_related_paths(tree, base, ours, paths)
        allowed = [*paths, *[p for p in related if p not in paths]]
        diffs = {p: {"base_ours": self.git(tree, "diff", base, ours, "--", p),
                     "base_theirs": self.git(tree, "diff", base, theirs, "--", p),
                     "ours_theirs": self.git(tree, "diff", ours, theirs, "--", p)} for p in allowed}
        history = [entry for entry in (impl.get("merge_conflict_history") or [])
                   if isinstance(entry, dict)]
        context = dict(task=task["id"], title=task["title"], description=task["description"],
                       round=conflict.get("round"), base=base, ours=ours, theirs=theirs,
                       conflicts=paths, related_paths=related, editable_paths=allowed, diffs=diffs,
                       contents=self._conflict_contents(tree, ours, theirs, allowed, diffs),
                       previous_attempts=history, previous_rejected_head=conflict.get("rejected_head"),
                       outcomes=["resolved", "rework", "unresolvable"], contract=CONFLICT_CONTRACT)
        head = self.git(tree, "rev-parse", "HEAD")
        if ours and head != ours:
            # A prior run already committed the resolution and only the cursor write was lost: replaying the turn
            # would apply stale 'old' substrings to a tree that no longer matches them, so resume at the checks.
            # HEAD != ours alone identifies that commit: the conflicted merge is aborted in integrate_main and no
            # other step holds this cursor, so also requiring a written impl["head"] missed the earlier crash.
            self.log("implement.merge_conflict_resume", issue=task["id"], head=head, ours=ours)
        else:
            out, run = self.model_turn(task, CONFLICT, context, process="validate-and-merge")
            self.finalize(run, out)
            self.log("implement.merge_conflict_turn", issue=task["id"], outcome=out.get("outcome"), paths=paths)
            attempt = self._conflict_attempt(out, conflict, paths, ours, theirs)
            repeated = self._repeated_unresolvable(history, attempt)
            impl["merge_conflict_history"] = [*history, attempt][-CONFLICT_HISTORY_LIMIT:]
            if out.get("outcome") == "unresolvable":
                reason = str(out.get("reason") or out.get("note")
                             or "resolver could not reconcile the hunks")
                number = (impl.get("pull_request") or {}).get("number")
                if repeated:
                    # The same resolver answer failed twice on the same heads and paths: another paid turn
                    # would only repeat it. Park the conflict for a person with the branch and history kept.
                    round_number = int(conflict.get("round") or 1)
                    impl["merge_conflict"] = {**conflict, "paths": list(paths), "round": round_number}
                    m["park_reason"] = ("unresolvable merge conflict with main after %d round(s): %s"
                                        % (round_number, ", ".join(paths)))
                    self.comment(number, "Sofa could not reconcile the conflict with main in "
                                 + ", ".join(paths) + " after %d resolution round(s). A person must decide."
                                 % round_number)
                    self.log("implement.merge_conflict_parked", issue=task["id"], paths=list(paths),
                             round=round_number, repeated=True)
                    return self.project_validate(task, m, None, parked=True)
                # A conflict is integration mechanics, not a bad implementation: preserve the branch and let
                # the normal conflict round cap retry once with this attempt's full source context/history.
                # No implementation correction is charged and nothing is pushed or reset.
                self.log("implement.merge_conflict_retry", issue=task["id"], paths=list(paths),
                         round=conflict.get("round"), reason=reason[:300])
                self.comment(number, "Sofa's merge resolver could not reconcile the conflict with main in "
                             + ", ".join(paths) + "; the branch is preserved and the conflict is retried "
                             "with full source context and prior attempt history.")
                return self.project_validate(task, m, MERGE)
            if out.get("outcome") != "resolved":
                return self.send_to_rework(task, m, "merge conflict not resolved: "
                                           + str(out.get("reason") or out.get("note")
                                                 or "resolver asked for rework")[:400])
            edited = self.apply_resolution(tree, allowed, out.get("edits") or [])
            if edited:
                self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost", "commit", "-m",
                         "Resolve the conflict with main in " + ", ".join(edited))
                # Actually merge main now so the checks and review run on the complete merged tree. Committing
                # the resolution on top of the branch without main's non-conflicting changes made checks fail
                # on modules/files main introduced (and re-conflicted later). Restore the resolved paths over
                # any remaining conflict hunks, then commit the merge.
                try:
                    self.merge_main_after_resolution(tree, allowed)
                except Refused as exc:
                    self.log("implement.merge_after_resolution_failed", issue=task["id"], error=str(exc)[:200])
                    return self.send_to_rework(task, m, "merge with main failed after resolution: " + str(exc)[:400])
            else:
                # No edit landed on a recorded conflicted path: an empty commit would hide that, so the round
                # cap in merge() is what stops a resolver that keeps changing nothing.
                self.log("implement.merge_conflict_no_edit", issue=task["id"], paths=paths)
        report = self.run_checks(tree)
        impl["merge_check"] = report
        if not report["passed"]:
            reason = "checks failed after resolving the conflict: " + self.diagnostics(report)
            # Conflict resolution is integration mechanics, not an implementation correction. Keep the
            # resolved worktree and route the failing check to implementation without charging the item
            # correction budget (and never clean the branch up as a capped rework would).
            impl["head"] = self.git(tree, "rev-parse", "HEAD")
            impl["last_correction"] = reason[:500]
            self.log("implement.merge_conflict_checks_failed", issue=task["id"], reason=reason[:300])
            self.comment((impl.get("pull_request") or {}).get("number"),
                         "Sofa resolved the conflict with main but the checks failed: "
                         + self.diagnostics(report) + ". It is returned to implementation.")
            return self.project_validate(task, m, "implement")
        # A conflict resolution merges main into the branch and can add cases from main, so refresh the
        # collected inventory at the resolved head. Otherwise the next reviewer compares an old count
        # against the head's discovery and keeps rejecting the same stale measurement.
        impl["test_inventory"] = self.test_inventory(tree)
        impl["test_inventory_revision"] = self.test_inventory_revision(tree)
        impl["head"] = self.git(tree, "rev-parse", "HEAD")
        self.push_branch(tree, m)
        # If an operator already approved merging this task as-is through the current review gate, do not
        # re-enter review where the same gating finding would demand the same approval again. The conflict
        # resolution passed the full project checks; return directly to merge so the approved change can land.
        decision = m.get("decision") or {}
        review = impl.get("adversarial_review") or {}
        if (m.get("operator_merge_approved")
                or (review.get("decision") == "gate" and decision.get("state") == "approved"
                    and decision.get("resume") == MERGE and decision.get("queue") == "pull-request")):
            self.log("implement.merge_conflict_approved_gate", issue=task["id"], gate=decision.get("id"))
            return self.project_validate(task, m, MERGE)
        return self.project_validate(task, m, "risk-audit")

    def verify_main_preserved(self, tree, before, merged, resolved_paths=()):
        """Refuse a merge result that dropped main's changes outside the resolver-owned paths.

        The merged head must contain origin/main, and every path main changed since the merge base that the
        branch did not also touch (and that is not a recorded conflicted path) must match origin/main in the
        result. This catches a bad resolution or an over-broad ``-X ours`` without rejecting a clean merge
        where both sides legitimately changed different hunks of the same file.
        """
        main = self.git(tree, "rev-parse", "origin/main")
        try:
            self.git(tree, "merge-base", "--is-ancestor", main, merged)
        except Refused as exc:
            raise Refused("merge result does not contain origin/main: " + str(exc)) from exc
        base = self.git(tree, "merge-base", before, main)
        main_paths = {p.strip() for p in self.git(
            tree, "diff", "--name-only", "--no-renames", base, main).splitlines() if p.strip()}
        branch_paths = {p.strip() for p in self.git(
            tree, "diff", "--name-only", "--no-renames", base, before).splitlines() if p.strip()}
        resolved = {str(p) for p in resolved_paths or ()}
        # One tree diff, not a git process per candidate path: main advances with thousands of live store
        # snapshot paths, and per-path probing made a merge spend minutes spawning diffs.
        merged_paths = {p.strip() for p in self.git(
            tree, "diff", "--name-only", "--no-renames", main, merged).splitlines() if p.strip()}
        dropped = sorted((main_paths - resolved - branch_paths) & merged_paths)
        if dropped:
            raise Refused("merge dropped or rewrote main changes outside resolved paths: "
                          + ", ".join(dropped))

    def merge_main_after_resolution(self, tree, paths):
        """Complete the real merge with origin/main after the resolver committed its resolution.

        The conflict handle carries three-way diffs; the resolver edits the conflicted paths on top of the
        branch. The rest of main's changes (including new modules and tests) still belong in the merged tree.
        A normal merge first proves no unexpected conflict appeared; if the same recorded paths still conflict,
        abort and merge with ``-X ours`` so main's non-conflicting changes survive while the resolver's
        already-committed hunk resolution wins only where the two sides actually conflict. Never replace the
        whole conflicted file with ours: that silently drops every main change in the same file.
        """
        self.git(tree, "-c", "core.sshCommand=ssh -F /dev/null", "fetch", "--quiet", "origin", "main")
        before = self.git(tree, "rev-parse", "HEAD")
        self.clear_untracked_store_snapshots(tree)
        try:
            self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                     "merge", "--no-edit", "origin/main")
        except Refused:
            unmerged = {line.strip() for line in self.git(
                tree, "diff", "--name-only", "--diff-filter=U").splitlines() if line.strip()}
            store_conflicts = {path for path in unmerged if self._is_store_snapshot_path(path)}
            if store_conflicts:
                # Live-store snapshots are not code; keep main's snapshot version.
                resolved = sorted(store_conflicts)
                self.git(tree, "checkout", "--theirs", "--", *resolved)
                self.git(tree, "add", "--", *resolved)
                unmerged -= store_conflicts
            if not unmerged:
                try:
                    self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                             "commit", "--no-edit")
                except Refused as exc:
                    try:
                        self.git(tree, "merge", "--abort")
                    except Refused:
                        pass
                    raise Refused("merge commit after store-snapshot resolution failed: " + str(exc)) from exc
            elif not unmerged <= {str(p) for p in paths}:
                try:
                    self.git(tree, "merge", "--abort")
                except Refused:
                    pass
                raise Refused("unexpected conflict outside resolved paths: " + ", ".join(sorted(unmerged)))
            else:
                try:
                    self.git(tree, "merge", "--abort")
                except Refused:
                    pass
                try:
                    self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                             "merge", "--no-edit", "-X", "ours", "origin/main")
                except Refused as exc:
                    try:
                        self.git(tree, "merge", "--abort")
                    except Refused:
                        pass
                    raise Refused("merge with main failed after resolution: " + str(exc)) from exc
        merged = self.git(tree, "rev-parse", "HEAD")
        try:
            self.verify_main_preserved(tree, before, merged, paths)
        except Refused:
            # Keep the branch on its resolver commit rather than leaving a merge that lost main changes.
            try:
                self.git(tree, "reset", "--hard", before)
            except Refused:
                pass
            raise
        return merged

    def apply_resolution(self, tree, paths, edits):
        """Write the resolver's edits, confined to the recorded conflicted paths, and stage exactly those files.

        The turn's output is untrusted: an edit naming a path main never touched is refused and logged rather
        than written, and `git add -- <written>` replaces `commit -am` so the commit carries only what the
        checks then validate — an unrelated tracked modification or a dropped new file cannot ride along."""
        allowed = {str(p) for p in paths}
        usable = []
        for edit in edits or []:
            if not isinstance(edit, dict) or not edit.get("path"):
                continue
            path = str(edit["path"])
            if path not in allowed:
                self.log("implement.merge_conflict_edit_refused", path=path, paths=sorted(allowed))
                continue
            usable.append({"path": path, "old": str(edit.get("old") or ""), "new": str(edit.get("new") or "")})
        if not usable:
            return []
        # Worker.write takes one list of {path, old, new} edits. Calling it per path as (tree, path, old, new) is
        # the old per-file signature and raised TypeError, so the resolver's first write killed every step.
        self.write(tree, usable)
        written = [edit["path"] for edit in usable]
        self.git(tree, "add", "--", *written)
        return written

    def reanchored_findings(self, findings, impl):
        """The findings with head anchors, reading the head from the worktree when the record has none.

        A tree-only record (a resumed dispatch) still anchors against the tree; a refused `rev-parse` is a
        tree-clamped dispatch with no revision stamp, never a crash in the dispatch step.
        """
        if not findings or not isinstance(findings, dict):
            return findings
        tree = (impl or {}).get("tree")
        head = (impl or {}).get("head")
        if tree and not head:
            try:
                head = self.git(tree, "rev-parse", "HEAD")
            except Refused:
                head = None
        return reanchor(findings, tree, head)

    def send_to_polish(self, task, m):
        """Only minor/trivial findings: fix them, re-run the project checks, merge — with no new review.

        Polish is the closing pass of a review that already passed, not another submission loop, so it does
        not consume or check the correction budget. If the polish edit then fails the checks, the ordinary
        correction path charges that failure against the budget (and a task already at its cap parks there) —
        but a review that said LGTM with minor findings must not be parked before the implementer gets to
        make that final edit.
        """
        impl = m.setdefault("impl", {})
        m["operator_merge_approved"] = None
        review = impl.get("adversarial_review") or {}
        # Polish only the findings that still need work: a re-stated one already fixed is not a reason to edit.
        findings = review["open"] if "open" in review else (review.get("findings") or {})
        impl["polish"] = {k: f for k, f in findings.items() if f.get("severity") in ("minor", "trivial")}
        impl["review_findings_to_address"] = self.reanchored_findings(impl["polish"], impl)
        # The polish instruction replaces any earlier correction text; explicit null clears the stored one.
        impl["last_correction"] = None
        self.log("implement.polish", issue=task["id"], findings=sorted(impl["polish"]))
        return self.project_validate(task, m, "implement")

    def send_to_rework(self, task, m, reason):
        impl = m.setdefault("impl", {})
        m["operator_merge_approved"] = None
        # A full resubmit re-reviews; clear any earlier polish intent with an explicit null so the RFC merge
        # patch removes it from storage (a dropped key would leave the old polish routing to merge).
        impl["polish"] = None
        findings = impl.get("review_findings_to_address") or {}
        if findings:
            # Anchor before the implementer reads them: a previous round's line drifts once this task commits.
            impl["review_findings_to_address"] = self.reanchored_findings(findings, impl)
        n = impl.get("corrections", 0) + 1
        limit = self.correction_limit(m)
        impl["corrections"], impl["last_correction"] = n, reason[:500]
        self.log("implement.rework", issue=task["id"], round=n, limit=limit, reason=reason)
        if n > limit:
            question = (f"Rework correction limit {limit} reached for {task.get('id')}. "
                        f"Resume cursor: implement. Last rejection: {reason[:900]}. "
                        "The branch and pull request are preserved. Approve with operator direction to "
                        "resume implementation, or deny to park the task.")
            if self.request_referee(task, m, {"kind": "rework_limit",
                                               "reason": f"Rework correction limit {limit} reached: {reason[:1300]}",
                                               "resume": "implement"}):
                return self.project(task, m, "referee")
            self.open_operator_gate(task, m, question, "implement", queue=QUEUE)
            return self.project_validate(task, m, None, gated=True)
        return self.project_validate(task, m, "implement")

    def escalate_review(self, task, m, question, run, reason, kind):
        """Route a review escalation through the referee before a human gate."""
        if self.request_referee(task, m, {"kind": kind, "reason": str(reason)[:1500],
                                           "resume": "implement"}):
            return self.project(task, m, "referee")
        return self.open_gate(task, m, question, run)

    def open_gate(self, task, m, question, run):
        policy = dict(owner=self.op["owner"], gate_seconds=GATE_SECONDS)
        open_decision(self.store, task, run or "review", question, policy, "pull-request", MERGE)
        return self.project_validate(task, m, None, gated=True)

    def store_metadata(self, task, m):
        """The issue metadata as an RFC 7386 merge patch against what the store already holds.

        A metadata update merges key-by-key, so dropping a key from the Python dict left the stored value behind
        and a later implement correction chased a finding the review had already accepted. Removed keys are sent
        as explicit nulls here instead. The store read is best-effort: an item with no stored record yet gets the
        plain payload, which is what creates it."""
        current = {**(task.get("metadata") or {}), "sofa": m}
        try:
            stored = (self.store.issue(task["id"]) or {}).get("metadata") or {}
        except (KeyError, AttributeError):
            # No stored record yet, or a store double without an `issue` read: the plain payload creates it.
            return current
        except Exception as exc:
            # A transient store fault must not silently degrade to a key-by-key merge that keeps removed
            # keys; fail closed so the caller retries rather than persisting stale routing.
            self.log("implement.metadata_read_failed", issue=task["id"], error=str(exc))
            raise
        return metadata_patch(stored, current)

    def project_validate(self, task, m, nxt, *, parked=False, gated=False):
        if gated:
            m["next_step"], add = "human-gate", {"sofa:waiting"}
        elif parked or nxt is None:
            m["next_step"], add = "parked", {"sofa:q-failed-work"}
            self.abandon_pull_request(task, m)
        elif nxt == "implement":
            m["next_step"], add = "implement", {"sofa:q-ready-for-implementation", "sofa:next-implement"}
        else:
            m["next_step"], add = nxt, {"sofa:q-pull-request", "sofa:next-" + nxt}
        # The add set is authoritative: a cursor label absent from it is removed, and a label present in both is
        # named in the add payload again (an idempotent re-add). Both formulas send the set difference, so the net
        # label state is the same — the old line left such a label untouched only because it appeared in neither
        # payload; this one names it, which is equivalent and states the projection's intent.
        remove = set(cursor_labels(task)) - add
        task["metadata"]["sofa"] = m
        self.store.update(task["id"], metadata=self.store_metadata(task, m), add=sorted(add - remove),
                          remove=sorted(remove - add), set={"assignee": None, "status": "open"},
                          guard={"assignee": ACTOR, "status": "in_progress"},
                          priority=0 if nxt == "implement" else None)
        return m["next_step"]

    def close_item(self, task, m, reason):
        m["next_step"] = "closed-successful"
        # Remove only labels the issue actually carries: bd fails on removing an absent one.
        remove = (set(cursor_labels(task)) | {"sofa:waiting"}) & set(task.get("labels", []))
        task["metadata"]["sofa"] = m
        self.store.update(task["id"], metadata=self.store_metadata(task, m), remove=sorted(remove),
                          set={"assignee": None, "status": "open"},
                          guard={"assignee": ACTOR, "status": "in_progress"})
        self.store.close(task["id"], reason)
        self.complete_parent(task, m)

    def complete_parent(self, task, m):
        """When the last of an entry's planned tasks closes, close the work item too: otherwise the entry
        lingers open, `completed` under-counts, and a dependent that waits on the entry never unblocks."""
        parent = m.get("parent")
        if not parent:
            return None
        try:
            entry = self.store.issue(parent)
        except Exception as exc:
            self.log("implement.parent_check_failed", issue=parent, error=str(exc))
            return None
        planned = (entry.get("metadata", {}).get("sofa") or {}).get("planned_tasks") or []
        if not planned or entry["status"] == "closed":
            return None
        if any(self.store.issue(child)["status"] != "closed" for child in planned):
            return None
        self.store.close(parent, f"All {len(planned)} planned tasks completed (last {task['id']})")
        self.log("implement.entry_completed", issue=parent, tasks=len(planned), last=task["id"])
        return parent

    def cleanup(self, m):
        """Remove the task's worktree and branch once the change needs no further work."""
        impl = m.setdefault("impl", {})
        tree, branch = impl.get("tree"), impl.get("branch")
        if tree and Path(tree).is_dir():
            try:
                self.git(self.repo, "worktree", "remove", "--force", str(tree))
            except Refused as exc:
                self.log("merge.worktree_remove_failed", tree=str(tree), error=str(exc))
        if branch:
            try:
                self.git(self.repo, "branch", "-D", branch)
            except Refused as exc:
                self.log("merge.branch_delete_failed", branch=branch, error=str(exc))
        impl["tree"] = None

    def integrate_main(self, tree):
        """Bring the branch up to date with main before merging. Returns (changed, conflicting paths). A clean
        integration is re-checked and pushed; a conflict is aborted and its paths returned, so the resolver
        turn can reconcile them — a rework on the old base would reproduce the same conflict."""
        self.git(tree, "-c", "core.sshCommand=ssh -F /dev/null", "fetch", "--quiet", "origin", "main")
        before = self.git(tree, "rev-parse", "HEAD")
        self.clear_untracked_store_snapshots(tree)
        try:
            self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                     "merge", "--no-edit", "origin/main")
        except Refused:
            conflicts = [line.strip() for line in self.git(
                tree, "diff", "--name-only", "--diff-filter=U").splitlines() if line.strip()]
            if not conflicts:
                raise
            code_conflicts = [path for path in conflicts if not self._is_store_snapshot_path(path)]
            store_conflicts = [path for path in conflicts if self._is_store_snapshot_path(path)]
            if code_conflicts:
                try:
                    self.git(tree, "merge", "--abort")
                except Refused:
                    pass
                return False, code_conflicts
            try:
                # Live-store snapshot conflicts are not code: main's snapshot wins, and the
                # merge is committed without sending hundreds of store files to the resolver.
                self.git(tree, "checkout", "--theirs", "--", *store_conflicts)
                self.git(tree, "add", "--", *store_conflicts)
                self.git(tree, "-c", "user.name=Sofa", "-c", "user.email=runner@localhost",
                         "commit", "--no-edit")
            except Refused as exc:
                try:
                    self.git(tree, "merge", "--abort")
                except Refused:
                    pass
                raise Refused("store-snapshot conflict auto-resolution failed: " + str(exc)) from exc
        merged = self.git(tree, "rev-parse", "HEAD")
        if merged != before:
            try:
                self.verify_main_preserved(tree, before, merged)
            except Refused:
                try:
                    self.git(tree, "reset", "--hard", before)
                except Refused:
                    pass
                raise
        return merged != before, []

    def push_branch(self, tree, m):
        """Update the pull request's branch after integrating main; the forge merges that head."""
        branch = (m.get("impl") or {}).get("branch")
        need(branch, "no branch to push")
        # The shared publish helper leases the commit the remote actually holds, so a fresh worktree without a
        # remote-tracking ref (or one whose local view is stale) can still publish, and a concurrent move of the
        # branch still refuses the push.
        self.publish_branch(tree, branch)

    # --- the forge -----------------------------------------------------------------------
    def api(self, remote):
        return forge.api_base(remote)

    def pull_request_state(self, number):
        remote, token = self.remote(), self.forge_token()
        need(remote and token, "review and merge require a forge token")
        data, _ = local_json(self.api(remote) + f"/pulls/{number}",
                             forge.headers(remote, token), None, 60)
        return data

    def merge_pull_request(self, task, number):
        remote, token = self.remote(), self.forge_token()
        self.forge_unavailable = not (remote and token)
        if self.forge_unavailable:
            # No forge access is not a transient merge refusal. Report non-mergeable so merge()'s
            # local trial-merge probe still classifies a real conflict, and never build an API URL
            # from a None remote (that raised TypeError before the refusal was read).
            self.log("merge.forge_unavailable", issue=task["id"], number=number)
            return False
        method, path, payload = forge.merge_request(remote, number)
        try:
            local_json(self.api(remote) + path, forge.headers(remote, token),
                       payload, 120, allow_empty=True, method=method)
        except HTTPError as exc:
            body = refusal_body(exc)
            self.log("merge.refused", issue=task["id"], number=number, code=exc.code, body=body[:200])
            if merge_refusal_transient(exc.code, body):
                # A momentarily busy forge ("Please try again later") is not a conflict: retry the merge step so
                # the implementation is not thrown away. The phrase "temporarily unavailable" routes the step to
                # a transient retry rather than a fatal hold.
                raise Refused("forge merge is temporarily unavailable and will be retried: HTTP %s %s"
                              % (exc.code, body[:160])) from exc
            if exc.code in forge.merge_not_mergeable_codes(remote):
                return False
            raise Refused(f"forge refused the merge: HTTP {exc.code} {body[:200]}") from exc
        return True

    def store_commit_helper(self):
        """The store-commit helper when this revision ships it, else None.

        A revision with no helper keeps today's behaviour. A helper that exists but fails
        to import disables the recovery, so that condition is logged under its own event
        instead of being reported as an ordinary merge divergence.
        """
        try:
            return importlib.import_module(".store_commit", __package__)
        except ModuleNotFoundError as exc:
            if str(exc.name or "").endswith("store_commit"):
                return None
            self.log("merge.store_helper_import_failed", error=str(exc))
            return None
        except ImportError as exc:
            self.log("merge.store_helper_import_failed", error=str(exc))
            return None

    def store_only_ahead(self, helper):
        """Whether every local path ahead of origin/main is inside store_commit.SCOPE.

        The probe is conservative: no helper, no scope, no commits or an unreadable git
        answer all return False, so a real divergence keeps today's failure path. Rename
        detection is disabled so a move out of scope still lists its source path.
        """
        scope = getattr(helper, "SCOPE", None)
        if not scope:
            return False
        try:
            # Count commits rather than formatting an empty log line: `--format=` prints a
            # whitespace-only line per commit, which a strip() would read as no commits ahead.
            ahead = str(self.git(self.repo, "rev-list", "--count", "origin/main..HEAD")).strip()
            if not ahead.isdigit() or int(ahead) == 0:
                return False
            # Three-dot diffs against the merge base: a two-dot diff also lists origin/main's
            # own changes, so merged non-store work would block the store-only recovery.
            listing = self.git(self.repo, "diff", "--name-only", "--no-renames", "origin/main...HEAD")
        except Refused:
            return False
        paths = [line.strip() for line in str(listing).splitlines() if line.strip()]
        if not paths:
            return False

        def inside(path):
            for prefix in scope:
                prefix = str(prefix)
                if path == prefix or path.startswith(prefix.rstrip("/") + "/"):
                    return True
            return False

        return all(inside(path) for path in paths)

    def rebase_in_progress(self):
        """Whether the checkout carries a stopped rebase from a failed sync."""
        for name in ("rebase-merge", "rebase-apply"):
            try:
                path = self.git(self.repo, "rev-parse", "--git-path", name)
            except Refused:
                continue
            if not path:
                continue
            # git answers --git-path relative to its own working directory (the checkout root), while
            # Path.exists() resolves against the process CWD: anchor a relative answer to the checkout, else
            # the abort hint is silently dropped whenever the process runs outside the project checkout.
            resolved = Path(path)
            if not resolved.is_absolute():
                resolved = Path(self.repo) / resolved
            if resolved.exists():
                return True
        return False

    def refresh_main(self):
        """Fast-forward the project checkout so the next task's worktree branches from the merged revision."""
        try:
            self.git(self.repo, "-c", "core.sshCommand=ssh -F /dev/null", "fetch", "--quiet", "origin", "main")
        except Refused as exc:
            self.log("merge.main_refresh_failed", error=str(exc))
            return
        try:
            self.git(self.repo, "merge", "--ff-only", "origin/main")
            return
        except Refused as exc:
            helper = self.store_commit_helper()
            if helper is not None and self.store_only_ahead(helper):
                sync = getattr(helper, "sync", None)
                if sync is not None:
                    try:
                        sync(self.repo)
                    except Exception as sync_exc:
                        note = str(sync_exc)
                        if self.rebase_in_progress():
                            note += " (rebase in progress: run git rebase --abort)"
                        self.log("merge.main_refresh_failed", error=note)
                        return
                    try:
                        self.git(self.repo, "merge", "--ff-only", "origin/main")
                        return
                    except Refused as retry_exc:
                        self.log("merge.main_refresh_failed", error=str(retry_exc))
                        return
            self.log("merge.main_refresh_failed", error=str(exc))
            return

    def test_inventory_revision(self, tree):
        """The revision `test_inventory` collected from: the head the task tree holds.

        The review prompt and the post-resolution refresh both carry this beside the inventory list, because a
        bare list reads as fresh: without the revision a reviewer cannot tell a stale snapshot from a new
        collection, and kept rejecting the same old count. Collection runs in the worktree, so reading the
        tree's HEAD is what names the revision the listed cases were discovered at; promote.py is the only
        consumer, so the roll-forward lives here rather than widening the implement worker's interface."""
        return self.git(tree, "rev-parse", "HEAD")
