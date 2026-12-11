"""M1.1 work-store adapter. All HTTP requests stay on the operator's loopback service."""

import ipaddress
import json
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


# bd takes `--metadata` as a JSON argv element, but a single argv element is capped by the kernel (MAX_ARG_STRLEN,
# ~128 KiB). The review records every finding into the task metadata, so it grows past that and the exec fails with
# E2BIG ("Argument list too long"). bd reads `@file`, so a large metadata value is spilled to a file instead.
_METADATA_ARG_CAP = 60000


def _spill_metadata(args):
    """Replace an oversized ``--metadata`` value with ``@file``; return the args and the file to delete, if any."""
    args = list(args)
    for index in range(len(args) - 1):
        if args[index] == "--metadata" and len(args[index + 1]) > _METADATA_ARG_CAP:
            handle = tempfile.NamedTemporaryFile("w", prefix="sofa-metadata-", suffix=".json", delete=False,
                                                 encoding="utf-8")
            with handle:
                handle.write(args[index + 1])
            args[index + 1] = "@" + handle.name
            return args, Path(handle.name)
    return args, None


# The CLI's own refusal of a subcommand, as opposed to a store or install that could not answer: only the first is
# a verdict about the pinned store, so `removal_available` and `unlink` must read it through one rule.
_REFUSAL = re.compile(r"unknown (sub)?command|unrecognized (argument|option|command)|no such command|"
                      r"invalid choice|usage:\s*bd dep (add|link|list)", re.IGNORECASE)


def refusal(detail):
    """Whether this output is the CLI refusing a subcommand rather than evidence the store could not be asked."""
    return bool(_REFUSAL.search(detail))


