"""Resolve the M1 project profile and the files it actually binds."""

import hashlib
import re
from pathlib import Path

import yaml

from .baseline import APPLICATION, CHECKS

LIBRARY = Path(__file__).resolve().parents[1]
INSTALLED = LIBRARY.parent.name == "libexec"
ROOT = LIBRARY.parents[1] / "share/sofa" if INSTALLED else LIBRARY.parent
TERMINALS = {"closed-duplicate", "closed-with-reason", "closed-unsuccessful", "closed-successful"}


class _Loader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        require(len(result) == len(node.value), f"duplicate YAML key at {node.start_mark}")
        return result


def load_yaml(data):
    return yaml.load(data, Loader=_Loader)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def unique(rows, what):
    names = [row["name"] for row in rows]
    require(all(isinstance(n, str) and n for n in names) and len(set(names)) == len(names),
            f"invalid or duplicate {what} name")
    return set(names)


def positive_int(value):
    return type(value) is int and value > 0


def self_deploy_after_merges(profile_doc):
    '''The `self_deploy.after_merges` count a parsed profile declares.

    The one parse rule for the block: `settings` (the read path) and
    `validate_profile` (the load path) both call this function, so the two
    surfaces cannot drift apart about what the setting means. An absent block
    is the default of 1 -- the trigger runs unless the profile disables it --
    and a present 0 stays 0 rather than falling back to that default.

    Every shape the validator refuses is refused here too, with this module's
    `ValueError`: a document that is not a mapping, a block that is not a
    mapping, a stray sibling key, and a block that omits `after_merges`. Only
    an absent block reads as enabled; a malformed one never silently does.
    `type(...) is int` refuses a bool because `False == 0` is True in Python.
    '''
    require(isinstance(profile_doc, dict), "invalid profile document")
    if "self_deploy" not in profile_doc:
        return 1
    block = profile_doc["self_deploy"]
    require(isinstance(block, dict), "invalid self_deploy block")
    # Closed shape: a stray key is a typo'd sibling of after_merges, and
    # accepting it would ship a setting nothing reads with no diagnostic.
    unknown = sorted(set(block) - {"after_merges"})
    require(not unknown, f"unknown self_deploy key: {', '.join(map(str, unknown))}")
    # Present-but-keyless is not "defaulted": it is a block whose author forgot
    # the setting, so it is refused here exactly as at load.
    after_merges = block.get("after_merges")
    require((type(after_merges) is int and after_merges == 0) or positive_int(after_merges),
            "self_deploy.after_merges must be 0 or a positive integer")
    return after_merges


def settings(profile_doc):
    '''The self-deploy settings a parsed profile declares.

    A thin read-path name for `self_deploy_after_merges`, which holds the one
    parse rule; `validate_profile` calls the same function. The validator stays
    the authority for the rest of the profile (schema version, project, checks,
    routes); this reader matches it on the block itself, so an unvalidated
    document cannot read a malformed block as enabled.
    '''
    return self_deploy_after_merges(profile_doc)


def signal_outcomes(step, signals):
    '''The outcome names a step declares in `signals`.

    A list (or tuple/set) declares outcomes directly. A mapping declares one
    group per key, as `verify-done` does (`integrity`, `per_criterion`), and its
    values are unioned. Any other shape is a profile defect named with the step:
    a bare string or a mapping of scalars would otherwise silently declare
    nothing and exempt every route on that step.
    '''
    if isinstance(signals, (list, tuple, set)):
        groups = [signals]
    elif isinstance(signals, dict):
        groups = list(signals.values())
    else:
        raise ValueError(f'invalid signals for {step}: expected a list or a mapping of outcome lists')
    outcomes = set()
    for group in groups:
        if not isinstance(group, (list, tuple, set)):
            raise ValueError(f'invalid signals for {step}: expected a list or a mapping of outcome lists')
        for outcome in group:
            if not (isinstance(outcome, str) and outcome):
                raise ValueError(f'invalid signals for {step}: expected a list or a mapping of outcome lists')
            outcomes.add(outcome)
    return outcomes


