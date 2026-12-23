"""Bind the Chufu planning graphs to project-owned issues and operator-approved models."""

import json
import os
import sqlite3
import sys
from contextlib import closing
from typing import Any, NamedTuple
from functools import partial
from pathlib import Path
from urllib.error import HTTPError

from .activity import activity, record
from .gateway import (NotDispatched, daily_budget_reason, daily_budget_reset, json_body, local_json,
                      reported_usage_cost)
from . import gateway_optimizer
from diwan import Ledger, Refused, encode
from .opencode import run_turn
from .profile import ROOT, digest, load_profile, profile_name, resource
from .project import serving
from .project_config import (DEFAULT_VERIFIER_OUTPUT_TOKENS, classifier_deployments, classifier_headers,
                             context_tokens, ledger_path, load_workflow, local_file, local_models,
                             model_inventory, project_models, read_json, state_dir, validate_timing,
                             write_json, write_jsonl)
from .runner import answer_schema, bundle_for_step, dispatch, reserve_classes
from .research import RESEARCH_STEPS, check_sandbox


class Bindings(NamedTuple):
    '''Named result of bindings(): approved profile, files, config stamp; positions kept for [:5] callers.'''

    op: Any
    profile: Any
    files: Any
    versions: Any
    stamp: str
    declared: str
    project: Any


def stamp_bytes(payload):
    '''UTF-8 bytes the config stamp hashes; named so the digest input stays visible.'''
    return payload.encode()


DECLARED_PROFILE_ENV = "SOFA_DECLARED_PROFILE"


def scan_command():
    '''The subprocess a compute producer runs: this checkout's scanner, isolated from the caller's sys.path.

    `-I` keeps the worker's PYTHONPATH and user site-packages out of the scan, so the module loaded is the one
    beside this file and not one the run injected. The module reads SOFA_PROJECT_ROOT and the state dir itself
    at run time; the planner passes neither, so a chore emitted under one root cannot be replayed against
    another. Named here so the emitted command has one definition the tests and the planner share.
    '''
    return [sys.executable, "-I", str(Path(__file__).with_name("self_improvement.py")), "--scan"]


def quality_scan_command():
    '''The subprocess the monthly quality heatmap compute producer runs.'''
    return [sys.executable, "-I", str(Path(__file__).with_name("quality_scan.py")), "--scan"]


def retrospective_review_command():
    '''The subprocess the weekly retrospective memory review producer runs.'''
    return [sys.executable, "-I", str(Path(__file__).with_name("self_improvement.py")), "--review"]


def quality_review_command(mode):
    '''The subprocess a scheduled quality review producer runs (project-wide or daily component).'''
    return [sys.executable, "-I", str(Path(__file__).with_name("quality_scan.py")),
            "--review", mode]


def declared_profile(declared):
    '''Refuse when SOFA_DECLARED_PROFILE and the workflow's declared profile disagree.

    The runner stamps the profile it launched a step for; a workflow file on disk that names another profile, or
    none at all, is a stale descriptor. Refuse by name instead of letting a later lookup raise KeyError (or,
    worse, run another project's graph). The comparison is against the recomputed declared name, never against
    the profile's project: a project name and a profile name are different axes. The signature takes only the
    declared name; the gate reads the ambient environment, so no caller injects one.
    '''
    launched = str(os.environ.get(DECLARED_PROFILE_ENV) or "").strip()
    if not launched:
        raise Refused("SOFA_DECLARED_PROFILE is unset but the workflow declares profile %r; the sofa runner "
                      "refuses a descriptor whose declared profile it cannot confirm" % (declared,))
    if launched != declared:
        raise Refused("SOFA_DECLARED_PROFILE is %r but the workflow declares profile %r; the sofa runner "
                      "refuses a descriptor from another profile" % (launched, declared))
    return declared