class BeadsError(RuntimeError):
    def __init__(self, method, path, status, problem):
        self.status = status
        self.code = problem.get("code")
        super().__init__(f"Beads {method} {path}: HTTP {status} {self.code}: {problem.get('detail', '')}")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Beads:
    def __init__(self, endpoint, token_file, workspace):
        url = urlsplit(endpoint)
        if not (url.scheme == "http" and url.hostname and ipaddress.ip_address(url.hostname).is_loopback
                and url.port and not url.username and not url.password and url.path in ("", "/")
                and not url.query and not url.fragment):
            raise ValueError("Beads endpoint must be a numeric loopback HTTP origin with an explicit port")
        self.endpoint = endpoint.rstrip("/") + "/v0/beads/"
        self.token_file = Path(token_file)
        self.workspace = Path(workspace).resolve(strict=True)
        self.http = build_opener(ProxyHandler({}), _NoRedirect())
        context = self.request("GET", "context")
        if Path(context["beads_dir"]).resolve() != self.workspace / ".beads":
            raise ValueError("Beads endpoint does not serve the selected workspace")
        needs = {"issues.create", "issues.get", "issues.claimNext", "dependencies.add",
                 "dependencies.list", "memories.get"}
        if missing := needs - set(context["capabilities"]):
            raise ValueError(f"Beads lacks required operations: {sorted(missing)}")
        # Recorded, not required: the endpoint may advertise an HTTP removal, but the pinned store's own
        # `bd dep remove` is tried first; HTTP is the fallback only when that executable cannot run or refuses
        # the subcommand. The required set is unchanged, so a store that only serves the documented operations
        # still constructs.
        self.capabilities = frozenset(context["capabilities"])
        # Cached removal probe: not asked yet. Two plain flags rather than a `None` sentinel keep the
        # inferred attribute type boolean, so a later True/False assignment stays type-correct.
        self._removal_known = False
        self._removal = False

    def request(self, method, path, body=None, **query):
        token = self.token_file.read_text().strip()
        if not token or len(token.splitlines()) != 1:
            raise ValueError("expected one Beads client token")
        url = self.endpoint + path + ("?" + urlencode(query) if query else "")
        req = Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                      headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with self.http.open(req, timeout=65) as response:
                return json.load(response)
        except HTTPError as exc:
            with exc:
                raise BeadsError(method, path, exc.code, json.load(exc)) from exc

    def issue(self, issue_id):
        return self.request("GET", "issues/" + quote(issue_id, safe=""))

    def create(self, **fields):
        return self.request("POST", "issues", {"actor": "sofa", **fields})

    @staticmethod
    def _edge(dependent, prerequisite, kind):
        """The one spelling of an edge triple: `link` and the removal fallback must name the same edge."""
        return {"issue_id": dependent, "depends_on_id": prerequisite, "type": kind}

    def link(self, dependent, prerequisite, kind):
        edge = self._edge(dependent, prerequisite, kind)
        return self.request("POST", "dependencies:add", {"actor": "sofa", "edges": [edge]})

    def unlink(self, dependent, prerequisite, kind):
        """Remove one dependency edge: `dependent` no longer `kind`-depends on `prerequisite`.

        The removal goes through the store's own `bd dep remove`, so the constructor keeps every capability it
        already required and gains none the pinned server might not serve; when that executable cannot run in
        this environment, or refuses the subcommand, but the store advertises an HTTP removal, the same named
        edge is removed over HTTP instead of reporting a question the store has already answered. The edge
        triple is named explicitly, so a call that removes another edge, or nothing, cannot pass for this one.
        """
        # Checked before the string conversion: `str(None).strip()` is "None", so a missing endpoint would
        # otherwise pass as a named edge and the removal would be sent for an issue called "None".
        if any(value is None or not str(value).strip() for value in (dependent, prerequisite, kind)):
            raise ValueError("unlink requires a dependent, a prerequisite and an edge kind")
        dependent, prerequisite, kind = (str(value).strip() for value in (dependent, prerequisite, kind))
        try:
            available = self.removal_available()
        except ValueError as exc:
            # A probe that could not be asked is not "the store cannot remove": name the edge, so a
            # re-point stops with the triple in hand instead of reading a probe failure as no operation.
            raise ValueError("cannot remove %s -> %s (%s): %s"
                             % (dependent, prerequisite, kind, exc)) from exc
        if not available:
            raise ValueError("pinned Beads has no dependency-removal operation for %s -> %s (%s): this is the "
                             "open design question, never a silent no-op that leaves the old edge as history"
                             % (dependent, prerequisite, kind))
        try:
            return self.native(*self.REMOVAL, dependent, prerequisite, "--type", kind)
        except FileNotFoundError as exc:
            if not self._advertised_removal():
                raise ValueError("bd dep remove cannot run here (%s) and the store advertises no HTTP removal; "
                                 "such a store is the open design question, never a silent no-op" % exc) from exc
            return self._remove_over_http(dependent, prerequisite, kind)
        except (subprocess.SubprocessError, OSError) as exc:
            detail = " ".join(str(getattr(exc, "stderr", "") or getattr(exc, "output", "") or exc).split())[:300]
            # A subprocess failure names its exit status in `returncode`; an OSError names its cause in `errno`.
            # Reading both through one truthiness test lets an absent attribute pass as a real code (and a 0 exit
            # would silently become `errno`), so the exception's own kind picks the field it actually carries.
            code = (getattr(exc, "returncode", None) if isinstance(exc, subprocess.SubprocessError)
                    else getattr(exc, "errno", None))
            code = "unavailable" if code is None else code
            if isinstance(code, int) and self._advertised_removal() and refusal(detail):
                # The executable here refuses the subcommand while the store advertises the removal: ask the
                # store that already answered, instead of reporting a question the store has settled.
                return self._remove_over_http(dependent, prerequisite, kind)
            # The operation exists here (removal_available() said so), so a non-zero exit is about this edge: name
            # the triple and the exit, and never report a real failure as the absence of the operation. No edge
            # state is read on this path, so the message may not claim the edge is still recorded: an absent edge
            # (a retried or concurrently removed re-point) exits non-zero too, and a false state claim would start
            # recovery from a wrong statement about the store.
            raise ValueError("bd dep remove failed for %s -> %s (%s), exit %s: %s; the removal did not succeed, "
                             "so the edge may or may not still be recorded: verify current edge state with "
                             "dependencies.list before retrying, and never treat this as removed"
                             % (dependent, prerequisite, kind, code, detail)) from exc

    # One constant for the subcommand: the probe's answer only means something when it probes the subcommand
    # `unlink` runs, and two separate literals are how a probe and its call drift apart.
    REMOVAL = ("dep", "remove")
    REMOVAL_PROBE = (*REMOVAL, "--help")
    # The adapter's capability names come from the context document and are dotted (`dependencies.add`), so the
    # removal is looked for under that spelling; the colon form is accepted too because the HTTP operation path
    # uses one (`dependencies:add`) and a server that lists capabilities in path form would otherwise be missed.
    REMOVAL_CAPABILITIES = ("dependencies.remove", "dependencies:remove")
    # The HTTP operation path, spelled like `dependencies:add`. It is a fallback for a store whose executable
    # cannot run here, not the preferred transport: the guarded `bd dep remove` call stays the first choice.
    REMOVAL_HTTP = "dependencies:remove"

    def _advertised_removal(self):
        """Whether the store's own capability document advertises an HTTP dependency removal."""
        return any(name in getattr(self, "capabilities", frozenset()) for name in self.REMOVAL_CAPABILITIES)

    def _remove_over_http(self, dependent, prerequisite, kind):
        """Remove the named edge through the advertised operation, with the same edge triple `link` sends.

        The body mirrors `dependencies:add` because no reachable store here serves a removal: the pinned 1.3.4
        context advertises none, so this shape is unverified against one that does. A rejected request raises
        `BeadsError` with the HTTP status and problem code, so an unsupported shape fails loudly and never
        passes for a removed edge; capturing that operation's real contract is the open follow-up item.
        """
        edge = self._edge(dependent, prerequisite, kind)
        return self.request("POST", self.REMOVAL_HTTP, {"actor": "sofa", "edges": [edge]})

    def removal_available(self):
        """Whether the pinned store can remove a dependency edge: the executable answer to the criterion.

        An advertised removal is proof enough. Otherwise the store's own `bd dep remove` is asked, so the
        operation's absence is reported as False. A probe that cannot be asked (`bd` not on PATH) raises:
        "I could not ask" must never be recorded as "the store cannot remove". The answer is cached, so a
        re-point's several edges cost one probe rather than one subprocess each.
        """
        if getattr(self, "_removal_known", False):
            return self._removal
        if self._advertised_removal():
            self._removal_known, self._removal = True, True
            return True
        try:
            self.native(*self.REMOVAL_PROBE)
        except FileNotFoundError as exc:
            raise ValueError("cannot probe dependency removal: bd is not on PATH") from exc
        except subprocess.CalledProcessError as exc:
            detail = " ".join(str(getattr(exc, "stderr", "") or getattr(exc, "output", "") or exc).split())[:300]
            # Only the CLI refusing the subcommand is an answer about the store. An unreadable store or a
            # broken install is "could not ask", and the docstring's rule forbids reporting that as "the
            # store cannot remove": the caller must not read a failed probe as a verdict on the pinned bd.
            if refusal(detail):
                # The pinned bd refuses the subcommand: no removal operation exists.
                self._removal_known, self._removal = True, False
                return False
            raise ValueError("cannot probe dependency removal (bd exit %s): %s"
                             % (exc.returncode, detail)) from exc
        except OSError as exc:
            raise ValueError("cannot probe dependency removal: %s" % exc) from exc
        self._removal_known, self._removal = True, True
        return True

    def claim_next(self, actor, queue):
        if not actor.strip():
            raise ValueError("claim requires a named actor")
        return self.request("POST", "issues:claimNext", {"actor": actor},
                            label="sofa:q-" + queue, unassigned="true").get("claimed")

    def native(self, *args):
        args, spilled = _spill_metadata(args)
        try:
            return subprocess.check_output(["bd", "-C", str(self.workspace), "--sandbox", "--actor", "sofa",
                                            *args], text=True)
        finally:
            if spilled is not None:
                spilled.unlink(missing_ok=True)

    def step_ready(self, queue, *, actor=None, priority=None, step=None):
        cursor = ["--label", "sofa:next-" + step] if step else ["--exclude-label", "sofa:step-pending"]
        args = ["ready", "--label", "sofa:q-" + queue, *cursor,
                "--unassigned", "--sort", "oldest", "--limit", "0", "--json"]
        if actor is not None:
            args += ["--actor", actor, "--claim", "--priority", str(priority)]
        return json.loads(self.native(*args))

    def release(self, item, actor):
        self.native("update", item, "--if-assignee", actor, "--if-status", "in_progress",
                    "--status", "open", "--assignee", "")

    def project_step(self, item, run, actor, trace, pin, output):
        if pin["step"] != "separate-defects" or pin.get("policy"):
            from sofa.planning import project
            return project(self, item, run, actor, trace, pin, output)
        issue = self.issue(item)
        meta = issue["metadata"]["sofa"]
        if trace in meta.get("step_runs", []):
            return
        # One guarded mutation: record the result and release the owner together.
        meta.update(step_runs=[*meta.get("step_runs", []), trace], last_step_run=run,
                    process_version=pin["version"], workspace=pin["workspace"],
                    next_step=("human-gate" if output["disposition"] == "clarification-needed"
                               else pin["next"]), work_class=output["work_class"],
                    disposition=output["disposition"])
        self.native("update", item, "--if-assignee", actor, "--if-status", "in_progress",
                    "--metadata", json.dumps(issue["metadata"]), "--add-label", "sofa:step-pending",
                    "--add-label", "sofa:next-" + meta["next_step"],
                    "--status", "open", "--assignee", "")

    def manual_gate(self, waiter, question):
        # v1.3.4's HTTP create operation cannot set await_type; use the native gate, not a label.
        return json.loads(self.native("gate", "create", "--type", "manual", "--blocks", waiter,
                                      "--title", question, "--json"))

    def remember(self, key, text, task, step_run):
        if not all(s.strip() for s in (key, text, task, step_run)):
            raise ValueError("project memory requires a key, content, source task and step run")
        value = {"text": text, "source_task": task, "source_step_run": step_run}
        self.native("remember", "--key", key, "--", json.dumps(value))
        return self.recall(key)

    def recall(self, key):
        return json.loads(self.request("GET", "memories/" + quote(key, safe=""))["value"])