def classification_label(profile, field, key, display):
    rank = profile["classification"]["report_ranks"][field][key]
    return f"{rank}-{display}"


def entry_queues(processes, planning):
    """The queues a planning process enters: the key set of the runner's entry-step map.

    A compute producer (self-improvement) has a list-valued ``in`` and is not served by a queue, so it
    contributes no entry queue."""
    return {proc["in"] for proc in processes
            if proc["name"] in planning and isinstance(proc.get("in"), str)}


def require_check_block(checks, project):
    """Require `checks` to be a well-formed `project_checks[project]` block.

    One rule serves the load path (`validate_profile`) and the read path
    (`project_check_commands`, `resolve_check_plan`), so the same data cannot
    pass one and fail the other. The shape checks apply to every project; a
    `chufu` block must additionally carry the one reviewed command contract, so
    a caller-supplied profile cannot resolve a plan the reviewed contract
    forbids. The messages are the reviewed ones.

    Both branches run for a caller-supplied profile the load path never saw:
    `project_checks` (read path: `project_check_commands`, `resolve_check_plan`)
    and `validate_profile` (load path) call this same function, and
    `tests/test_profile.py::test_read_path_rejects_a_well_shaped_chufu_deviation`
    pins that a well-shaped `chufu` deviation is rejected by the read path, not
    only at load.
    """
    require(isinstance(checks, dict) and isinstance(checks.get("commands"), list)
            and isinstance(checks.get("baseline"), list)
            and all(isinstance(c, dict) and isinstance(c.get("name"), str) for c in checks["commands"]),
            f"invalid {project} project checks")
    names = unique(checks["commands"], "check")
    # Baseline names feed a set subset test, so they must be hashable strings
    # first: a non-string entry has to fail with this module's `ValueError`, not
    # a `TypeError` escaping from `set(...)` on the read path or the load path.
    require(names and checks["baseline"]
            and all(isinstance(name, str) for name in checks["baseline"]),
            f"invalid {project} project checks")
    require(set(checks["baseline"]) <= names
            and all(isinstance(c.get("cmd"), str) and c["cmd"].strip() and c.get("expect")
                    for c in checks["commands"]), f"invalid {project} project checks")
    if project != "chufu":
        return
    # Enforced on the read path too, not only at load: these two requires run inside
    # `require_check_block`, which `check_block` calls for `project_checks`,
    # `project_check_commands` and `resolve_check_plan`, so a caller-supplied,
    # well-shaped `chufu` deviation is rejected there as well. Pinned by
    # tests/test_profile.py::test_read_path_rejects_a_well_shaped_chufu_deviation,
    # ::test_read_path_rejects_a_reordered_chufu_baseline and
    # ::test_read_path_reports_the_reviewed_chufu_contract_message.
    require(tuple((c["name"], c["cmd"], c["expect"]) for c in checks["commands"])
            == (CHECKS[0], APPLICATION, CHECKS[1]), "candidate command contract changed")
    commands = {c["name"]: c for c in checks["commands"]}
    require(tuple((name, commands[name]["cmd"], commands[name]["expect"])
                  for name in checks["baseline"]) == CHECKS,
            "baseline command contract differs from reviewed M1 checks")


def copy_block(checks):
    """A fresh copy of a validated `{commands, baseline}` check block.

    Every `{name, cmd, expect}` mapping and the baseline list are new objects,
    so nothing reachable through the copy aliases the profile. The load path
    (`project_checks`) and the read path (`project_check_commands`) both copy
    through this one site: two independent copy sites would each mask the
    other, while one site makes a broken copy visible on both paths at once --
    one mutation of this body flips both ownership guards red.
    """
    return {"commands": [dict(c) for c in checks["commands"]],
            "baseline": list(checks["baseline"])}