def bindings(repo, cfg, template):
    private = state_dir(repo)
    op = read_json(local_file(private, "operator.json"))
    validate_timing(op["timeout"], op.get("final_answer_reserve_seconds", 0))
    models = project_models(repo, cfg["models"])
    if models["planner"] not in (op["model"], "operator-selected"):
        raise ValueError("project model differs from approved static binding; rerun init --workflow chufu")
    if models.get("verifier") not in (None, op.get("verifier_model")):
        raise ValueError("project verifier differs from the approved binding; rerun init --workflow sofa")
    if classifier_deployments(models) != op.get("classifier_deployments", {}):
        raise ValueError("classification pool differs from approved binding; rerun init --workflow chufu")
    if not ledger_path(repo).is_file():
        raise ValueError("missing project ledger; restore it before launch")
    declared = profile_name(template)
    p, versions = load_profile(name=declared)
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
    processes = {proc["name"] for proc in p["processes"]}
    if (set(template) - {"profile", "planner", "processes"} or not isinstance(template.get("processes"), list)
            or not template["processes"] or not all(isinstance(n, str) and n in processes for n in template["processes"])):
        raise ValueError("expected named processes from the selected profile")
    return Bindings(op, p, files, versions, digest(stamp_bytes(encode([template, op, versions]))), declared, p["project"])


