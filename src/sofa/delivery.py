"""One explicit, revision-pinned implementation/review transition in a private Chufu experiment."""

import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath

from .candidate_checks import REF, checks_pass, clean, git, run_checks, workspace
from .decisions import offers, open_decision, validate_task
from .gateway import bridge
from diwan import CorrectionLimit, PROJECT_ACTOR, Refused, encode
from .planning import criteria, cursor_labels, edges, need, persist, seq, text
from .sandbox import CAPACITY_PROBE


EDIT = ("edits is an array of {path,old,new}: to change a file that already exists, give a non-empty old that "
        "matches that file exactly once; use an empty old only to create a file that does not yet exist.")
DELIVERY_CONTRACTS = {
    "related-tasks": "Return related (task IDs from supplied relationships) and evidence.",
    "reproduce": "Return decision reproduced or not-reproduced, scenario, expected, observed, and diagnostic_gaps "
                 "(array of text). For reproduced return edits: the minimal test that reproduces the defect, as "
                 "{path,old,new} (empty old creates a new test file); the runner runs the project checks on your "
                 "test: a test that does not fail is not a reproduction. For not-reproduced return edits: [] and "
                 "not_reproduced_kind: missing-information, environment-mismatch or not-in-current-build, naming "
                 "the missing evidence, environment fact or revision fact that prevented reproduction. " + EDIT,
    "protect-tests": "Return verdict protected, protected-after-additions or unprotected-with-reasons; "
                     "guards: one {criterion,path,case,wrong_change,mutation,evidence} per criterion. case is a "
                     "registered unit test name from the supplied inventory, or one your edits add; mutation is a "
                     "{path,old,new} literal edit to production code that must make that case fail (old matches "
                     "exactly once) - a prose description is not a mutation and cannot be proven. old is an "
                     "exact preimage of the merged head text, or an empty old for a new-file edit; a stale "
                     "preimage comes back as a correction, not a skip. The permitted set is the task's "
                     "declared touchpoints plus the new-test allowance. If the inventory already holds a case "
                     "for the criterion, return protected and reference that case instead of adding a duplicate. "
                     "Only new tests may be added to the protected tree. " + EDIT,
    "implement": "Implement only the linked criteria in the permitted files. Return nonempty edits. " + EDIT,
    "referee": "Adjudicate the supplied failure or exception request. Return decision allow_exception, retry or "
               "park; root_cause (concise diagnosis with evidence); allowed_paths (array of repo-relative paths "
               "needed for a narrow exception, empty otherwise); instruction (one actionable sentence). Never "
               "grant paths unrelated to the criteria and never weaken a regression guard.",
    "merge-conflict": "The runner integrated main into this branch and hit a conflict. Return outcome resolved or "
                      "unresolvable, the resolution as edits, and reason. resolved means the resolution is correct "
                      "and complete, so the merge goes to review; unresolvable means this merge cannot be settled "
                      "here, so the runner rejects it, rebases and reschedules the easier task. " + EDIT,
    "verify-done": "Return integrity sensors-intact or sensors-touched and criteria: one "
                   "{id,verdict:pass|fail|unverifiable,evidence} per supplied criterion. The runner computes the "
                   "integrity verdict from the implement diff, so report sensors-intact unless an existing "
                   "acceptance test was edited or deleted; scope is judged by the review, not here.",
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
                          "and reproduces the stored signature.",
}


def digest(value):
    return hashlib.sha256(encode(value).encode()).hexdigest()


def freeze_delivery(settings, capacity, *, owner, local_models=()):
    """Additional operator-owned local deployments, never hosted aliases or paid fallback."""
    from .runner import freeze
    bundles = {}
    for step in DELIVERY_CONTRACTS:
        b = freeze(settings, capacity,
                   process="validate-and-merge" if step in ("adversarial-review", "merge-conflict")
                   else "implement",
                   step=step, gate_owner=text(owner, "decision owner"))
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


SOURCE_CHAR_LIMIT = 200_000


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
        body = subprocess.check_output(["git", "-C", tree, "cat-file", "blob", entry[1]]).decode()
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