def check_block(p, project):
    """Validate `p["project_checks"][project]` and return the profile's block.

    This is the one validation site both paths run: `project_checks` and
    `project_check_commands` call it, so the reviewed `chufu` command contract is
    enforced on a caller-supplied profile too and a plan `validate_profile` would
    reject cannot be resolved. The block comes back as a fresh copy through
    `copy_block`, so nothing reachable through it aliases mutable profile state.
    """
    # A caller-supplied profile may lack the project's check block entirely, or
    # not be a mapping at all; the read path reports that with this module's
    # `ValueError`, like every other rule in `require_check_block`, instead of an
    # `AttributeError`/`KeyError` escaping the lookup.
    blocks = p.get("project_checks") if isinstance(p, dict) else None
    require(isinstance(project, str) and project and isinstance(blocks, dict) and project in blocks,
            f"missing {project} project checks")
    checks = blocks[project]
    require_check_block(checks, project)
    return copy_block(checks)


def project_checks(p, project):
    """Validate `p["project_checks"][project]` and return a fresh copy of it.

    The copy is made once, in `check_block`: `commands` as new `dict`s and
    `baseline` as a new list, so nothing reachable through it aliases the
    profile. A caller that annotates or normalizes the result cannot change what
    a later `resolve_check_plan`, `project_check_commands` or `validate_profile`
    reads.
    """
    return check_block(p, project)


def project_check_commands(p, project):
    """The ordered `project_checks[project]` commands and baseline names.

    Returns `(commands, baseline)`: the `{name, cmd, expect}` mappings in profile
    file order and the baseline names in declared order. It reads the block
    through `check_block`, the one validation-and-copy site, so the result never
    aliases mutable profile state: a caller that annotates or normalizes a
    returned command cannot change what a later `resolve_check_plan`,
    `project_check_commands` or `validate_profile` reads.
    """
    checks = check_block(p, project)
    # `check_block` returned a `copy_block` copy: each mapping below is a fresh
    # dict and the baseline a fresh list, so annotating or normalizing a returned
    # command cannot reach `p["project_checks"][project]` for a later read.
    return checks["commands"], checks["baseline"]


def resolve_check_plan(p):
    """The ordered `(name, cmd, expect)` check plan of the profile's own project.

    A caller-supplied profile that declares no project name fails with this
    module's `ValueError`, like every other read-path rule, instead of a
    `KeyError` from the lookup.
    """
    project = p.get("project") if isinstance(p, dict) else None
    require(isinstance(project, str) and project, "profile declares no project")
    commands, _ = project_check_commands(p, project)
    return [(c["name"], c["cmd"], c["expect"]) for c in commands]


