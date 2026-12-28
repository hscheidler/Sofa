"""Offline source inspection for project classification. The shell never runs in the operator's checkout."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from diwan import Refused


CLASSIFIERS = {"separate-defects", "classify", "classify-indirect"}
# One definition of the search_issues refusal prefix: the bad-JSON raise and every field/rule refusal in
# search() share it, so the message a caller reads cannot drift between raise sites.
_SEARCH_ARGS = "invalid search_issues arguments"
# Planning steps that must read the code, not just the report: a plan or a done criterion built from the item text
# alone names the wrong files and checks, closing a duplicate on wording alone is unverifiable, and a problem
# statement, a design, a blame, a diagnostic or a finding that names paths and checks must have read the code it
# claims to describe.
RESEARCH_STEPS = CLASSIFIERS | {"dedupe", "define-done", "plan-tasks", "understand-problem", "scope-check",
                                "design", "bisect-blame", "diagnostic-coverage", "assess-finding",
                                "review-file-memory", "review-low-value-candidates", "group-operations"}
CAP = 16384
# A task branch an item names, e.g. "Orphaned branch `sofa/task-sofa-9321de6d…`". A reconciliation item must diff
# that branch against the revision, so the snapshot carries it when the item names one that still exists. The
# branch is `sofa/task-` + the task id (which itself starts with `sofa-`), so it is `sofa/task-sofa-<32 hex>`.
TASK_BRANCH = re.compile(r"sofa/task-(?:sofa-)?[0-9a-f]{32}")
INSPECT = {"type": "function", "function": {
    "name": "inspect_source",
    "description": "Run a read-only shell command in /source at the item's Git revision. "
                   "The command runs as /bin/sh -c, so multiline and heredoc command strings are valid shell "
                   "input and reach the shell whole. "
                   "A command string carrying tool-call markup is refused before execution, so send plain shell "
                   "text rather than markup. "
                   "Read files with cat or sed; search and filter with find, grep, awk, head, tail, wc, or pipelines. "
                   f"Output over {CAP} bytes is cut at a line boundary and marked truncated: page a long file with "
                   "sed -n 'START,ENDp' FILE, and count lines or matches first with wc -l or grep -c. "
                   "Read-only Git history up to that revision works too (git log, blame, show, diff, grep, "
                   "rev-parse, ls-tree); there is no other branch, remote or network. "
                   "The command runs with the working directory (cwd) /source under a 10 s wall clock; stdout and "
                   "stderr are merged into the result and the exit code is reported. python is available, and "
                   "PYTHONPATH=/source/src is set when /source is mounted, so project modules import. "
                   "Set then_answer to true to answer the work item after reading the result; "
                   "otherwise you can inspect again.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"},
                   "then_answer": {"type": "boolean"}}, "required": ["command", "then_answer"],
                   "additionalProperties": False}}}
SEARCH = {"type": "function", "function": {
    "name": "search_issues",
    "description": "Search this tracker's searchable dedupe pool (open issues plus issues closed within the recent window reported by window_seconds) and return {matches, total, truncated, window_seconds}. The pool is open issues plus issues closed within the pool window; a search never sees open issues alone, because a closed issue inside the pool window is searchable too. A matching closed row therefore answers like an open one, so never assume a returned match is open. "
                   "Every match carries its id, title, description cut at 800 characters, path, labels, status, "
                   "closed_at, type and links; labels and links are cut at 20 entries. "
                   "Without path, labels or closed, matches are ranked by shared wording and limited to the 8 "
                   "closest. With path, every issue whose source path equals it is returned; with labels, every "
                   "issue holding all of them; with closed=only every closed issue inside the recent window; "
                   "with closed=exclude every open issue. closed_within_seconds narrows the window only for "
                   "closed=only and never widens it beyond the project policy; with closed=exclude or without "
                   "closed it is ignored, and window_seconds reports the window actually used (the policy "
                   "window whenever no recency filter ran). "
                   "A filtered search returns up to 100 matches sorted by id, with description cut at 800 "
                   "characters; total is the full filtered count before that cap and truncated says whether the "
                   "cap hid rows. Query with distinctive names (file, function, type or error text), not generic "
                   "words. Set then_answer to true to answer after reading the result; otherwise you can search "
                   "or inspect again.",
    "parameters": {"type": "object", "properties": {"query": {"type": "string"},
                   "path": {"type": "string"},
                   "labels": {"type": "array", "items": {"type": "string"}},
                   "closed": {"type": "string", "enum": ["only", "exclude"]},
                   "closed_within_seconds": {"type": "integer"},
                   "then_answer": {"type": "boolean"}}, "required": ["then_answer"],
                   "additionalProperties": False}}}


def _refuse(field, rule):
    """Name the one search_issues rule a bad call broke; a caller must read which field and which rule."""
    return Refused(f"{_SEARCH_ARGS}: {field} {rule}")


def search(tracker, function):
    # A tool call whose arguments are not JSON is a turn the model can correct, not a step failure: refuse it the
    # same way the shape checks below do, so the gateway hands the refusal back as the tool result
    # (gateway.py:652-658 catches Refused). A bare JSONDecodeError/TypeError escapes that handler and fails the
    # whole research step.
    try:
        args = json.loads(function["arguments"])
    except (TypeError, ValueError) as exc:
        raise Refused(_SEARCH_ARGS) from exc
    allowed = {"query", "then_answer", "path", "labels", "closed", "closed_within_seconds"}
    if not isinstance(args, dict):
        raise _refuse("arguments", "must be an object")
    if "then_answer" not in args:
        raise _refuse("missing", "argument then_answer")
    unexpected = sorted(set(args) - allowed)
    if unexpected:
        # Echo only a bounded printable prefix: an unknown key is caller text and may carry control characters.
        name = "".join(ch for ch in unexpected[0] if ch.isprintable())[:40] or "?"
        raise _refuse("unexpected", f"argument {name}")
    if type(args["then_answer"]) is not bool:
        raise _refuse("then_answer", "must be a boolean")
    query = args.get("query")
    if query is not None:
        if not isinstance(query, str):
            raise _refuse("query", "must be a string")
        if len(query) > 2000:
            raise _refuse("query", "over 2000 characters")
        if "\0" in query:
            raise _refuse("query", "contains NUL")
    path = args.get("path")
    if path is not None:
        if not isinstance(path, str):
            raise _refuse("path", "must be a string")
        if not path.strip():
            raise _refuse("path", "empty after stripping")
        if "\0" in path:
            raise _refuse("path", "contains NUL")
        if len(path) > 4096:
            raise _refuse("path", "over 4096 characters")
    labels = args.get("labels")
    if labels is not None:
        if not isinstance(labels, list):
            raise _refuse("labels", "must be a list")
        if len(labels) > 8:
            raise _refuse("labels", "over 8 elements")
        for label in labels:
            if not isinstance(label, str):
                raise _refuse("labels", "element must be a string")
            if not label.strip():
                raise _refuse("labels", "element empty after stripping")
            if len(label) > 128:
                raise _refuse("labels", "element over 128 characters")
            if "\0" in label:
                raise _refuse("labels", "element contains NUL")
            if not re.fullmatch(r"[A-Za-z0-9_.:-]+", label):
                raise _refuse("labels", "element has invalid characters")
    closed = args.get("closed")
    if closed is not None and closed not in ("only", "exclude"):
        raise _refuse("closed", "must be only or exclude")
    closed_within_seconds = args.get("closed_within_seconds")
    if closed_within_seconds is not None:
        if type(closed_within_seconds) is not int:
            raise _refuse("closed_within_seconds", "must be an integer")
        if closed_within_seconds < 0:
            raise _refuse("closed_within_seconds", "must be non-negative")
    if query is None:
        query = ""
    if (not query.strip() and path is None and not labels and closed is None
            and closed_within_seconds is None):
        raise _refuse("query", "empty after stripping")
    if closed is None:
        # closed_within_seconds alone selects no recency filter, so dispatch the base query: a narrowing that
        # filtered nothing must never be reported in window_seconds.
        found = tracker(query) if path is None and labels is None else tracker(query, path=path, labels=labels)
    else:
        found = tracker(query, path=path, labels=labels, closed=closed,
                        closed_within_seconds=closed_within_seconds)
    return {"matches": list(found), "total": getattr(found, "total", len(found)),
            "truncated": getattr(found, "truncated", False),
            "window_seconds": getattr(found, "window_seconds", 0)}, args["then_answer"]


MEMORY = {"type": "function", "function": {
    "name": "read_memory",
    "description": "Read the project memory graph: notes that record durable facts this project keeps (its "
                   "architecture, the schemas of its components, conventions, past decisions). Read one note with "
                   "key=; list the notes that link to a key with link=. Each note lists its own `links` (peer "
                   "keys). Start from an entry node and follow the links: architecture (how the system is shaped), "
                   "project (guidelines and conventions), process (steps and queues), inventory (where files "
                   "live). Prefer a fact from memory over re-deriving it. Set then_answer when you have what you "
                   "need; otherwise read again.",
    "parameters": {"type": "object", "properties": {"key": {"type": "string"}, "link": {"type": "string"},
                   "then_answer": {"type": "boolean"}}, "required": ["then_answer"],
                   "additionalProperties": False}}}


def memory_call(reader, function):
    """One read_memory tool call: exactly one of key (one note) or link (notes linking to it)."""
    if function.get("name") != "read_memory":
        raise Refused("unapproved classification tool")
    args = json.loads(function["arguments"])
    if (not isinstance(args, dict) or type(args.get("then_answer")) is not bool
            or set(args) - {"key", "link", "then_answer"} or ("key" in args) == ("link" in args)
            or any(not isinstance(args[k], str) or not args[k].strip() for k in ("key", "link") if k in args)):
        raise Refused("invalid read_memory arguments")
    return reader(key=args.get("key"), link=args.get("link")), args["then_answer"]


READ_ISSUE = {"type": "function", "function": {
    "name": "read_issue",
    "description": "Read one issue in full: title, status, labels, type and links, its gates with the decision "
                   "each gate recorded, and the step runs recorded on the issue (run id, step and state). "
                   "Ask with id=<issue id>: its step runs are served only for the issue this step works on. "
                   "Ask with step_log=<run id> for the tail of that run's transcript, served only when the "
                   "run is recorded on this issue and its log stays inside the step-log directory. "
                   "Supply exactly one of id or step_log. "
                   "A result that was cut says truncated=true. Set then_answer when you have what you need; "
                   "otherwise read again.",
    "parameters": {"type": "object", "properties": {"id": {"type": "string"},
                                                    "step_log": {"type": "string"},
                                                    "then_answer": {"type": "boolean"}},
                   "required": ["then_answer"],
                   # Exactly one of id|step_log, stated in the schema a provider reads, not only in the
                   # description; oneOf rather than anyOf so a call naming both is refused.
                   "oneOf": [{"required": ["id"]}, {"required": ["step_log"]}],
                   "additionalProperties": False}}}
_READ_ARGS = "invalid read_issue arguments"
# One read_issue result is bounded the way one search row is: many labels, links, gates or step runs must not
# inflate a single tool result. Every capped list feeds the truncated flag, and the step-log bound lives here
# alone: the runner supplier reads that many bytes and hands its own cut flag back, so a record whose head was
# dropped is reported (truncated=true) instead of passing off a partial one as the whole one.
READ_ISSUE_CAP = 50
READ_STEP_LOG_CAP = 8000
# The redesigned step_log form serves a shorter tail (6000 characters) from the run's pinned transcript beside
# the joined steps, so one tool result carries both. The runner's supplier reads exactly this many bytes, so a
# call costs the cap and never the whole transcript.
READ_STEP_LOG_TAIL = 6000
# A step_log argument is a run id, never a path: it is bounded like an id and refused when it carries a
# separator, so a model-supplied string can never name a file the supplier would open.
READ_STEP_LOG_MAX = 256


def _rows(reader, issue_id):
    """The list one read-only supplier returns for an id; a missing supplier or a bad return reads as none."""
    found = reader(issue_id) if reader else None
    return found if isinstance(found, list) else []


def _gate_row(gate):
    """One gate as the model needs it: identity, status and the decision the gate's metadata records.

    A store may hand metadata back as decoded JSON or as the stored JSON text; a string is parsed here, so a gate
    that did record a decision never reads as a gate without one.
    """
    metadata = gate.get("metadata")
    if isinstance(metadata, str):
        try:
            metadata = json.loads(metadata)
        except ValueError:
            metadata = None
    if not isinstance(metadata, dict):
        metadata = {}
    row = {"id": gate.get("id"), "status": gate.get("status"), "metadata": {}}
    if "decision" in metadata:
        row["metadata"] = {"decision": metadata["decision"]}
    return row


def _exactly_one(args, names):
    """True when exactly one of `names` is present: neither absent nor both."""
    return sum(1 for name in names if name in args) == 1


def _bad_read_arg(args):
    """The one place read_issue's argument rules live, so a rule added here is enforced for every call."""
    if not isinstance(args, dict) or type(args.get("then_answer")) is not bool:
        return True
    if set(args) - {"id", "step_log", "then_answer"}:
        return True
    if not _exactly_one(args, ("id", "step_log")):
        return True
    for name in ("id", "step_log"):
        if name not in args:
            continue
        value = args[name]
        limit = READ_STEP_LOG_MAX if name == "step_log" else 512
        if not isinstance(value, str) or not value.strip() or "\0" in value or len(value) > limit:
            return True
    if "step_log" in args:
        # A run id with a separator is a path the model is trying to name; there is no such run id here.
        return any(sep and sep in args["step_log"] for sep in ("/", "\\", os.sep, os.altsep))
    return False


