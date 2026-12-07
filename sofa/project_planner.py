"""Bind the Chufu planning graphs to project-owned issues and one approved static model."""

import json
import os
import sqlite3
from contextlib import closing
from functools import partial
from pathlib import Path

from .activity import activity, record
from .gateway import json_body, local_json
from .ledger import Ledger, Refused, encode
from .opencode import run_turn
from .planning import PLANNING_PROCESSES
from .profile import ROOT, digest, load_profile, resource
from .project import serving
from .project_config import MODELS, local_file, model_inventory, read_json, selection, state_dir, validate_timing, write_json
from .runner import bundle_for_step, classification_schema, dispatch
from .research import CLASSIFIERS, check_sandbox


def bindings(repo, cfg, template):
    private = state_dir(repo)
    op = read_json(local_file(private, "operator.json"))
    validate_timing(op["timeout"], op.get("final_answer_reserve_seconds", 0))
    models = cfg["models"]
    if isinstance(models, str):
        folder = MODELS if models.startswith("shared:") else repo/".sofa"
        models = read_json(local_file(folder, models.removeprefix("shared:")))
    if models not in ({"planner": op["model"]}, {"planner": "operator-selected"}):
        raise ValueError("project model differs from approved static binding; rerun init --workflow chufu")
    if not (private/"ledger.db").is_file():
        raise ValueError("missing project ledger; restore it before launch")
    p, versions = load_profile()
    overrides = cfg["skills"]
    if not isinstance(overrides, dict):
        raise ValueError("skills must map skill IDs to project-relative files")
    files = {key: resource(ROOT, key) for key in versions}
    for skill, path in overrides.items():
        matches = [k for k in files if k.endswith("/" + skill + "/SKILL.md")]
        if len(matches) != 1:
            raise ValueError("unknown project skill: " + skill)
        if isinstance(path, str) and path.startswith("shared:"):
            shared_skill = path.removeprefix("shared:")
            candidates = [k for k in files if k.endswith("/"+shared_skill+"/SKILL.md")]
            if len(candidates) != 1:
                raise ValueError("unknown shared skill: " + shared_skill)
            files[matches[0]] = resource(ROOT, candidates[0])
        else:
            files[matches[0]] = local_file(repo/".sofa", path)
        versions[matches[0]] = digest(files[matches[0]].read_bytes())
    if (set(template) != {"planner", "processes"} or template["planner"] != "chufu"
            or not isinstance(template["processes"], list) or not template["processes"]
            or not all(isinstance(n, str) and n in PLANNING_PROCESSES for n in template["processes"])):
        raise ValueError("expected named Chufu planning processes")
    return op, p, files, versions, digest(encode([template, op, versions]).encode())


def steps(repo, cfg, template):
    op, p, files, versions, stamp = bindings(repo, cfg, template)
    skills = {Path(key).parent.name: dict(skill=Path(key).parent.name, skill_source=str(path),
                                          skill_version=versions[key])
              for key, path in files.items() if key.endswith("/SKILL.md")}
    return {proc["name"] + "." + step: dict(type="chore", timeout_seconds=op["timeout"]+30,
                queue=proc["in"], cursor=step, process=proc["name"], stamp=stamp, model=op["model"],
                **skills[p["steps"][step]["skill"]])
            for proc in p["processes"] if proc["name"] in template["processes"]
            for step in proc["graph"].split(" -> ")
            if step != "reproduce"}  # Reproduction requires revision-bound operator/sensor evidence.


def health(repo, *, research=True):
    private = state_dir(repo)
    op = read_json(local_file(private, "operator.json"))
    check_model(op)
    if research:
        check_research(op)
    return op["model"], *ledger_status(repo)


def check_model(op):
    models = model_inventory(op["base"])
    if op["model"] not in models:
        available = "does not advertise it" if models else "returned an empty inventory"
        raise Refused(f"{op['base']}/models {available}; load the configured model {op['model']} on the "
                      "server, or select another available model with sofa init . --workflow chufu")
    return models[op["model"]]


def ledger_status(repo):
    with closing(sqlite3.connect((state_dir(repo)/"ledger.db").as_uri()+"?mode=ro", uri=True)) as db:
        paused, = db.execute("SELECT paused FROM pool").fetchone()
        active = db.execute("SELECT id FROM runs WHERE state NOT IN ('done','failed','cancelled')").fetchone()
        held = db.execute("SELECT key FROM holds LIMIT 1").fetchone()
    return paused, active[0] if active else None, held[0] if held else None