def validate_profile(p, voc):
    require((p["schema_version"], p["milestone"]) == (1, 1) and isinstance(p.get("project"), str) and p["project"],
            "expected a project profile version 1")
    project = p["project"]
    # self_deploy is optional. When present, after_merges is a whole number:
    # 0 disables the trigger and a positive count enables it. The block rules
    # live in `self_deploy_after_merges`, which `settings` also calls, so the
    # load path and the read path cannot disagree about the block shape or the
    # value; this call is the load path's validation of that block.
    self_deploy_after_merges(p)
    # One validation rule for the check block: `project_checks` runs the shape
    # checks for every project and, for `chufu`, the reviewed command contract
    # (`require_check_block`) as well -- so the load path here and the read path
    # (`project_check_commands`, `resolve_check_plan`) cannot disagree, and
    # `resolve_check_plan` cannot emit a plan this function would have rejected.
    # The block itself is not needed here; only its validation is.
    project_checks(p, project)
    if project == "chufu":
        require(p["import"]["source"] == "TODO.md" and p["import"]["into"] == "internal-issues",
                "M1 only imports TODO.md into internal-issues")
    elif p.get("import") is not None:
        require(isinstance(p["import"], dict) and p["import"].get("source")
                and p["import"].get("into") in {q["name"] for q in p["queues"]}, "invalid import declaration")
    pool = p["budgets"]["projects"]
    require(set(pool) == {project} and next(iter(pool.values()))["pool"] == "shared-across-all-work-classes",
            f"expected one shared {project} budget")
    budgets = p["budgets"]
    # The strata provider's concurrency is a positive integer, not pinned to 1. It was 1 while the classifier
    # was the operator's single-slot local model and the scheduler sized its worker pool to match; the alias is
    # now a hosted, multi-slot route, so the policy pins only the metering mode, never the slot count. Pin it to
    # 1 again only if the model moves back to a genuinely single-slot server.
    require(positive_int(budgets["providers"]["strata"]["concurrency_max"]) and
            set(budgets["providers"]["strata"]["metering"]) == {"tokens", "iterations"} and
            budgets["budget_refusal"]["metering_needs_database"] is True and
            budgets["on_metering_unavailable"] == "pause-and-notify", "unsafe M1 metering policy")
    concurrency = p["scheduling"]["concurrency"]
    require(all(positive_int(n) for n in (
        concurrency["per_project"], concurrency["per_queue"], concurrency.get("classifier", 1),
        concurrency["per_provider"]["strata"], concurrency["per_provider"]["copilot"],
        concurrency["per_resource"]["git_host"], p["scheduling"]["agent_pool"]["max"],
    )), "concurrency limits must be positive integers")
    if project == "chufu":
        require(all(n == 1 for n in (
            concurrency["per_project"], concurrency["per_queue"], concurrency.get("classifier", 1),
            concurrency["per_provider"]["strata"], concurrency["per_provider"]["copilot"],
            concurrency["per_resource"]["git_host"], p["scheduling"]["agent_pool"]["max"],
        )), "Chufu M1 concurrency limits must be one")
    queues, steps = unique(p["queues"], "queue"), p["steps"]
    unique(p["processes"], "process")
    consumers = {}
    destinations = queues | TERMINALS | {"human-gate"}

    def target(name):
        require(name in destinations, f"unresolved route: {name}")

    for process in p["processes"]:
        graph = [s.strip() for s in process["graph"].split("->")]
        require(set(graph) <= steps.keys(), f"unknown graph step in {process['name']}")
        inputs = process["in"] if isinstance(process["in"], list) else [process["in"]]
        for q in inputs:
            require(q in queues and q not in consumers, f"invalid or ambiguous input queue: {q}")
            consumers[q] = process["name"]
        for step, outcomes in process.get("routes", {}).items():
            require(step in graph, f"unknown failure route step: {step}")
            for name in outcomes.values():
                target(name)
        for key in ("out", "before_merge", "on_correction_limit"):
            if key in process:
                target(process[key])
        for name in process.get("out_by_class", {}).values():
            target(name)
        require("out" in process or process.get("out_by_class"), f"missing output: {process['name']}")
        loop = process.get("loop_back")
        if loop:
            target(loop["on_exhaustion"])
            require(loop["resume_at"] in graph and set(loop["sensors"]) <= set(graph),
                    f"invalid correction loop: {process['name']}")
        for q, step in process.get("resume_at", {}).items():
            require(q in inputs and step in graph, f"invalid resume route: {q} -> {step}")
    # `scheduling.planning_order` is optional: a profile without it keeps
    # loading. When present, every entry names a graph step of a declared
    # process, exactly once, so a typo fails at load instead of serving a
    # missing step. The order itself is data; validation must not rewrite it.
    # Key optional: guarded by test_planning_order_absent_stays_legal.
    # Bad entry rejected here: test_planning_order_rejects_invalid_values.
    if "planning_order" in p["scheduling"]:
        order = p["scheduling"]["planning_order"]
        require(isinstance(order, list) and order, "invalid scheduling.planning_order")
        processes = {proc["name"]: proc for proc in p["processes"]}
        seen: set[str] = set()
        for key in order:
            require(isinstance(key, str), "invalid scheduling.planning_order entry")
            proc, sep, step = key.partition(".")
            require(sep and step and "." not in step, f"invalid planning_order key: {key}")
            require(proc in processes, f"unknown planning_order process: {proc}")
            graph = [s.strip() for s in processes[proc]["graph"].split("->")]
            require(step in graph, f"unknown planning_order step: {key}")
            require(key not in seen, f"duplicate planning_order key: {key}")
            seen.add(key)
    routes_by_name = {proc["name"]: proc for proc in p["processes"]}
    required_routes = [
        ("internal-intake", "dedupe", "duplicate", "closed-duplicate"),
        ("internal-intake", "dedupe", "unresolved", "human-gate"),
        ("internal-intake", "separate-defects", "clarification-needed", "human-gate"),
        ("internal-defect", "classify", "clarification-needed", "human-gate"),
        ("enhancement", "classify", "clarification-needed", "human-gate"),
        ("imported-refactoring", "classify-indirect", "clarification-needed", "human-gate"),
        ("imported-ktlo", "classify-indirect", "clarification-needed", "human-gate"),
        ("internal-defect", "reproduce", "not-reproduced", "unreproducible-defects"),
        ("validate-and-merge", "adversarial-review", "blocked", "human-gate"),
        ("validate-and-merge", "adversarial-review", "fail", "rework"),
        ("validate-and-merge", "merge", "fail", "rework"),
    ]
    if project == "sofa":
        # A merge that conflicts with the base revision is not a pass: it is
        # rework. Pinning the row means a profile that drops the route fails
        # validation at load, instead of leaving the conflict outcome unrouted
        # when the merge step reports it (c8). Scoped to the Sofa-native
        # profile: the Chufu `mvp` profile does not declare the route, and
        # requiring it there would reject a profile this change must not touch.
        required_routes.append(("validate-and-merge", "merge", "conflict", "rework"))
    for proc, step, outcome, required_target in required_routes:
        actual = routes_by_name[proc].get("routes", {}).get(step, {}).get(outcome)
        require(actual == required_target, f"invalid {step}.{outcome} route: expected {required_target}")
    # A pinned route has its own reviewed target and is checked by the loop
    # above; checking it against `signals` too would reject the Sofa
    # `merge.conflict` route, whose `merge` step declares only pass/fail.
    pinned = {(proc, step, outcome) for proc, step, outcome, _ in required_routes}
    for process in p["processes"]:
        for step, outcomes in process.get("routes", {}).items():
            declared = (None if "signals" not in steps[step]
                        else signal_outcomes(step, steps[step]["signals"]))
            if declared is None:
                continue
            for outcome in outcomes:
                if (process["name"], step, outcome) in pinned:
                    continue
                require(outcome in declared,
                        f"invalid {step}.{outcome} route: {step} declares no {outcome} signal")
    require(routes_by_name["validate-and-merge"].get("before_merge") == "human-gate"
            and routes_by_name["implement"]["loop_back"]["on_exhaustion"] in ("human-gate", "failed-work"),
            "missing human approval or correction exhaustion gate")
    gate = p["human_gate"]
    require(gate["gate_type"] == "manual" and gate["on_timeout"] == "park-and-notify" and
            gate["on_denial"] == "park-with-reason" and gate["release_worker_while_waiting"] is True,
            "unsafe manual gate policy")
    for q in p["queues"]:
        require(q["name"] in consumers or q.get("consumer") in ("operator", "scheduled-review"),
                f"queue has no consumer: {q['name']}")
        require(set(q.get("refill", [])) <= queues, f"invalid refill queue: {q['name']}")

    intake = next((proc for proc in p["processes"] if proc["name"] == "internal-intake"), None)
    if intake is not None:
        from .planning import PLANNING_PROCESSES
        entry = entry_queues(p["processes"], PLANNING_PROCESSES)
        for work_class, queue in intake.get("out_by_class", {}).items():
            require(queue in TERMINALS or queue in entry,
                    f"internal-intake routes work class {work_class!r} to {queue!r} "
                    "with no planning entry step")

    review = set(p["review_skills"])
    sensors = p["sensor_sets"]
    always = set(p["always_on_sensors"])
    require({"check-build", "verify-done", "adversarial-review"} <= always, "missing mandatory sensors")
    for name, members in sensors.items():
        require(always <= set(members) <= steps.keys(), f"invalid sensor set: {name}")
    for levels in voc.values():
        unique(levels, "vocabulary")
        for level in levels:
            require(all(level.get(k) for k in ("criteria", "boundary", "effect")),
                    f"incomplete vocabulary level: {level['name']}")
    for level in voc["risk"] + voc["severity"]:
        for key, value in level["effect"].items():
            if key in {"review_perspectives", "review_extra_perspectives"}:
                valid = isinstance(value, list) and set(value) <= review
            elif key in {"verify_rounds_max", "reviewers_max"}:
                valid = positive_int(value)
            elif key == "verification_sensors":
                valid = value in sensors
            elif key == "human_gate":
                valid = value in ("none", "required")
            elif key in {"acceptance_tests_pre_implementation", "plan_reviewed_before_implementation"}:
                valid = type(value) is bool
            else:
                valid = False
            require(valid, f"unknown or invalid vocabulary effect {key}: {value}")
    require(sorted(level["priority_rank"] for level in voc["priority"]) == list(range(5)),
            "priority levels must map to Store 0-4")
    ranks = p["classification"]["report_ranks"]
    for field, mapping in ranks.items():
        require(all(type(n) is int and 0 <= n <= 9 for n in mapping.values())
                and len(set(mapping.values())) == len(mapping),
                f"ambiguous classification report ranks: {field}")
        for key, n in (("unknown", 8), ("not-applicable", 9)):
            require(mapping.get(key, n) == n, f"invalid {key} rank: {field}")
    for field, scale in (("severity", "severity"), ("change_risk", "risk"), ("cost_band", "estimate-bands")):
        require(set(ranks[field]) == {row["name"] for row in voc[scale]} | {"unknown", "not-applicable"},
                f"classification report ranks do not cover {scale}")
    require(ranks["priority"] == {**{v["name"]: v["priority_rank"] for v in voc["priority"]}, "unknown": 8},
            "priority report ranks differ from native priorities")
    require(set(ranks["disposition"]) == set(p["classification"]["dispositions"]),
            "disposition report ranks differ from classification vocabulary")
    bands = unique(voc["estimate-bands"], "cost band")
    for b in voc["estimate-bands"]:
        require(positive_int(b["max_iterations"]) and b["budget_class"] in
                {"minimal", "standard", "generous"}, f"invalid cost band: {b['name']}")
    for name, step in steps.items():
        retry = step.get("retry", p["step_defaults"]["retry"])
        require(positive_int(retry["max"]) and len(retry["delays"]) == retry["max"] - 1 and
                all(re.fullmatch(r"[1-9]\d*[smhd]", str(d)) for d in retry["delays"]),
                f"invalid retry limits: {name}")
        if step["mechanism"] == "model":
            require(step.get("skill") and step.get("cost") in bands, f"invalid model step: {name}")
        else:
            require(step["mechanism"] == "compute", f"unknown step mechanism: {name}")
        if "emits_tasks_to" in step:
            require(step["emits_tasks_to"] in queues, f"unknown emitted queue: {name}")
        require(set(step.get("checklist", [])) <= review, f"unresolved review checklist: {name}")
        if "signals" in step:
            signal_outcomes(name, step["signals"])
    # `approval_gates` is optional and belongs to a profile that extends a base. `spec` extends
    # `sofa` (its merged `base` key says so) and must name both gates; a base-less profile (`mvp`,
    # `sofa`) must not carry the key at all. Each gate must be a declared step of a declared graph.
    # Kept last in the function so every earlier rule still reports its own message first.
    if "approval_gates" in p:
        gates = p["approval_gates"]
        require(isinstance(gates, list) and gates
                and all(isinstance(g, str) and g for g in gates),
                "invalid approval_gates")
        require(len(set(gates)) == len(gates), "duplicate approval gate")
        declared = {s.strip() for proc in p["processes"] for s in proc["graph"].split("->")}
        require(set(gates) <= set(steps) and set(gates) <= declared,
                "approval gate names an undeclared step")
    if p.get("base") == "sofa":
        require("approval_gates" in p
                and {"design", "incremental-design"} <= set(p["approval_gates"]),
                "spec profile requires design and incremental-design approval gates")
    else:
        require("approval_gates" not in p, "profile without a base does not declare approval_gates")