def _step_log_payload(found, run, text_cap):
    """The served step_log envelope for one supplier answer, or None when there is no such log.

    A dict answer carries the redesigned form: {"step", "log", "truncated"} from the run's pinned transcript,
    the pre-seam {"text", "truncated"} while this attempt's own log is the fallback, or {"error": reason} when
    the supplier refused that run. A plain string or (text, cut) is the earlier contract, kept for a fixture
    supplier that predates the pinned form. One owner decides the bound, so a cut text is never served with
    truncated=false.
    """
    if isinstance(found, dict):
        if found.get("error"):
            return {"error": str(found["error"])}
        for key in ("log", "text"):
            if isinstance(found.get(key), str):
                # The layer's own slice drops a head too: reporting only the supplier's flag would serve a
                # cut text as untruncated when the supplier bounded itself more loosely than this reader.
                return {"run": run, "step": found.get("step"), key: found[key][-text_cap:],
                        "truncated": bool(found.get("truncated")) or len(found[key]) > text_cap}
        return None
    if isinstance(found, tuple) and len(found) == 2:
        text, cut = found
        if not isinstance(text, str):
            return None
        return {"run": run, "text": text[-text_cap:], "truncated": bool(cut) or len(text) > text_cap}
    if not isinstance(found, str):
        return None
    return {"run": run, "text": found[-text_cap:], "truncated": len(found) > text_cap}