def steps(repo, cfg, template):
    op, p, files, versions, stamp = bindings(repo, cfg, template)[:5]
    declared = profile_name(template) if ("profile" in template or "planner" in template) else str(p.get("project") or "")
    resolved = str(p.get("project") or "")
    daily = project_models(repo, cfg["models"]).get("daily_requests", {})
    skills = {Path(key).parent.name: dict(skill=Path(key).parent.name, skill_source=str(path),
                                          skill_version=versions[key])
              for key, path in files.items() if key.endswith("/SKILL.md")}
    result = {}
    quality_result = {}
    retrospective_result = {}
    operations_result = {}
    for proc in p["processes"]:
        # The project controller schedules single-queue, model-only planning steps. The implementation
        # process is built below; validate-and-merge and the scheduled producers are not scheduled here.
        # A compute-only producer runs its graph as subprocess chores, not queue-served model turns, so its
        # list-valued `in` is admitted here; every other non-string `in` stays dropped. The command names the
        # scanner module beside this file; the module itself reads SOFA_PROJECT_ROOT and the state dir at run time.
        compute_producer = (proc["name"] == "self-improvement"
                            and isinstance(proc.get("in"), list))
        retrospective_producer = (proc["name"] == "retrospective-review"
                                  and isinstance(proc.get("in"), list))
        from .quality import QUALITY_PROCESS_ENTRY_STEPS, QUALITY_PROCESS_MODES
        quality_producer = (proc["name"] in QUALITY_PROCESS_MODES
                            and isinstance(proc.get("in"), list))
        if (proc["name"] not in template["processes"] or proc["name"] in ("implement", "validate-and-merge")
                or not (isinstance(proc.get("in"), str) or compute_producer or quality_producer
                        or retrospective_producer)):
            continue
        if retrospective_producer:
            entry_step = proc["graph"].split("->")[0].strip()
            retrospective_result[proc["name"] + "." + entry_step] = dict(
                type="chore", timeout_seconds=max(8 * op["timeout"], 1800), process=proc["name"],
                stamp=stamp, command=retrospective_review_command(), next=None)
            continue
        if quality_producer:
            mode = QUALITY_PROCESS_MODES[proc["name"]]
            entry_step = QUALITY_PROCESS_ENTRY_STEPS[proc["name"]]
            if mode == "heatmap":
                command = quality_scan_command()
                timeout = max(8 * op["timeout"], 1800)
            elif mode == "project":
                command = quality_review_command(mode)
                timeout = max(12 * op["timeout"], 3600)
            else:
                # A daily review now runs every area perspective for one component in a single chore.
                command = quality_review_command(mode)
                timeout = max(16 * op["timeout"], 3600)
            quality_result[proc["name"] + "." + entry_step] = dict(
                type="chore", timeout_seconds=timeout, process=proc["name"], stamp=stamp,
                command=command, next=None)
            continue
        result_target = operations_result if proc["name"] == "operations-planning" else result
        for step in (s.strip() for s in proc["graph"].split("->")):
            spec = p["steps"].get(step)
            if compute_producer:
                # No queue or cursor: nothing serves this leg, a subprocess runs it.
                if spec is None or spec.get("mechanism") != "compute":
                    continue
                descriptor = dict(
                    type="chore", timeout_seconds=max(4 * op["timeout"], 600), process=proc["name"],
                    stamp=stamp, command=scan_command(), next=None)
                result[proc["name"] + "." + step] = descriptor
                continue
            if spec is None or spec.get("mechanism") != "model" or step == "reproduce":
                # Reproduction requires revision-bound operator/sensor evidence and is not scheduled.
                continue
            slots = classification_slots(op, proc["name"], step)
            extras = dict(slots)
            if extras and daily:
                extras["daily_requests"] = daily
            route_op = define_done_op(op) if step == "define-done" else op
            result_target[proc["name"] + "." + step] = dict(
                type="chore", timeout_seconds=op["timeout"]+30, queue=proc["in"], cursor=step,
                process=proc["name"], stamp=stamp, model=classifier_op(route_op, step)["model"],
                **({"first": True} if step == "separate-defects" else {}),
                **extras,
                **skills[p["steps"][step]["skill"]])
    if "implement" in template["processes"]:
        from .implement import MODEL as IMPLEMENT_MODEL, VERIFY as IMPLEMENT_VERIFY
        proc, = [q for q in p["processes"] if q["name"] == "implement"]
        queue = proc["in"][0]
        for index, step in enumerate(s.strip() for s in proc["graph"].split("->")):
            spec = p["steps"][step]
            # A model turn is bounded by the step timeout; a compute step runs the whole check suite.
            timeout = op["timeout"] + 30 if step in IMPLEMENT_MODEL else max(4 * op["timeout"], 600)
            desc = dict(type="task", timeout_seconds=timeout, queue=queue, cursor=step,
                        process="implement", stamp=stamp, delivery=True)
            if index == 0:
                desc["first"] = True
            if step in IMPLEMENT_MODEL:
                desc["model"] = op.get("verifier_model") if step in IMPLEMENT_VERIFY else op["model"]
                desc.update(skills[spec["skill"]])
            result["implement." + step] = desc
    if "validate-and-merge" in template["processes"]:
        from .implement import VALIDATE_MODEL
        proc, = [q for q in p["processes"] if q["name"] == "validate-and-merge"]
        for step in (s.strip() for s in proc["graph"].split("->")):
            spec = p["steps"][step]
            # The review fans out several per-perspective turns in one worker, so its deadline covers them all.
            timeout = (10 * op["timeout"] if step == "adversarial-review" else max(4 * op["timeout"], 600))
            desc = dict(type="task", timeout_seconds=timeout, queue=proc["in"], cursor=step,
                        process="validate-and-merge", stamp=stamp, delivery=True)
            if step in VALIDATE_MODEL:
                # Review and risk audit are independent verifier turns; merge-conflict edits the branch and
                # runs on the implementer model, matching Worker.route's VERIFY set. The controller uses this
                # field to label the active step and to defer the model that actually timed out.
                model = ((op.get("verifier_model") or op["model"])
                         if step in ("adversarial-review", "risk-audit") else op["model"])
                desc["model"] = model
                desc.update(skills[spec["skill"]])
            result["validate-and-merge." + step] = desc
    if "internal-defect" in template["processes"]:
        # reproduce creates a per-issue worktree and runs the project checks on the model's failing test, so it is
        # a delivery step; the rest of the defect graph stays on the planning path.
        proc, = [q for q in p["processes"] if q["name"] == "internal-defect"]
        result["internal-defect.reproduce"] = dict(
            type="chore", timeout_seconds=max(4 * op["timeout"], 600), queue=proc["in"], cursor="reproduce",
            process="internal-defect", stamp=stamp, delivery=True,
            model=op.get("verifier_model") or op["model"], **skills[p["steps"]["reproduce"]["skill"]])
    # Every emitted step carries the workflow's declared profile name and the resolved
    # profile so the controller can pass them into the worker env. Without these keys the
    # worker env receives empty strings and every step refuses its profile gate.
    for spec in result.values():
        spec["declared_profile"] = declared
        spec["resolved_profile"] = resolved
    planning_order = (p.get("scheduling") or {}).get("planning_order")
    # Only an absent (or explicitly null) key means "no declared order": a present but
    # empty or malformed list leaves every emitted step undeclared, which must be refused
    # loudly rather than served in graph emission order.
    ordered_result = result if planning_order is None else ordered(result, planning_order)
    for spec in operations_result.values():
        spec["declared_profile"] = declared
        spec["resolved_profile"] = resolved
    ordered_result.update(operations_result)
    for spec in quality_result.values():
        spec["declared_profile"] = declared
        spec["resolved_profile"] = resolved
    ordered_result.update(quality_result)
    for spec in retrospective_result.values():
        spec["declared_profile"] = declared
        spec["resolved_profile"] = resolved
    ordered_result.update(retrospective_result)
    return ordered_result