def resource(root, name):
    """Map a logical source name to its path under the reorganized layout."""
    group, sep, rest = name.partition("/")
    mapping = {"Project Configuration": "config/process", "Common Activity Blurbs": "config/blurbs",
               "Process Skill Drafts": "config/skills/process", "Review Skill Drafts": "config/skills/review",
               "Smell Skill Drafts": "config/skills/smell"}
    if group in mapping:
        return root / mapping[group] / rest
    return root / name


def declared_profile_name(template):
    """The profile name a template declares: `profile`, else `planner`, else None.

    One resolver for every site that reads a declared profile name, so the
    copies cannot drift apart again. No default and no refusal here: a missing,
    empty, non-string or non-mapping template resolves to None, and the caller
    decides what absence means. `profile_name` adds the refusal its callers
    need; a caller that keeps the silent 'mvp' fallback applies it itself.

    The non-string rule is the recorded contract, not an accident. For a falsy
    declaration this resolver agrees with the `profile or planner` chain it
    consolidates; for a truthy non-string (`profile: 5`) it differs on purpose.
    That chain returned the non-string candidate to `profile_name`, whose
    `require` refused it; this resolver treats the candidate as absent and falls
    through, so `declared_profile_name({'profile': 5})` is None and
    `declared_profile_name({'profile': 5, 'planner': 'y'})` is 'y'. A caller
    that must refuse a malformed declaration inspects the raw template itself.
    Nothing pins that branch yet: the guard case belongs in
    tests/sofa/test_profile_declared.py, which the implement step may not edit.
    """
    declared = template if isinstance(template, dict) else {}
    # `profile` wins over `planner`, which is the fallback. Each candidate must
    # be a non-empty string: a falsy or non-string declaration falls through to
    # the next candidate and finally to None. That matches the replaced
    # `profile or planner` chain for every falsy declaration and differs for a
    # truthy non-string, which the chain passed on to be refused; the helper
    # docstring records that as the contract. Written out per key rather than
    # looped: the precedence is the whole contract, and two explicit reads show
    # it without a reader having to expand the key tuple in their head.
    name = declared.get("profile")
    if isinstance(name, str) and name:
        return name
    name = declared.get("planner")
    if isinstance(name, str) and name:
        return name
    return None