def _step_log_tail(suppliers, run, text_cap):
    """(served text, cut) for one step_log read, or None when there is no such log: the envelope's flat view."""
    reader = suppliers.get("step_log")
    payload = _step_log_payload(reader(run) if reader else None, run, text_cap)
    if payload is None or "error" in payload:
        return None
    text = payload.get("log") if "log" in payload else payload.get("text")
    return text, payload["truncated"]


def read_issue(suppliers, function, *, cap=READ_ISSUE_CAP, text_cap=READ_STEP_LOG_CAP):
    """One read_issue call, served only through the runner's read-only suppliers.

    The model names ids and gets plain data back, never a store, a ledger row or a path it could re-read: every
    field is copied out here, which is what keeps the tool read-only. A malformed call is a Refused the gateway
    hands back as the tool result, and an id the tracker does not hold answers "no such issue" rather than an
    empty record that reads like a real one. A supplier that faults answers "issue read failed": a store fault
    must not read as a missing issue, which would tell the model an existing issue does not exist.
    """
    if function.get("name") != "read_issue":
        raise Refused("unapproved classification tool")
    try:
        args = json.loads(function["arguments"])
    except (TypeError, ValueError) as exc:
        raise Refused(_READ_ARGS) from exc
    if _bad_read_arg(args):
        raise Refused(_READ_ARGS)
    if "step_log" in args:
        reader = suppliers.get("step_log")
        try:
            found = reader(args["step_log"]) if reader else None
        except Exception:
            return {"error": "step log read failed"}, args["then_answer"]
        payload = _step_log_payload(found, args["step_log"], text_cap)
        if payload is None:
            return {"error": "no such step log"}, args["then_answer"]
        if "error" in payload:
            return payload, args["then_answer"]
        # The joined step runs ride along with the log, so one call answers what ran and what it said.
        try:
            payload["steps"] = [{"run": step.get("run"), "step": step.get("step"), "state": step.get("state")}
                                for step in _rows(suppliers.get("steps"), None)[:cap]]
        except Exception:
            # A failed join is named, never served as an empty list: an empty steps reads as "this item
            # recorded no step runs", which is a claim the fault does not support.
            payload["steps_error"] = "step runs unavailable"
        return {"step_log": payload}, args["then_answer"]
    try:
        reader = suppliers.get("issue")
        issue = reader(args["id"]) if reader else None
        if isinstance(issue, dict) and issue.get("id"):
            links = [link for link in _rows(suppliers.get("links"), args["id"]) if isinstance(link, dict)]
            gates = [gate for gate in _rows(suppliers.get("gates"), args["id"]) if isinstance(gate, dict)]
            steps = [step for step in _rows(suppliers.get("steps"), args["id"]) if isinstance(step, dict)]
    except Exception:
        return {"error": "issue read failed"}, args["then_answer"]
    if not isinstance(issue, dict) or not issue.get("id"):
        return {"error": "no such issue"}, args["then_answer"]
    raw = issue.get("labels")
    labels = list(raw) if isinstance(raw, list) else []
    value = {"issue": {"id": issue.get("id"), "title": issue.get("title"), "status": issue.get("status"),
                       "labels": labels[:cap], "type": issue.get("type"), "links": links[:cap]},
             "gates": [_gate_row(gate) for gate in gates[:cap]],
             "steps": [{"run": step.get("run"), "step": step.get("step"), "state": step.get("state")}
                       for step in steps[:cap]],
             "truncated": (len(labels) > cap or len(links) > cap or len(gates) > cap or len(steps) > cap)}
    return value, args["then_answer"]