def ordered(result, declared):
    """Return the emitted steps in the profile's declared `scheduling.planning_order`.

    The served order is declared, not inferred: the controller reverses nothing
    (src/sofa/controller.py ordered_steps), so the order an operator reads in the
    profile is the order work is served in. A declared key the template did not
    emit is dropped (the template subset filter, tests/sofa/test_profile.py), and
    an emitted key the profile does not declare is refused at load instead of
    being served last without anyone noticing. Every undeclared emitted key is
    named in one message, so one config edit settles the whole list; a present but
    empty list declares nothing, so that same message names every emitted step,
    and a value that is not a list of step-key strings is refused by name instead
    of admitting a string and failing later with a bare KeyError."""
    # An empty list is a list: it declares nothing, so it must fail on the missing-key
    # message that names every emitted step, not on a shape error naming none of them.
    if not isinstance(declared, list) or not all(isinstance(k, str) and k for k in declared):
        raise ValueError("scheduling.planning_order must be a list of step keys")
    # A repeated key leaves the served position ambiguous: the position map would keep the
    # last index silently, so the operator's first entry would never be honoured.
    repeated = sorted({key for key in declared if declared.count(key) > 1})
    if repeated:
        raise ValueError("scheduling.planning_order repeats step key(s): " + ", ".join(repeated))
    missing = [key for key in result if key not in declared]
    if missing:
        raise ValueError("scheduling.planning_order does not declare emitted step(s): " + ", ".join(missing))
    position = {key: index for index, key in enumerate(declared)}
    return dict(sorted(result.items(), key=lambda item: position[item[0]]))


def pool_members(op):
    """The ids of the operator's approved classification pool, in declared order; [] when none.

    A pool is the approval of which models may route classification, so a member id outside it is not a
    classification route and nothing here falls back to an alias the operator did not approve."""
    pools = op.get("pools")
    members = pools.get("classification") if isinstance(pools, dict) else None
    if not isinstance(members, list):
        return []
    # A repeated member would emit the same slot twice, and the ledger admits one active run per
    # classification slot, so the duplicate would be refused instead of run. Keep the first mention.
    unique = []
    for member in members:
        if isinstance(member, str) and member and member not in unique:
            unique.append(member)
    return unique


def classification_model(op, *, resolved=False):
    """The classification-pool member a classification step resolves to, or None when none is approved.

    The first member is the default. An explicit `classifier_model` must name a member, so a stale alias
    that left the pool is refused by name instead of routed. `resolved` marks an op select_model already
    resolved for this run; only then is the op's own model kept, because a raw planner model that happens
    to be in the pool must not override the operator's explicit classifier_model."""
    members = pool_members(op)
    chosen = op.get("classifier_model")
    if not members:
        return chosen if isinstance(chosen, str) and chosen else None
    if chosen and chosen not in members:
        raise Refused(f"classifier_model {chosen!r} is not a member of pools.classification {members!r}")
    if resolved:
        return op["model"] if op.get("model") in members else None
    return chosen or members[0]


def classification_slots(op, process, step):
    """The descriptor's `slots` when this step spreads classification over the approved pool, else {}.

    Only the intake classifier fans out: several members classify one item's category at once, so the
    emitted step offers every pool member and the worker records which slot it was given."""
    if (process, step) != ("internal-intake", "separate-defects") or op.get("classifier_model"):
        return {}
    if members := pool_members(op):
        return {"slots": members}
    deployments = op.get("classifier_deployments") or {}
    return {"slots": [op["model"], *deployments]} if deployments else {}