def profile_name(template):
    """The profile a template declares: `profile`, else `planner`.

    A template that names neither is refused here instead of falling back to
    'mvp': the loader would otherwise validate a profile the template never
    declared, and the mistake would surface far from the template that caused
    it. The rejection is this module's `ValueError` and names the key, so the
    caller learns which field to add.

    The declared name itself comes from `declared_profile_name`, the one
    resolver every declared-name site reads; this function adds only the
    refusal the runner and planner callers depend on. A truthy non-string
    declaration is absent to that resolver, so a template declaring
    `profile: 5` beside a string `planner` resolves to the planner name rather
    than being refused as the earlier `profile or planner` chain did; the
    helper's docstring is where that contract is recorded.
    """
    name = declared_profile_name(template)
    require(isinstance(name, str) and name, "template declares no profile or planner name")
    return name


def merge_overlay(p, overlay):
    """Merge a spec overlay into its loaded base, before `validate_profile` runs.

    The merge indexes the base structure, so a corrupted base (a process entry without a name or
    graph, or no `steps` mapping) is refused by name here instead of escaping as a bare
    `KeyError`/`TypeError` from a comprehension: every other malformed-config path in this module
    raises this module's `ValueError`. The overlay's own shape is refused the same way, so a
    malformed overlay cannot half-merge and report its fault far from the file that caused it.
    """
    require(isinstance(overlay, dict), "spec profile overlay must be a mapping")
    require(isinstance(p, dict) and isinstance(p.get("processes"), list)
            and p["processes"]
            and isinstance(p.get("steps"), dict)
            and all(isinstance(proc, dict) and isinstance(proc.get("name"), str) and proc["name"]
                    and isinstance(proc.get("graph"), str) for proc in p["processes"]),
            "spec base profile is malformed")
    changes = overlay.get("processes", [])
    require(isinstance(changes, list), "spec profile processes must be a list")
    require(isinstance(overlay.get("steps"), dict), "spec profile steps must be a mapping")
    for key, value in overlay.items():
        if key not in ("processes", "steps"):
            p[key] = value
    by_name = {proc["name"]: proc for proc in p["processes"]}
    for change in changes:
        require(isinstance(change, dict) and change.get("name") in by_name,
                "spec profile names an unknown process")
        by_name[change["name"]].update({k: v for k, v in change.items() if k != "name"})
    p["steps"].update(overlay["steps"])
    return p