def commit_edits(tree, head, edits, scope, *, guards=False):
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
             and (path in scope or path.startswith("test/")), "edit outside scope or duplicate: " + path)
        need(not guards or (path not in current and path.startswith("test/")), "protection may only add new tests")
        if path in current:
            mode, blob = current[path]
            need(mode in ("100644", "100755") and old, "not an editable text blob: " + path)
            data = subprocess.check_output(["git", "-C", tree, "cat-file", "blob", blob]).decode()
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


def check_verification(output, defined, *, executions=None, records=None):
    """Gate the verify-done reply, cross-checked against the criterion records the runner executed.

    ``executions`` maps a criterion id to ``{id, status, exit}`` for what the runner executed; ``records`` is the
    same map under the name the stored check-build records use, so either caller can pass the run behind it.
    ``None`` means the caller holds no run records at all. A ``pass`` on an ``executable`` criterion then needs a
    record with ``status == "executed"`` and ``exit == 0``: a missing mapping, a missing record and a ``not-run``
    record are all refused, so a folded verdict cannot stand in for a run nobody made.
    """
    # Read the two load-bearing fields defensively: a reply that dropped one is a clean refusal here, not a
    # KeyError, if it ever reaches this projection without being re-asked first.
    need(output.get("integrity") in ("sensors-intact", "sensors-touched", "out-of-scope"), "unknown test integrity")
    rows = seq(output.get("criteria"), "criterion verdicts")
    need(len(rows) == len(defined) and {r["id"] for r in rows} == set(defined), "missing or duplicated criterion")
    for r in rows:
        need(r["verdict"] in ("pass", "fail", "unverifiable") and text(r["evidence"], "criterion evidence"),
             "invalid criterion verdict")
    # A verdict is only as good as the run behind it. An executable criterion may be marked ``pass`` only when the
    # runner's record shows it executed with exit 0; an executed record with a nonzero exit contradicts the
    # ``pass`` (and ``unverifiable``) that cites it. A ``not-run`` record contradicts nothing on its own, but it
    # also never satisfies a ``pass``, which is the whole point of the requirement.
    # The durable record is re-read at acceptance, so a corrupted mapping (a list or a string where an
    # id-to-record map belongs) must refuse cleanly here instead of raising AttributeError out of `.get` and
    # crashing the merge with no named reason.
    records = executions if isinstance(executions, dict) else (records if isinstance(records, dict) else {})
    contradicted = set()
    for r in rows:
        # A verdict row citing an id the done criteria do not carry is a corrupted reply or record. Name it as a
        # refusal instead of raising a bare KeyError out of the projection, which aborts a merge with no reason.
        need(not isinstance(defined, dict) or r["id"] in defined, "criterion verdict outside the done criteria")
        criterion = defined[r["id"]] if isinstance(defined, dict) else None
        if not isinstance(criterion, dict) or criterion.get("kind") != "executable":
            continue
        # A truthy non-dict record value (a string left by a future writer) must refuse as a missing record, the
        # same defence run_criteria applies on the writer side, never raise AttributeError out of `.get`.
        rec = records.get(r["id"])
        rec = rec if isinstance(rec, dict) else {}
        if r["verdict"] == "pass":
            need(rec.get("status") == "executed" and rec.get("exit") == 0,
                 "criterion passed without an executed check")
        if rec.get("status") == "executed" and rec.get("exit") not in (0, None):
            contradicted.add(r["id"])
    return (output["integrity"] == "sensors-intact"
            and all(r["verdict"] == "pass" and r["id"] not in contradicted for r in rows))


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