def select_model(private, op, slot):
    """The planner op re-based onto the classification route a worker's slot names, else `op` unchanged.

    A slot names an approved pool member (`pools.classification`) or a catalog deployment
    (`classifier_deployments`). Either way the planner's base is replaced, because the planner model is not
    what the worker calls; a pooled member also keeps the pool's per-token rates, so a free classification
    route reserves no budget the planner's metered rates would otherwise be charged for. A slot naming
    neither is refused by name. A pooled member carries the operator's gateway base and nothing else, so
    check_model refuses it by name when the operator approved no gateway, instead of sending a hosted model
    name to the planner's local base."""
    if slot is None or slot == op["model"]:
        return op
    members = pool_members(op)
    # The approved-deployments read is the two-argument form so the pinned shape holds, and the `or {}`
    # still keeps an explicit null in operator.json from reaching the slot lookups below as None.
    deployments = op.get("classifier_deployments", {}) or {}
    gateway = op.get("classifier_gateway")
    if slot in members:
        route = {"base": gateway, "model": slot, "deployment": deployments.get(slot),
                 "input_usd_per_token": op.get("classifier_input_usd_per_token", 0),
                 "output_usd_per_token": op.get("classifier_output_usd_per_token", 0)}
    elif slot in deployments:
        route = {"base": gateway, "model": slot, "deployment": deployments[slot]}
    else:
        raise Refused("classifier not in approved pool")
    return {**op, **route, "gateway_headers": classifier_headers(private)}


def classifier_op(op, step, *, resolved=False):
    """The operator's classifier model for a classification step, or the planner op unchanged.

    Classification is high-volume routing, so the operator approves a classification pool
    (`pools.classification`, the gateway's flat-rate ``strata`` alias first) and a classification step
    resolves to that pool's member while plans and implementations run on the planner model. A free route
    carries zero per-token rates, so no budget is reserved; the planner op is never relabelled with a model
    name the pool does not contain."""
    from .research import CLASSIFIERS
    if step not in CLASSIFIERS:
        return op
    model = classification_model(op, resolved=resolved)
    if model is None:
        return op
    # A classification route is not the planner route: a deployment the planner op carries names the planner's
    # gateway deployment, so keeping it on a pool member made StaticModel.infer assert the planner's deployment
    # ID against the classifier reply and refuse a correct classification. The member's own catalog deployment
    # (classifier_deployments) is the one the gateway serves it under; a member without one carries none, and an
    # op that already routes this very model keeps its deployment untouched.
    route = {"model": model, "input_usd_per_token": op.get("classifier_input_usd_per_token", 0),
             "output_usd_per_token": op.get("classifier_output_usd_per_token", 0)}
    if model != op["model"]:
        route["deployment"] = (op.get("classifier_deployments") or {}).get(model)
    return {**op, **route}


def define_done_op(op):
    """Route define-done on the independent verifier model and rates.

    The profile model rule and requirements put definition of done under a model different from the
    implementer, including on fallback.  The operator binds one implementer and one verifier; planning
    steps otherwise run on the implementer's ``model``, so define-done would collide with the ledger's
    independence check unless it is rebased onto the verifier route here.
    """
    verifier = op.get("verifier_model")
    if not isinstance(verifier, str) or not verifier.strip() or verifier == op.get("model"):
        return op
    output = op.get("verifier_output")
    if type(output) is not int or output <= 0:
        output = max(int(op.get("output") or 0), DEFAULT_VERIFIER_OUTPUT_TOKENS)
    return {**op, "model": verifier,
            "input_usd_per_token": op.get("verifier_input_usd_per_token", 0),
            "output_usd_per_token": op.get("verifier_output_usd_per_token", 0),
            "output": output}