def load_profile(root=ROOT, name="mvp"):
    """Load and validate the process profile `process.<name>.yaml`. `mvp` is the Chufu
    experiment; `sofa` is the Sofa-native self-hosting process."""
    versions = {}

    def read(path):
        key = path.relative_to(root).as_posix()
        data = resource(root, key).read_bytes()
        versions[key] = digest(data)
        return data

    config = root / "Project Configuration"
    overlay: dict = {}
    if name == "spec":
        # `spec` has no base file of its own: it extends `process.sofa.yaml`, so the sofa file is
        # read under its own name and the overlay merged into it below, before validation. The
        # overlay's `base` key is merged too, so validation can tell an extending profile from a
        # base-less one (`mvp`, `sofa`) without the caller passing a second name.
        name = "sofa"
        overlay = load_yaml(read(config / "process.spec.yaml"))
        require(isinstance(overlay, dict) and overlay.get("base") == "sofa",
                "spec profile must extend sofa")
    p = load_yaml(read(config / ("process." + name + ".yaml")))
    if overlay:
        p = merge_overlay(p, overlay)
    voc = {}
    for name in ("estimate-bands", "risk", "severity", "priority"):
        v = load_yaml(read(config / (name + ".yaml")))
        voc[name] = v["bands" if name == "estimate-bands" else "levels"]
    validate_profile(p, voc)
    smell_skills = p.get("smell_skills", [])
    require(isinstance(smell_skills, list)
            and all(isinstance(name, str) and name for name in smell_skills)
            and len(set(smell_skills)) == len(smell_skills), "invalid smell_skills")
    bound = (set(p["review_skills"]) | set(smell_skills)
             | {s["skill"] for s in p["steps"].values() if "skill" in s})
    for name in sorted(bound):
        require(re.fullmatch(r"[a-z0-9-]+", name), f"invalid skill id: {name}")
        paths = [root / area / name / "SKILL.md"
                 for area in ("Review Skill Drafts", "Process Skill Drafts", "Smell Skill Drafts")]
        matches = [path for path in paths if resource(root, path.relative_to(root).as_posix()).is_file()]
        require(len(matches) == 1, f"unresolved or ambiguous skill: {name}")
        parts = read(matches[0]).decode("utf-8-sig").splitlines()
        require(parts and parts[0] == "---" and "---" in parts[1:], f"missing skill metadata: {name}")
        meta = load_yaml("\n".join(parts[1:parts.index("---", 1)]))
        require(meta["name"] == name, f"skill identity mismatch: {name}")
    for name in p["common_activities"]:
        require(name in {"hand-over", "retrospective"}, f"unknown M1 common activity: {name}")
        read(root / "Common Activity Blurbs" / (name + ".md"))
    return p, versions