def run_criteria(tree, defined, *, executor=None):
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
        try:
            produced = run(tree, defined)
        except Exception as exc:
            # Fail closed, but name the cause: a deterministic executor fault must not read like a criterion that
            # simply was not executed, or the correction round carries nothing an implementer can act on.
            failure = "executor raised %s: %s" % (type(exc).__name__, str(exc)[:200])
            produced = None
    produced = produced if isinstance(produced, dict) else {}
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
    parts = []
    integrity = output.get("integrity")
    if integrity and integrity != "sensors-intact":
        parts.append("test integrity is " + str(integrity) + ": do not edit the acceptance tests")
    records = records if isinstance(records, dict) else {}
    for row in output.get("criteria") or []:
        if not isinstance(row, dict):
            continue
        if row.get("verdict") != "pass":
            parts.append("%s %s: %s" % (row.get("id"), row.get("verdict"),
                                        " ".join(str(row.get("evidence") or "").split())[:400]))
            continue
        rec = records.get(row.get("id"))
        rec = rec if isinstance(rec, dict) else {}
        if rec.get("status") == "executed" and rec.get("exit") not in (0, None):
            parts.append("%s pass contradicted by its executed record: status %s, exit %s, %s"
                         % (row.get("id"), rec.get("status"), rec.get("exit"),
                            " ".join(str(rec.get("reason") or rec.get("command") or "").split())[:200]))
    return " | ".join(parts) or "no criterion verdict"


def verification_unverifiable(output):
    """True when verify-done did not pass but nothing failed - only evidence was missing.

    The implementer cannot produce evidence no step can gather, so that reply parks for a person instead of
    spending a corrective round (implement.py:1242 applies the same rule on the other path).
    """
    rows = [r for r in output.get("criteria") or [] if isinstance(r, dict)]
    return (output.get("integrity") == "sensors-intact" and bool(rows)
            and all(r.get("verdict") != "fail" for r in rows)
            and any(r.get("verdict") == "unverifiable" for r in rows))


def inventory(report):
    return {c.findtext("Name") for c in ET.parse(Path(report["directory"]) / "unit-inventory.xml").getroot()}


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
            rows = proof["checks"]
            log = Path(proof["directory"]) / "unit-tests.log"
            need(len(rows) == 3 and all(r["exit"] == 0 and not r["diagnostics"] for r in rows[:2])
                 and rows[-1]["exit"] not in (0, 124, 137) and (rows[-1].get("counts") or {}).get("failed", 0) > 0
                 and rows[-1].get("guard_probe", {}).get("counts") == {"total": 1, "failed": 1}
                 and rows[-1]["guard_probe"]["exit"] not in (0, 124, 137),
                 "mutation did not demonstrate a failing guard: " + str(log))
            proofs.append(dict(criterion=guard["criterion"], case=name, mutation=mutant, report=proof["directory"]))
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