def health(repo, *, research=True, slot=None, step=None):
    private = state_dir(repo)
    # A classification step is served by the operator's local classifier (classifier_op), so report and health-check
    # the model that will actually run it, not the planner the step is otherwise labelled with.
    op = classifier_op(select_model(private, read_json(local_file(private, "operator.json")), slot), step,
                       resolved=slot is not None)
    if step == "define-done":
        op = define_done_op(op)
    check_model(op)
    if research:
        check_research(op)
    return op["model"], *ledger_status(repo)


class InventoryUnavailable(Refused):
    pass


def check_model(op):
    if not isinstance(op.get("base"), str) or not op["base"]:
        # A pooled classification slot carries no base of its own: without the operator's classifier_gateway
        # the hosted model name would be sent to the local planner base, so refuse by name instead.
        raise InventoryUnavailable(f"no approved gateway base for model {op['model']}; set classifier_gateway in "
                                   "operator.json before dispatching it")
    try:
        models = model_inventory(op["base"], headers=op.get("gateway_headers"))
    except OSError as exc:
        raise InventoryUnavailable(f"cannot reach {op['base']}/models: {exc}") from exc
    if op["model"] not in models:
        available = "does not advertise it" if models else "returned an empty inventory"
        raise InventoryUnavailable(f"{op['base']}/models {available}; load the configured model {op['model']} on the "
                                   "server, or select another available model with sofa init . --workflow chufu")
    return models[op["model"]]


def ledger_status(repo):
    with closing(sqlite3.connect((ledger_path(repo)).as_uri()+"?mode=ro", uri=True)) as db:
        paused, = db.execute("SELECT paused FROM pool").fetchone()
        active = [r[0] for r in db.execute("SELECT item FROM runs WHERE state NOT IN ('done','failed','cancelled')")]
        held = db.execute("SELECT key FROM holds LIMIT 1").fetchone()
    return paused, active, held[0] if held else None


def structured_output_unsupported(exc):
    """True when a gateway refusal names structured output, so the caller retries once without the parameter.

    A provider that does not support `response_format` answers 400/422 with the offending field in its body.
    The body is read here, so this must run before any classification that also reads it (the code checks only
    the status, so reading is safe either way)."""
    if getattr(exc, "code", None) not in (400, 422):
        return False
    try:
        with exc:
            detail = exc.read().decode("utf-8", "replace").lower()
    except (OSError, AttributeError, ValueError):
        return False
    return any(token in detail for token in ("response_format", "json_schema", "structured output",
                                             "structured_output", "json mode", "json_mode"))