class StaticModel:
    def __init__(self, op, log=None, *, schema=None, research=False):
        self.op = op
        self.log = log
        self.schema = schema
        self.research = research
        self.strata = False
        self.previous_request = None
        self.previous_messages = []
        self.previous_tools = None

    def health(self, route):
        if route["model"] != self.op["model"]:
            raise Refused("route differs from the approved static model")
        self.strata = check_model(self.op).get("owned_by") == "strata"
        if self.research:
            check_research(self.op)

    def reset_at(self):
        return None  # No subscription or calendar budget for the local route.

    def infer(self, request, route, messages, max_output, *, tools=None, timeout=None):
        body = dict(model=route["model"], messages=messages, stream=False)
        if tools:
            body.update(tools=tools, tool_choice="required")
        elif self.schema is not None and self.strata:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "sofa_classification", "strict": True, "schema": self.schema}}
        if max_output is not None:
            body["max_tokens"] = max_output
        url = self.op["base"]+"/chat/completions"
        if self.log:
            prefix = len(self.previous_messages)
            if self.previous_request and messages[:prefix] == self.previous_messages:
                delta = []
                for m in messages[prefix:]:
                    if m["role"] == "assistant":
                        delta.append({"from_response": self.previous_request})
                    elif m["role"] == "tool":
                        delta.append({"from_tool_result": m["tool_call_id"]})
                    else:
                        delta.append(m)
                logged = {**body, "messages": delta}
                history = dict(history_from=self.previous_request, prefix_messages=prefix)
                if tools and tools == self.previous_tools:
                    del logged["tools"]
                    history["tools_from"] = self.previous_request
                self.log("provider.request", request=request, url=url, body=logged, **history)
            else:
                self.log("provider.request", request=request, url=url, body=body)
            self.previous_request, self.previous_messages = request, list(messages)
            self.previous_tools = tools
        def received(status, raw):
            self.log("provider.response", request=request, status=status, body=json_body(raw))
        wait = self.op["timeout"] if timeout is None else min(timeout, self.op["timeout"])
        data, _ = local_json(url, {"X-Request-ID": request}, body, wait,
                             on_response=received if self.log else None)
        if data.get("model") != route["model"] or not data.get("id"):
            raise Refused("missing provider receipt or response from a different model")
        return (data["id"], route, data["usage"]["prompt_tokens"], data["usage"]["completion_tokens"], data["choices"])


class LocalTraces:
    def __init__(self, private):
        self.private = private

    def publish(self, row, usage):
        pin = json.loads(row["pin"])
        retro = json.loads(row["output"])["retrospective"]
        if "step_log" in pin:
            step_log = Path(pin["step_log"])
            local_file(step_log.parent, step_log.name)
            path = step_log.with_suffix(".retro.jsonl")
            data = retro
        else:
            # Only pre-upgrade runs lack a pinned transcript; replay their original trace format.
            directory = self.private/"traces"
            directory.mkdir(mode=0o700, exist_ok=True)
            path = directory/(row["trace"]+".json")
            data = dict(run=row, requests=usage)
        if path.exists():
            if read_json(local_file(path.parent, path.name)) != data:
                raise Refused(f"conflicting planning artifact: {path}")
        else:
            write_json(path, data)
            activity("step.retrospective", issue=row["item"], step=row["step"], run=row["id"],
                     trace=str(path), retrospective=retro)


def main():
    repo = Path(os.environ["SOFA_PROJECT_ROOT"]).resolve(strict=True)
    private = state_dir(repo)
    path = local_file(Path(os.environ["SOFA_STEP_LOG_DIR"]), os.environ["SOFA_STEP_LOG"])
    log = partial(record, path)
    try:
        plan(repo, private, log, path)
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"
        log("worker.error", error=detail)
        activity("step.error", issue=os.environ["SOFA_ISSUE_ID"], step=os.environ["SOFA_STEP"],
                 step_log=str(path), error=detail)
        raise


def plan(repo, private, log, path):
    from .controller import ACTOR
    cfg, source, _ = selection(repo)
    op, p, files, versions, stamp = bindings(repo, cfg, read_json(source))
    if stamp != os.environ["SOFA_CONFIG_PIN"]:
        raise Refused("project settings changed; drain and relaunch")
    process, step = os.environ["SOFA_STEP"].split(".")

    def pinned(name):
        data = files[name].read_bytes()
        if digest(data) != versions[name]:
            raise Refused("skill or vocabulary changed during dispatch")
        return data.decode("utf-8-sig")

    settings = dict(strata_model=op["model"], copilot_variants={}, step_timeout=str(op["timeout"])+"s",
                    gate_timeout="7d", recent_closed_window="30d", diagnostic_task_limit=3,
                    budget_classes={k: dict(tokens=262144, usd=0) for k in ("minimal", "standard", "generous")},
                    host_limits=dict(cpu=1, memory_bytes=64<<20, workspace_bytes=64<<20,
                                     min_free_memory_bytes=128<<20, min_free_disk_bytes=256<<20))
    bundle = bundle_for_step(settings, p, versions, stamp, pinned, process, step, op["owner"])
    bundle["final_answer_reserve_seconds"] = op.get("final_answer_reserve_seconds", 0)
    bundle["prompt"] += "\nUse the shortest answer that satisfies this step. Don't repeat the issue or omit required evidence."
    research = step in CLASSIFIERS
    model = StaticModel(op, log, schema=classification_schema(bundle) if step == "separate-defects" else None,
                        research=research)
    with serving(repo, os.environ) as store:
        dispatch(Ledger(private/"ledger.db"), store, LocalTraces(private), model, bundle,
                 routes=bundle["routes"], output_cap=op.get("output"), checkout=repo, state=private,
                 transport=partial(run_turn, record=log), owned=(os.environ["SOFA_ISSUE_ID"], ACTOR), record=log,
                 step_log=path, research=research)


def check_research(op):
    if op.get("source_research") != "offline-read-only":
        raise Refused("classification now reads committed source and tests; run sofa init . --workflow chufu "
                      "to approve sending source evidence to the selected local model")
    check_sandbox()