def sandbox_command(source=None, *, tmp=None, python=None):
    binary = shutil.which("bwrap") or Path.home()/".local/share/sofa/tools/bubblewrap/bin/bwrap"
    if not os.access(binary, os.X_OK):
        raise Refused("offline classification needs bubblewrap (bwrap); install it before launching")
    # The controller worker shares its parent's proc mount (needed by Store). Bubblewrap must see its own PIDs.
    argv = ["unshare", "--user", "--map-current-user", "--pid", "--fork", "--kill-child=KILL", "--mount-proc", "--",
            str(binary), "--unshare-all", "--unshare-user", "--disable-userns", "--cap-drop", "ALL",
            "--die-with-parent", "--new-session", "--clearenv",
            "--dir", "/dev", "--dev-bind", "/dev/null", "/dev/null"]
    path = "/usr/bin:/bin"
    libraries = []
    for name in ("bin", "lib", "lib64"):
        if (Path("/usr")/name).is_dir():
            argv += ["--ro-bind", "/usr/"+name, "/usr/"+name, "--symlink", "usr/"+name, "/"+name]
    # The operator toolchain (git, the compilers and profilers Chufu needs) is mounted read-only, but only its
    # program directories -- never the operator state, which holds the gateway key and the ledger.
    tools = Path(os.environ.get("SOFA_TOOLS", "/home/vscode/devtools"))
    if tools.is_dir():
        for name in ("bin", "lib", "lib64", "libexec", "include", "share", "x86_64-pc-linux-gnu", "nvptx-none"):
            if (tools/name).exists():
                argv += ["--ro-bind", str(tools/name), str(tools/name)]
        path = str(tools/"bin")+":"+path
        libraries = [str(tools/"lib"), str(tools/"lib64")]
    if python is not None:
        # The step's interpreter is not guaranteed on the sandbox PATH (the tools/bin python may lack PyYAML),
        # so its own directory goes first and wins over the shim.
        path = str(Path(python).parent)+":"+path
    argv += ["--setenv", "PATH", path, "--setenv", "LC_ALL", "C", "--setenv", "HOME", "/nonexistent",
             # /source is read-only: never let Python write __pycache__ beside the tree.
             "--setenv", "PYTHONDONTWRITEBYTECODE", "1"]
    if libraries:
        argv += ["--setenv", "LD_LIBRARY_PATH", ":".join(libraries)]
    # Debian's /usr/bin/awk points outside /usr. Recreate just its selector, not the host's /etc.
    awk = Path("/etc/alternatives/awk")
    if awk.is_symlink():
        argv += ["--symlink", str(awk.resolve()), str(awk)]
    if source is not None:
        argv += ["--ro-bind", str(source), "/source", "--chdir", "/source"]
        # snapshot() puts the history beside the tree, not inside it, so /source stays free of .git.
        history = Path(source).parent/"git"
        if history.is_dir():
            argv += ["--ro-bind", str(history), "/git", "--setenv", "GIT_DIR", "/git",
                     "--setenv", "GIT_WORK_TREE", "/source", "--setenv", "GIT_CONFIG_NOSYSTEM", "1",
                     "--setenv", "GIT_CONFIG_GLOBAL", "/dev/null", "--setenv", "GIT_OPTIONAL_LOCKS", "0",
                     "--setenv", "GIT_PAGER", "cat"]
        argv += ["--setenv", "PYTHONPATH", "/source/src"]
    if tmp is not None:
        # bwrap's /tmp is not writable unless bound rw, and the trailing --remount-ro makes the rest of /
        # read-only; the bind must precede that remount or every write to /tmp is refused.
        argv += ["--bind", str(tmp), "/tmp", "--setenv", "TMPDIR", "/tmp",
                 "--setenv", "XDG_CACHE_HOME", "/tmp"]
    return [*argv, "--remount-ro", "/"]