class StaticModel:
    def __init__(self, op, log=None, *, schema=None, research=False, repo=None):
        self.op = op
        self.log = log
        self.repo = Path(repo) if repo is not None else None
        self.schema = schema
        self.research = research
        self.strata = False
        self.json_mode = False
        self.previous_request = None
        self.previous_messages = []
        self.previous_tools = None
        self.reported_costs: dict[str, float] = {}

    def health(self, route):
        if route["model"] != self.op["model"] or route["options"].get("deployment") != self.op.get("deployment"):
            raise Refused("route differs from the approved static model")
        # Ignore the served `owned_by`: LiteLLM's /v1/models hardcodes owned_by="openai" for every deployment
        # regardless of its real provider (BerriAI/litellm#5275), so it cannot identify the local Strata route.
        # The catalog's own `openai/` route is authoritative; check_model still verifies the model is advertised.
        check_model(self.op)
        self.strata = self.op["model"] in local_models()
        # A JSON-grammar server (strata) or an operator-declared JSON-mode model constrains the final answer to
        # one JSON object, so a model that would otherwise emit tool-call markup as text cannot.
        self.json_mode = self.strata or bool(self.op.get("json_mode"))
        if self.research:
            check_research(self.op)

    def reset_at(self):
        return None  # No subscription or calendar budget for the local route.

    def infer(self, request, route, messages, max_output, *, tools=None, timeout=None):
        body = dict(model=route["model"], messages=messages, stream=False)
        if tools:
            body.update(tools=tools, tool_choice="required")
        elif self.json_mode:
            # The server guarantees well-formed JSON (no dropped brace, no Markdown fence); result() still checks
            # the shape. Classification has a full schema; other steps only the object constraint.
            body["response_format"] = ({"type": "json_schema", "json_schema": {
                "name": "sofa_classification", "strict": True, "schema": self.schema}}
                if self.schema is not None else {"type": "json_object"})
        if max_output is not None:
            body["max_tokens"] = max_output
        if self.repo is not None:
            optimizer = gateway_optimizer.current(self.repo)
        else:
            configured = self.op.get("gateway_optimizer")
            optimizer = (gateway_optimizer.normalize(configured) if configured is not None
                         else gateway_optimizer.DEFAULT_OPTIMIZER)
        extra_body = gateway_optimizer.request_extra_body(route["model"], optimizer, messages, tools)
        if extra_body is not None:
            body["extra_body"] = extra_body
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

        def post(payload):
            return local_json(url, {"X-Request-ID": request, **self.op.get("gateway_headers", {})}, payload, wait,
                              on_response=received if self.log else None)
        try:
            data, headers = post(body)
        except HTTPError as exc:
            # A provider without structured-output support refuses `response_format`; retry once without the
            # parameter so enabling json_mode cannot become a new failure on that route. The post-hoc normalizer
            # still enforces the answer's shape, so nothing is lost by the fallback.
            if "response_format" in body and structured_output_unsupported(exc):
                body.pop("response_format", None)
                data, headers = post(body)
            else:
                if exc.code == 429:
                    # A rate limit is a refusal before inference: a spent daily budget is remembered, any other
                    # (per-minute, upstream capacity) clears in seconds and the item retries after a short defer.
                    if reset := daily_budget_reset(exc):
                        raise NotDispatched(daily_budget_reason(reset)) from exc
                    raise NotDispatched("gateway rate-limited the request (HTTP 429); no inference") from exc
                if exc.code == 402:
                    # The provider is out of credit: trust it over the local ledger and re-read the budget.
                    raise NotDispatched("provider credit exhausted (HTTP 402); no inference") from exc
                if exc.code in (401, 403, 404):
                    # A refusal before any completion: the credentials were rejected, or the gateway could not
                    # route the request at all (the model is not served, or no upstream endpoint satisfies the
                    # route's price cap -- OpenRouter's "No endpoints found that satisfy the max price"). Nothing
                    # was generated or spent, so the step defers rather than failing and leaving the request
                    # pending, which pauses the whole pool and cascades into holds on every other in-flight step.
                    raise NotDispatched(f"gateway refused the request before inference: HTTP {exc.code}") from exc
                if exc.code >= 500 or exc.code == 408:
                    # A gateway/upstream 5xx or a request timeout is a refusal before a completion: no receipt,
                    # no charge. Defer the model so the item retries instead of consuming a corrective attempt.
                    raise NotDispatched(f"gateway upstream error: HTTP {exc.code}") from exc
                raise
        actual = data.get("model")
        if deployment := self.op.get("deployment"):
            if headers.get("x-litellm-model-id") != deployment:
                raise Refused("classification gateway returned a different or missing deployment ID")
            if isinstance(actual, str):
                actual = actual.removeprefix("openrouter/")
        if actual != route["model"] or not data.get("id"):
            raise Refused("missing provider receipt or response from a different model")
        reported_cost = reported_usage_cost(data.get("usage"))
        if reported_cost is not None:
            self.reported_costs[request] = reported_cost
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
            # A step can make several metered runs — the adversarial review runs one per perspective — and the
            # retrospective is per step run (requirements: stored structured and linked to the run, so they can
            # be aggregated). Accumulate one JSON object per run instead of refusing the second; the ledger
            # already refuses a replayed run whose output changed, so this file is an aggregate, not the guard.
            # A replay of the same run matches a line already present and adds nothing.
            records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                       if line.strip()] if path.exists() else []
            if retro in records:
                return
            records.append(retro)
            write_jsonl(path, records)
            activity("step.retrospective", issue=row["item"], step=row["step"], run=row["id"],
                     trace=str(path), retrospective=retro)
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


