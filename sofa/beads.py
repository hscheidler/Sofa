"""M1.1 work-store adapter. All HTTP requests stay on the operator's loopback service."""

import ipaddress
import json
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

    def link(self, dependent, prerequisite, kind):
        edge = {"issue_id": dependent, "depends_on_id": prerequisite, "type": kind}
        return self.request("POST", "dependencies:add", {"actor": "sofa", "edges": [edge]})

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
            from .planning import project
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