def research_python(tools=None):
    """The interpreter a research step runs, resolved by preference and checked without running it.

    The sandbox binds the operator toolchain read-only, but neither the sandbox PATH nor the system python3 is
    guaranteed to carry the project's dependencies; the runtime venv is the one prepared for this. A probe
    (`python -c ...`) would execute whatever a path names just to answer a path question, so every candidate is a
    static os.access check and the first executable one wins; None means no interpreter was found."""
    # An empty SOFA_TOOLS or an empty tools argument must not resolve to the current directory (Path("")); fall
    # back to the operator default instead, so a misconfigured environment still names a real toolchain root.
    root = Path(tools or os.environ.get("SOFA_TOOLS") or "/home/vscode/devtools")
    candidates = [os.environ.get("SOFA_RESEARCH_PYTHON"),
                  root/"lib/sofa/venvs/runtime/bin/python",
                  root/"pycheck/bin/python"]
    for candidate in candidates:
        if candidate and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("python3")


def check_sandbox():
    """Verify the offline sandbox can run read-only source research.

    Failure contract: every way the probe can fail surfaces as a diwan Refused
    naming the failed step, so the controller defers and retires the attempt
    instead of crashing. A spawn OSError from the leading sandbox binary (for
    example a missing bwrap only), a subprocess.TimeoutExpired when the probe
    exceeds its 5 s wall clock, and a nonzero returncode from the probe command
    (missing prlimit, sed/awk/git, /dev/null or unprivileged namespaces) each
    raise Refused here.

    Only the leading sandbox binary is spawned by Python, so a missing prlimit,
    sed/awk/git, /dev/null or unprivileged namespaces arrives through the
    nonzero-returncode branch, not the OSError branch.
    """
    probe = [*sandbox_command(), "/usr/bin/prlimit", "--", "/bin/sh", "-ec",
             "test -c /dev/null; sed -n '1p' </dev/null >/dev/null; awk 'BEGIN {print 1}' >/dev/null; "
             "git --version >/dev/null"]
    try:
        p = subprocess.run(probe, capture_output=True,
                           text=True, timeout=5, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as exc:
        seconds = 5 if exc.timeout is None else exc.timeout
        raise Refused(f"offline shell check failed: sandbox probe timed out after {seconds} s; "
                      f"probe: {probe}") from exc
    except OSError as exc:
        binary = exc.filename or probe[0]
        raise Refused(f"offline shell check failed: sandbox probe failed to spawn {binary}: "
                      f"{exc.strerror or exc}") from exc
    if p.returncode:
        raise Refused("offline shell check failed; verify sed, awk, git and /dev/null inside Bubblewrap, prlimit, "
                      f"and unprivileged namespaces: {(p.stderr or '').strip() or p.returncode}")


def research_carry(path, *, limit=6000, per_output=400):
    """A compact digest of the source-inspection evidence one attempt gathered, read from its step log.

    A research step that is killed at its deadline keeps no memory of what it inspected: the transcript is all
    that survives. Recording the commands it ran and what they showed lets the next attempt of the same step
    resume from that evidence instead of re-running every inspection from scratch. The digest keeps the most
    recent `limit` characters (the newest evidence) and truncates each output."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    calls, lines = {}, []
    for raw in text.splitlines():
        if not raw.strip().startswith("{"):
            continue
        try:
            event = json.loads(raw)
        except ValueError:
            continue
        kind = event.get("event")
        if kind == "provider.response":
            body = event.get("body")
            # `body` is normally the provider response object, but a transcript can carry a string (or other
            # shape) there; a `.get` on it raised AttributeError and crashed `sofa launch`'s recovery, which reads
            # every in-flight step log. Treat a non-dict body as one with no choices.
            for choice in (body.get("choices") if isinstance(body, dict) else None) or []:
                for call in ((choice.get("message") or {}).get("tool_calls") or []):
                    fn = call.get("function") or {}
                    calls[call.get("id")] = (fn.get("name") or "inspect_source", fn.get("arguments") or "")
        elif kind == "tool.result":
            name, args = calls.get(event.get("tool_call_id"), ("inspect_source", ""))
            try:
                command = (json.loads(args) or {}).get("command")
            except (TypeError, ValueError):
                command = None
            body = event.get("body")
            output = body.get("output") if isinstance(body, dict) else body
            clip = " ".join(str(output or "").split())
            lines.append("- `%s` -> %s" % (command or name, clip[:per_output]))
    if not lines:
        return ""
    digest = "\n".join(lines)
    return digest[-limit:]


def requested_branches(text):
    """Every `sofa/task-*` branch name an item names, sorted and deduplicated.

    The names are requested refs, not proof they exist: a step log needs both the requested set and the
    fetched one, so a branch the sandbox never got is visible as missing rather than silently dropped."""
    return sorted(set(TASK_BRANCH.findall(text or "")))


def referenced_branches(checkout, text):
    """The `sofa/task-*` branches an item names that exist in the checkout.

    Read-only, and scoped to exactly the branch(es) the item names: a reconciliation item must diff its branch
    against the revision, but unrelated branches stay out of the sandbox (determinism, least privilege)."""
    return [name for name in requested_branches(text) if subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + name],
        capture_output=True).returncode == 0]


@contextmanager
def snapshot(tree, revision, refs=(), upstream=None):
    if refs and upstream is None:
        raise ValueError("a snapshot with extra refs needs the checkout to fetch them from")
    # Use the runner's bare object store, not live files, user Git filters/hooks or a mutable Git index.
    gitdir = subprocess.check_output(["git", "-C", tree, "rev-parse", "--path-format=absolute",
                                      "--git-common-dir"], text=True).strip()
    git_binary = shutil.which("git")
    if not git_binary:
        raise Refused("git is required to build the read-only snapshot")
    with tempfile.TemporaryDirectory(prefix="sofa-read-", dir=Path(gitdir).parent) as directory:
        env = {"PATH": str(Path(git_binary).parent)+os.pathsep+os.defpath, "HOME": directory,
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        source, history = Path(directory)/"source", Path(directory)/"git"
        source.mkdir()
        commit = subprocess.check_output(["git", "--git-dir", gitdir, "rev-parse", "--verify", "--end-of-options",
                                          revision+"^{commit}"], env=env, text=True).strip()
        object_format = subprocess.check_output(
            ["git", "--git-dir", gitdir, "rev-parse", "--show-object-format"],
            env=env, text=True).strip()
        # A private repository holding only the commits reachable from the revision: no other branches, stashes,
        # unreachable objects, config, hooks or remotes. It uses the source repository's object format so a
        # SHA-256 commit can be packed and checked out unchanged. The shell mounts it read-only.
        subprocess.run(["git", "init", "-q", "--bare", "--template=", f"--object-format={object_format}",
                        str(history)], env=env, check=True)
        # A step must not read another work item. The tracker is committed to this repository, so the private
        # history would carry it even though the checkout drops it, and `git show`/`git log -p` would surface
        # another item's text. Pack the history with a sparse filter that omits the tracker blobs, so the
        # tracker is unreachable from /git while the code history (trees, commit metadata, code blobs) stays.
        sparse = subprocess.run(["git", "--git-dir", gitdir, "hash-object", "-w", "--stdin"],
                                input=b"/*\n!/.sofa/issues/\n!/.sofa/history/\n", env=env, check=True,
                                stdout=subprocess.PIPE).stdout.strip().decode()
        subprocess.run(["git", "--git-dir", gitdir, "pack-objects", "-q", "--filter=sparse:oid=" + sparse,
                        "--revs", str(history/"objects/pack/pack")],
                       input=(commit+"\n").encode(), env=env, check=True, stdout=subprocess.DEVNULL)
        git = ["git", "--git-dir", str(history), "--work-tree", str(source), "-c", "core.hooksPath=/dev/null"]
        subprocess.run([*git, "config", "core.bare", "false"], env=env, check=True)
        subprocess.run([*git, "update-ref", "--no-deref", "HEAD", commit], env=env, check=True)
        subprocess.run([*git, "read-tree", commit], env=env, check=True)
        # The tracker lives in the repository itself (.sofa/issues, .sofa/history), so a whole-revision checkout
        # exposes every other work item. A step is told which one item it is doing and must answer about that
        # one; drop the tracker from the read-only snapshot so a source search cannot surface another item's
        # text and derail the answer. The project's own configuration (.sofa/*.json) stays.
        subprocess.run([*git, "rm", "-r", "-q", "--cached", "--ignore-unmatch",
                        ".sofa/issues", ".sofa/history", ".sofa/attachments"], env=env, check=True)
        subprocess.run([*git, "checkout-index", "--all", "--index"], cwd=source, env=env, check=True)
        for name in refs:
            # The item names this branch: fetch it into the private repo so `git diff`/`log` can reach it. Only
            # the named branch is added, and only its objects: the default snapshot stays revision-only.
            ref = "refs/remotes/origin/" + name
            subprocess.run(["git", "--git-dir", str(history), "fetch", "--no-tags", "--quiet", str(upstream),
                            f"{ref}:{ref}"], env=env, check=True)
        yield source


def project_brief(tree, revision, cap=4096):
    """A short map of the project's package roots and skill directories for the research prompt.

    The brief is best effort: a missing or unreadable revision returns an empty string so a research step still
    runs without it. Package roots come first, then the fixed skill directories; output stays within cap bytes.
    """
    try:
        gitdir = subprocess.check_output(
            ["git", "-C", str(tree), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            text=True, stderr=subprocess.DEVNULL, timeout=30).strip()
        git_binary = shutil.which("git")
        # An empty common dir would make Path("").parent the current directory and leave a scratch dir behind.
        if not git_binary or not gitdir:
            return ""
        with tempfile.TemporaryDirectory(prefix="sofa-brief-", dir=Path(gitdir).parent) as directory:
            env = {"PATH": str(Path(git_binary).parent) + os.pathsep + os.defpath, "HOME": directory,
                   "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
            listing = subprocess.check_output(
                ["git", "--git-dir", gitdir, "ls-tree", "-r", "--name-only", revision],
                env=env, text=True, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    names = listing.splitlines()
    if not names:
        return ""
    roots = set()
    for name in names:
        parts = name.split("/")
        if len(parts) == 3 and parts[0] == "src" and parts[2] == "__init__.py":
            roots.add("src/" + parts[1])
    lines = sorted(roots) + [f"config/skills/{name}" for name in ("process", "review", "smell")]
    text = "\n".join(lines) + "\n"
    if len(text.encode("utf-8")) <= cap:
        return text
    marker = "... (truncated)\n"
    if cap <= 0:
        return ""
    budget = cap - len(marker.encode("utf-8"))
    if budget < 0:
        return marker.encode("utf-8")[:cap].decode("utf-8", errors="ignore")
    kept = []
    used = 0
    for line in lines:
        row = line + "\n"
        size = len(row.encode("utf-8"))
        if used + size > budget:
            break
        kept.append(row)
        used += size
    return "".join(kept) + marker


def inspect(source, function, deadline):
    if function.get("name") != "inspect_source":
        raise Refused("unapproved classification tool")
    args = json.loads(function["arguments"])
    if (not isinstance(args, dict) or set(args) != {"command", "then_answer"} or
            type(args["then_answer"]) is not bool or not isinstance(args["command"], str)
            or not 0 < len(args["command"]) <= 8192 or "\0" in args["command"]):
        raise Refused("invalid inspect_source arguments")
    # A private regular file bounds captured output even when a command writes faster than we can read.
    cap = CAP
    timeout = min(deadline - time.monotonic(), 10)
    if timeout <= 0:
        return {"skipped": "research deadline reached; command was not run"}, True
    # A per-attempt scratch directory beside the snapshot, never the host /tmp: bwrap binds it read-write at /tmp
    # and the trailing --remount-ro keeps the rest of / read-only. TemporaryDirectory removes it with the attempt.
    with tempfile.TemporaryDirectory(prefix="sofa-tmp-", dir=Path(source).parent) as scratch:
        argv = [*sandbox_command(source, tmp=scratch, python=research_python()),
                "/usr/bin/prlimit", "--as=536870912", "--cpu=5",
                "--nofile=64", "--nproc=256", f"--fsize={cap+1}", "--", "/bin/sh", "-c", args["command"]]
        with tempfile.TemporaryFile() as out:
            try:
                p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                   timeout=timeout)
                status = {"exit_code": p.returncode}
            except subprocess.TimeoutExpired:
                status = {"timeout_seconds": timeout}
            out.seek(0)
            data = out.read(cap+1)
    truncated = len(data) > cap
    data = data[:cap]
    if truncated and b"\n" in data:
        # End on a whole line so the model can resume at the next one.
        data = data[:data.rindex(b"\n")+1]
    lines = data.count(b"\n") + (bool(data) and not data.endswith(b"\n"))
    result = {**status, "output": data.decode(errors="replace"), "lines": lines, "truncated": truncated}
    if truncated:
        result["note"] = (f"Output was cut after {lines} lines. If this was a file read, resume with "
                          f"sed -n '{lines+1},<end>p' FILE; otherwise narrow the command. wc -l and grep -c give totals.")
    return result, args["then_answer"]