def review_result(reports, perspectives, *, clean_lgtm=True):
    """Aggregate the reviewer reports. ``clean_lgtm`` keeps Chufu's rule that an LGTM carries no findings; a
    project whose reviewers attach minor advisory findings to a pass sets it False and reads the per-reviewer
    verdict itself."""
    need(set(reports) == set(perspectives), "missing required perspective")
    occurrences = {}
    blocked = False
    for p in perspectives:
        r = reports[p]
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
            provided = f.get("signature")
            if isinstance(provided, str) and re.fullmatch(r"[0-9a-f]{64}", provided):
                key = provided
            elif isinstance(cause, str) and re.fullmatch(r"[0-9a-f]{64}", cause):
                key = cause
            else:
                key = digest([f["attribution"], f["location"],
                              cause if cause is not None else f["scenario"]])
            occurrences.setdefault(key, []).append(dict(f, signature=key))
    # Several reviewers reporting the same cause must not let whichever report was aggregated first erase a
    # later open one: keep the most severe still-open report if any reviewer kept it open, otherwise the most
    # severe report. The verdict is still the reviewer's own; this only preserves the finding they named.
    from .promote import finding_status
    findings = {}
    for key, items in occurrences.items():
        open_items = [f for f in items if finding_status(f) == "open"]
        pool = open_items or items
        findings[key] = max(pool, key=lambda f: sev_rank(f["severity"]))
    return ("blocked" if blocked else "reject" if findings else "LGTM"), findings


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

    def capacity(self):
        limits = self.bundles["implement"]["host_limits"]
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
        p = self.bundles["implement"]["policy"]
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
                    raw = self.transport(cwd=room, home=self.state / ("home-" + run), session="ses_" + run,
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

    def gate(self, task, resume, question):
        m = task["metadata"]["sofa"]
        d = m["delivery"]
        key = digest([task["id"], d["head"], d["round"], len(d["history"]), resume])
        open_decision(self.store, task, key, question + " " + d["head"], self.bundles["implement"]["policy"],
                      "pull-request", resume)
        m["decision"]["revision"] = d["head"]
        if "recovery_event" in m:
            m["decision"]["recovery_event"] = m["recovery_event"]
        if resume == "merge":
            d["approval_gate"] = m["decision"]["id"]
        m["next_step"] = "human-gate"
        persist(self.store, task, actor=self.actor, add=["sofa:waiting"], remove=cursor_labels(task))

    def accept(self, task, tree):
        m = task["metadata"]["sofa"]
        d = m["delivery"]
        base, head = d["base"], d["head"]
        clean(tree, head)
        files = files_at(tree, head)
        # The execution records travel with the verification reply: a ``pass`` on an executable criterion is
        # accepted only when the runner's own record shows that criterion executed and exited clean. It is asked
        # before the other candidate evidence, so a verification that was never executed is refused with the
        # reason that names it instead of a generic missing-evidence message.
        verification = d.get("verification") or {}
        executions = verification.get("executions") if isinstance(verification, dict) else None
        # A record assembled without ``done_criteria`` must reach the gate as a refusal from the coverage check
        # below, not as an exception raised before the execution check runs; the same holds for a record that
        # carries no verification reply at all, so the check is guarded by ``isinstance`` and by ``bool``.
        defined_criteria = criteria(m.get("done_criteria") or [])
        verified = bool(verification) and check_verification(verification, defined_criteria, executions=executions)
        need(base != head and d.get("proofs") and {g["criterion"] for g in d["proofs"]} == set(defined_criteria)
             and d["review"]["verdict"] == "LGTM" and d["review"]["head"] == head
             and verification.get("head") == head and verified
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
            need(checks_pass(check, head, phase) and inventory(d["baseline"]) <= inventory(check) and
                 json.loads((Path(check["directory"]) / "manifest.json").read_text()) == check,
                 "missing or stale runner check evidence")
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
        need(d["version"] == self.version and d["inputs"] == digest(
            [m["done_criteria"], m["assessment"], m["parent"], m["touchpoints"]]), "delivery inputs or policy changed")
        if step == "closed-successful":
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
        context = dict(task=iid, description=task["description"], criteria=m["done_criteria"], base=d["base"],
                       head=head, assessment=m["assessment"], touchpoints=scope, round=d["round"],
                       relationships=m["required_links"], previous=d["history"][-4:],
                       diff=git(tree, "diff", "--no-ext-diff", d["base"], head))
        context["sources"] = {p: git(tree, "cat-file", "blob", blobs[p][1]) for p in
                              set(scope) | {g["path"] for g in d.get("guards", [])} if p in blobs}
        touched_src = [p for p in git(tree, "diff", "--name-only", "--no-renames", d["base"], head).splitlines()
                       if p.startswith("src/")]
        context["base_sources"] = source_bodies(tree, d["base"], touched_src)
        def invoke(name, **kwargs):
            out, run = self.model(name, task, context, **kwargs)
            d["history"].append(dict(step=name, head=head, round=d["round"], run=run))
            return dict(out, run=run)
        def check(phase):
            result = run_checks(tree, head, phase, timeout=self.bundles["implement"]["timeout"],
                                allow_crc_skip=self.rules["allow_crc_skip"])
            if any(r["exit"] in (124, 126, 127, 137) for r in result["checks"]):
                d["history"].append(dict(step=step, head=head, round=d["round"],
                                         infrastructure="check interrupted or unavailable", evidence=result["directory"]))
                persist(self.store, task)
                raise Refused("check incomplete; inspect before retrying the same round: " + result["directory"])
            return result
        if step == "related-tasks":
            out = invoke(step)
            need(set(seq(out["related"], "related", empty=True)) <= {v[0] for v in m["required_links"]},
                 "invented relationship")
            d["related"] = dict(items=out["related"], evidence=text(out["evidence"], "related evidence"))
            nxt = "protect-tests"
        elif step == "protect-tests":
            baseline = check("check-build")
            context["baseline"] = d["baseline"] = baseline
            if not baseline["passed"]:
                m.update(next_step="parked", park_reason="Pre-implementation base checks failed: " + baseline["directory"])
                persist(self.store, task, actor=self.actor, remove=cursor_labels(task), add=["sofa:q-failed-work"])
                return "parked"
            cases = ET.parse(Path(baseline["directory"]) / "unit-inventory.xml").getroot().findall("TestCase")
            context["unit_cases"] = [(c.findtext("Name"), (c.findtext("SourceInfo/File") or "").removeprefix(str(tree) + "/"))
                                     for c in cases]
            for c in defined.values():
                path = c["artifact"]
                if path in blobs and builtin_sensor(path):
                    context["sources"][path] = git(tree, "cat-file", "blob", blobs[path][1])
            out = invoke(step)
            if out["verdict"] == "unprotected-with-reasons":
                m.update(next_step="parked", park_reason=text(out.get("evidence"), "unprotected criterion"))
                persist(self.store, task, actor=self.actor, remove=cursor_labels(task), add=["sofa:q-failed-work"])
                return "parked"
            need(out["verdict"] in ("protected", "protected-after-additions"), "unknown protection verdict")
            guards = seq(out["guards"], "pre-implementation guards")
            need({g["criterion"] for g in guards} == set(defined), "guard coverage incomplete")
            # The additions are the durable evidence and are validated below; the verdict label is bookkeeping,
            # so derive it from the edits instead of refusing a step whose label and edits disagree.
            out["edits"] = seq(out.get("edits") or [], "edits", empty=True)
            out["verdict"] = "protected-after-additions" if out["edits"] else "protected"
            for g in guards:
                checked_path(g["path"])
                text(g["evidence"], "guard evidence")
                text(g["wrong_change"], "guard counterexample")
                need(g["path"] in {e["path"] for e in out["edits"]} or
                     (g["case"], g["path"]) in context["unit_cases"], "guard does not match the registered source")
            need({g["path"] for g in guards} <= {p for p in blobs if builtin_sensor(p)} |
                 {e["path"] for e in out["edits"]}, "guard must name an existing or newly added test")
            head = commit_edits(tree, head, out["edits"], (), guards=True)
            files = files_at(tree, head)
            sensors = {p for p in files if builtin_sensor(p)} | {g["path"] for g in guards}
            need(sensors <= files.keys() and all(builtin_sensor(g["path"]) for g in guards),
                 "guard does not resolve to committed sensor")
            if out["edits"]:
                baseline = run_checks(tree, head, "check-build", timeout=self.bundles["implement"]["timeout"],
                                      allow_crc_skip=self.rules["allow_crc_skip"])
                need(baseline["passed"], "new guard broke baseline")
                d["baseline"] = baseline
            d["proofs"] = prove_guards(tree, head, guards, scope, baseline, timeout=self.bundles["implement"]["timeout"],
                                       allow_crc_skip=self.rules["allow_crc_skip"])
            d.update(head=head, guards=guards, protected={p: files[p] for p in sorted(sensors)})
            nxt = "implement"
        elif step == "implement":
            context.update(guards=d["guards"], related=d["related"], findings=d.get("open_findings", {}))
            out = invoke(step)
            d["head"] = commit_edits(tree, head, out["edits"], scope)
            nxt = "check-build"
        elif step == "check-build":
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
            from . import checks as _checks
            executable = [c for c in m["done_criteria"] if isinstance(c, dict)]
            rows = _checks.run_criteria(tree, executable, timeout=self.bundles["implement"]["timeout"])
            d["criterion_records"] = {"head": head, "records": {r["id"]: r for r in rows}}
            nxt = "verify-done"
        elif step == "verify-done":
            # The records check-build stored are the run behind each verdict; records bound to another revision
            # describe a run that is not this head, so the criteria are executed here instead.
            executions = (d.get("criterion_records") or {}).get("records")
            if not isinstance(executions, dict) or (d.get("criterion_records") or {}).get("head") != head:
                executions = run_criteria(tree, defined)
            context.update(checks=d["precheck"], guards=d["guards"], executions=executions)
            # The records travel with the verification reply: a ``pass`` on an executable criterion is accepted
            # only when the runner's own record shows it executed and exited clean, and they stay durable in the
            # delivery record so acceptance can re-read them.
            d["verification"] = dict(d.get("verification") or {}, head=head, executions=executions)
            out = invoke(step)
            d["verification"] = dict(out, head=head, executions=executions)
            # A refusal (a pass with no executed record, a corrupted record) is an actionable correction, not a
            # crash: catch it here and name the recorded cause so the rework turn has something to act on.
            cause = execution_gaps(executions)
            try:
                verified = check_verification(out, defined, executions=executions)
            except Refused as exc:
                verified = False
                cause = ("%s | %s" % (exc, cause)) if cause else str(exc)
            if not verified:
                reason = criterion_failures(out, executions)
                if cause:
                    reason = reason + ": " + cause
                if verification_unverifiable(out):
                    # Nothing failed; the verifier could not obtain evidence. That is not a change the
                    # implementer can make, so it parks for a person instead of a blind corrective round.
                    m.update(next_step="parked", park_reason="verify-done unverifiable: " + reason)
                    persist(self.store, task, actor=self.actor, remove=cursor_labels(task),
                            add=["sofa:q-failed-work"])
                    return "parked"
                self.correct(task, step, "unmet criterion or test integrity: " + reason)
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            nxt = "verify-quality"
        elif step == "verify-quality":
            context.update(verification=d["verification"], checklist=self.bundles[step]["checklist"])
            out = invoke(step)
            p = out["probability"]
            need((p is None or type(p) in (int, float) and 0 <= p <= 1)
                 and set(out["checklist"]) == set(context["checklist"])
                 and all(text(v, "prediction evidence") for v in out["checklist"].values()), "invalid review prediction")
            d["prediction"] = dict(out, head=head)
            nxt = "review-prepare"
        elif step == "review-prepare":
            need(type(open_review) is bool, "coordinator must decide whether to open review")
            if not open_review:
                self.correct(task, step, "coordinator declined to open review")
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            nxt = "adversarial-review"
        elif step == "adversarial-review":
            reports = {}
            context.update(verification=d["verification"], checks=d["precheck"], previous_findings=d.get("open_findings", {}),
                           permissions="read-only", tokens=self.bundles[step]["tokens"])
            previous = list(context["previous_findings"].values())
            for i, p in enumerate(d["perspectives"]):
                context["assigned_perspective"] = p
                reports[p] = invoke(step, perspective=p, reviewer=i % d["reviewers"])
            verdict, findings = review_result(reports, d["perspectives"])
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
            nxt = "merge"
        elif step == "merge":
            if "merge_check" not in d:
                d["merge_check"] = check(step)
                persist(self.store, task)
            if not d["merge_check"]["passed"]:
                self.correct(task, step, "failed merge checks: " + d["merge_check"]["directory"])
                return self.store.issue(iid)["metadata"]["sofa"]["next_step"]
            self.accept(task, tree)
            nxt = "closed-successful"
        else:
            raise ValueError("unknown delivery step: " + step)
        m["next_step"] = nxt
        # A manual approval re-claim refreshed the native issue; publish the locally advanced cursor.
        task["metadata"]["sofa"] = m
        persist(self.store, task, remove=cursor_labels(task),
                actor=self.actor if nxt == "closed-successful" else None)
        if nxt == "closed-successful":
            self.store.close(iid, "Accepted experiment revision " + head)
        return nxt