def planner_settings(op):
    """The frozen settings the strata route is built from, resolved before any ledger admission.

    `context_tokens` comes from planner-timing.json's entry for the route's own model, so an alias with no
    positive integer window is refused by name here — before dispatch reaches ledger.admit, so no run row and
    no reservation is created — and two variants of one provider keep their own window. A separate function so
    the file-to-route hop can be driven by a test without a live planning run.
    """
    return dict(strata_model=op["model"], context_tokens=context_tokens(op["model"]), copilot_variants={},
                step_timeout=str(op["timeout"])+"s", gate_timeout="7d", recent_closed_window="30d",
                diagnostic_task_limit=3,
                # The planner route the operator approved. The ledger reserves its declared per-token rates
                # and settles the actual cost: 0 for a free local route, real USD for a metered hosted one.
                planner_rates=dict(input=op.get("input_usd_per_token", 0), output=op.get("output_usd_per_token", 0)),
                # Every research round resends the whole conversation, so size each class to its iteration
                # cap (8/16/24) at the 128K context; a metered step's USD reserve must cover its worst case.
                budget_classes=reserve_classes(op, (op.get("input_usd_per_token", 0),
                                                    op.get("output_usd_per_token", 0))),
                host_limits=dict(cpu=1, memory_bytes=64<<20, workspace_bytes=64<<20,
                                 min_free_memory_bytes=128<<20, min_free_disk_bytes=256<<20))


def plan(repo, private, log, path):
    process, step = os.environ["SOFA_STEP"].split(".", 1)
    if process in ("implement", "validate-and-merge") or (process, step) == ("internal-defect", "reproduce"):
        from .implement import plan as implement_plan
        return implement_plan(repo, private, log, path, process, step)
    from .controller import ACTOR
    cfg, template, _ = load_workflow(repo)
    op, p, files, versions, stamp = bindings(repo, cfg, template)[:5]
    # Before the stamp: a pin mismatch is the expected state during a drain and would otherwise mask a
    # descriptor that belongs to another profile (dc-5/dc-6).
    declared_profile(profile_name(template))
    if stamp != os.environ["SOFA_CONFIG_PIN"]:
        raise Refused("project settings changed; drain and relaunch")
    process, step = os.environ["SOFA_STEP"].split(".")
    slot = os.environ.get("SOFA_CLASSIFIER_SLOT") or None
    # The emitted descriptor's own slots decide whether this step is pooled: a rule derived separately
    # would admit a slot the descriptor never offered, or refuse one it did.
    pooled = bool(classification_slots(op, process, step))
    if pooled != bool(slot):
        raise Refused("worker classification slot does not match the approved workflow")
    op = classifier_op(select_model(private, op, slot), step, resolved=slot is not None)
    if step == "define-done":
        op = define_done_op(op)

    def pinned(name):
        data = files[name].read_bytes()
        if digest(data) != versions[name]:
            raise Refused("skill or vocabulary changed during dispatch")
        return data.decode("utf-8-sig")

    settings = planner_settings(op)
    bundle = bundle_for_step(settings, p, versions, stamp, pinned, process, step, op["owner"])
    if deployment := op.get("deployment"):
        route, = bundle["routes"]
        bundle["routes"] = [{**route, "provider": "openrouter", "options": {"deployment": deployment}}]
    bundle["final_answer_reserve_seconds"] = op.get("final_answer_reserve_seconds", 0)
    bundle["prompt"] += "\nUse the shortest answer that satisfies this step. Don't repeat the issue or omit required evidence."
    research = step in RESEARCH_STEPS
    model = StaticModel(op, log, schema=answer_schema(bundle), research=research, repo=repo)
    serve_store = partial(serving, repo, os.environ)
    with serve_store() as store:
        dispatch(Ledger(ledger_path(repo)), store, LocalTraces(private), model, bundle,
                 routes=bundle["routes"], output_cap=op.get("output"), checkout=repo, state=private,
                 transport=partial(run_turn, record=log), owned=(os.environ["SOFA_ISSUE_ID"], ACTOR), record=log,
                 step_log=path, research=research, reopen_store=serve_store, classifier_slot=slot)


def check_research(op):
    if op.get("source_research") != "offline-read-only-history":
        raise Refused("classification now reads committed source, tests and Git history; run sofa init . "
                      "--workflow chufu to approve sending that evidence to the selected model")
    check_sandbox()
