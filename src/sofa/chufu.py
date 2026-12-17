"""Operator commands for a dedicated live Chufu instance, run inside its devcontainer."""

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import yaml

from .backup import init_store
from .storage import Store
from .candidate_checks import REF, git, initialize, offline_catch, run_checks, workspace
from .decisions import freeze_planner
from .delivery import Delivery, digest, freeze_delivery
from .experiment import Experiment
from .gateway import Langfuse, LiteLLM, local_json
from .intake import import_records, proposals, sha256
from diwan import Ledger, Refused, encode, units
from .opencode import run_turn
from .operator import blockers
from .planning import need
from .profile import load_profile, load_yaml
from . import model_pools
from .project_config import REGISTRY_READ_ERRORS, registry_document
from .recovery import Recovery
from .sandbox import InsideChufu


CHECKOUT = Path(InsideChufu.checkout)
STRATA = "http://host.docker.internal:8080/v1"


def pin(path, data):
    if path.exists():
        need(path.is_file() and not path.is_symlink() and path.read_bytes() == data,
             "refusing to replace a frozen input: " + str(path))
    else:
        with path.open("xb") as f:
            f.write(data)


def check_models(backends):
    need(len(backends) == 2, "use two genuinely different, source-authorized local models")
    for model, base in backends.items():
        need(re.fullmatch(r"http://(?:host\.docker\.internal|127\.0\.0\.1):[0-9]+/v1", base),
             "only local host or container model servers are supported")
        result, _ = local_json(base + "/models", {}, None, 10)
        need(model in [r["id"] for r in result["data"]], "local server does not advertise " + model)


def pool_local_models():
    """Local model aliases for the delivery freeze, or None when the registry is unreadable.

    The freeze needs every local alias a pool may route to, not only the implementer's. A registry
    read that fails is a startup input problem, so the caller falls back to the pre-pool behaviour
    (the single implementer alias) instead of aborting every container start with a bare traceback.
    """
    try:
        return model_pools.local_ids(registry_document())
    except REGISTRY_READ_ERRORS as exc:
        # A narrowed freeze is an operator-visible event, not a silent default: the controller's
        # registry reader logs planner.providers_unavailable for the same failure family.
        print(f"chufu.registry_unavailable: {exc}; delivery freeze falls back to the implementer alias",
              file=sys.stderr, flush=True)
        return None


def deployments(bindings):
    backends = bindings["backends"]
    bundles = [*bindings["delivery"].values(), *(b for p in bindings["planner"].values() for b in p.values())]
    rows, model_list = {}, []
    for b in bundles:
        for route in b["routes"]:
            if route["provider"] != "strata":
                continue
            model = route["model"]
            # health and settlement check the entire pin, including this step's token ceiling.
            alias = "sofa-local-" + digest(route)
            if alias not in rows:
                rows[alias] = (alias, route)
                model_list.append(dict(model_name=alias, model_info=dict(id=alias), litellm_params=dict(
                    model="openai/" + model, api_base=backends[model], api_key="unused-local-placeholder",
                    max_parallel_requests=1, input_cost_per_token=0, output_cost_per_token=0)))
    config = dict(model_list=sorted(model_list, key=lambda r: r["model_name"]),
                  general_settings=dict(master_key="os.environ/SOFA_PROXY_KEY"),
                  router_settings=dict(num_retries=0, fallbacks=[]), litellm_settings=dict(num_retries=0, cache=False))
    return rows, config


def review(task):
    print(json.dumps(dict(task=task["id"], prediction=task["metadata"]["sofa"]["delivery"]["prediction"])))
    while True:
        answer = input("Open adversarial review (yes) or send back for correction (no)? ").strip()
        if answer in ("yes", "no"):
            return answer == "yes"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--instance", type=Path, required=True, help="private instance outside Chufu")
    sub = p.add_subparsers(dest="action", required=True)
    init = sub.add_parser("init", help="create once; never use to resume")
    for limit in ("soft", "hard"):
        init.add_argument("--" + limit, required=True, help="operator-approved budget in USD")
    sub.add_parser("import-todo").add_argument("--issues", required=True)
    check = sub.add_parser("check-base", help="compile and run the unchanged-base application and suite checks")
    check.add_argument("--timeout", required=True, type=int)
    check.add_argument("--allow-crc-skip", action="store_true")
    models = sub.add_parser("models", help="freeze approved bindings and write a local-only LiteLLM config")
    models.add_argument("--operator", type=Path, required=True)
    models.add_argument("--owner", required=True)
    models.add_argument("--implementer", required=True)
    for name in ("planner", "implementer"):
        models.add_argument("--" + name + "-base", default=STRATA, help="local OpenAI-compatible /v1 URL")
    models.add_argument("--allow-crc-skip", action="store_true")
    for action in ("start", "run"):
        cmd = sub.add_parser(action)
        cmd.add_argument("--issues", required=True)
        cmd.add_argument("--proxy", required=True, help="private numeric loopback origin")
        cmd.add_argument("--langfuse", required=True, help="trusted local Langfuse origin (keys in environment)")
        if action == "start":
            cmd.add_argument("--prepared", type=Path, required=True)
        else:
            cmd.add_argument("--observations", type=Path, help="operator reproduction evidence JSON keyed by source ID")
    a = p.parse_args()
    os.umask(0o077)
    box = InsideChufu(CHECKOUT)
    instance = a.instance.resolve()
    need(not instance.is_relative_to(CHECKOUT) and not CHECKOUT.is_relative_to(instance),
         "instance must be separate from the developer checkout")
    state, issues = instance/"state", instance/"issues"
    config, db = state/"config", state/"ledger.db"
    if a.action == "init":
        need(0 < units(a.soft) <= units(a.hard), "expected 0 < soft <= hard in USD")
        instance.mkdir(mode=0o700, exist_ok=False)
        base = box.revision("HEAD")
        initialize(state, CHECKOUT, base)
        offline_catch(state, CHECKOUT/"build/_deps/catch2-src")
        Ledger.create(db, a.soft, a.hard)
        config.mkdir(mode=0o700)
        init_store(issues, "sofa")
        pin(instance/"client-token", secrets.token_hex(32).encode())
        pin(instance/"proxy-key", ("sk-" + secrets.token_hex(32)).encode())
        print(f"Created {instance} at {base}; no work imported or dispatched.")
        return 0
    base = json.loads((state/"origin.json").read_bytes())["base"]
    if a.action in ("import-todo", "check-base"):
        need(base == box.revision("HEAD") == git(state/"repo.git", "rev-parse", REF),
             "developer HEAD or private ref differs from the instance base")
        if a.action == "check-base":
            need(a.timeout > 0, "expected a positive timeout in seconds")
            proof = Path(tempfile.mkdtemp(dir=instance, prefix="base-qualification-"))/"state"
            initialize(proof, CHECKOUT, base)
            offline_catch(proof, state/"catch.git")
            result = run_checks(workspace(proof, "unchanged-base"), base, "check-build",
                                timeout=a.timeout, allow_crc_skip=a.allow_crc_skip)
            print(Path(result["directory"])/"manifest.json")
            return int(not result["passed"])
        snapshot = (CHECKOUT/"TODO.md").read_bytes()
        records = proposals(snapshot, base)
        need(records, "no TODO entries to import")
        store = Store(a.issues, instance/"client-token", issues)
        pin(config/"experiment-TODO.md", snapshot)
        counts = Counter(r["outcome"] for r in import_records(store, records))
        print(encode(dict(base=base, sha256=sha256(snapshot), entries=len(records), **counts)))
        return 0
    if a.action == "models":
        operator = a.operator.expanduser()
        need(operator.is_file(), f"operator YAML not found: {operator}. Pass the file path without embedded shell quotes.")
        settings = load_yaml(operator.read_bytes())
        need(isinstance(settings, dict) and settings,
             f"expected a populated operator YAML mapping in {operator}; fill in a copy of operator.example.yaml")
        capacity = box.capacity()
        errors = blockers(load_profile()[0], settings, capacity)
        need(not errors, "; ".join(errors))
        owner, planner = a.owner, settings["strata_model"]
        backends = {planner: a.planner_base, a.implementer: a.implementer_base}
        check_models(backends)
        # A registry read that fails must not abort every container start: the freeze falls back to the
        # single implementer alias the pre-pool code used, so delivery still has a local model set.
        local_models = pool_local_models()
        bindings = dict(owner=owner, planner_model=planner, implementer=a.implementer, backends=backends,
                        allow_crc_skip=a.allow_crc_skip,
                        planner=freeze_planner(settings, capacity, owner=owner),
                        delivery=freeze_delivery(settings, capacity, owner=owner,
                                                 local_models=(local_models if local_models is not None
                                                               else [a.implementer])))
        _, proxy = deployments(bindings)
        pin(config/"bindings.json", encode(bindings).encode())
        pin(config/"litellm.yaml", yaml.safe_dump(proxy).encode())
        print(config/"litellm.yaml")
        return 0
    if a.action == "start":
        m = json.loads((a.prepared/"manifest.json").read_bytes())
        need(m["kind"] == "live-chufu" and not m["blockers"] and m["status"] == "prepared-not-started",
             "expected passing live preparation; fixture manifests cannot activate Chufu")
    bindings = json.loads((config/"bindings.json").read_bytes())
    ledger = Ledger(db)
    if a.action == "run":
        with ledger.transaction() as tx:
            row = tx.execute("SELECT manifest FROM experiment WHERE id=1").fetchone()
            need(row and json.loads(row[0])["kind"] == "live-chufu", "expected a started live experiment")
    check_models(bindings["backends"])
    rows, proxy = deployments(bindings)
    need(load_yaml((config/"litellm.yaml").read_bytes()) == proxy, "gateway configuration changed")
    store = Store(a.issues, instance/"client-token", issues)
    gateway = LiteLLM(a.proxy, (instance/"proxy-key").read_text().strip(), None, rows,
                      bindings["delivery"]["implement"]["timeout"])
    served, _ = local_json(gateway.origin + "/v1/model/info", gateway.auth, None, 10)
    def advertised(r):
        params = r["litellm_params"]
        return r["model_info"]["id"], r["model_name"], params["model"], params["api_base"]
    need(Counter(map(advertised, proxy["model_list"])) == Counter(map(advertised, served["data"])),
         "private proxy does not serve the frozen local endpoints, models and deployment IDs")
    need(all(os.environ.get(k) for k in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")),
         "set the local Langfuse project keys in the supervisor environment")
    traces = Langfuse(a.langfuse, os.environ["LANGFUSE_PUBLIC_KEY"], os.environ["LANGFUSE_SECRET_KEY"], 30)
    projects, _ = local_json(a.langfuse.rstrip("/") + "/api/public/projects",
                             {"Authorization": "Basic " + traces.auth}, None, 10)
    need(any(p.get("id") for p in projects["data"]), "local trace credentials did not identify a project")
    def select(step, reviewer):
        model = bindings["implementer" if step == "implement" else "planner_model"]
        route, = (r for r in bindings["delivery"][step]["routes"] if r["provider"] == "strata" and r["model"] == model)
        return route
    worker = Delivery(state, ledger, store, bindings["delivery"], gateway=gateway, traces=traces, transport=run_turn,
                      select_route=select, allow_crc_skip=bindings["allow_crc_skip"], approval_lines=0)
    exp = Experiment(Recovery.from_profile(worker), bindings["planner"], CHECKOUT)
    if a.action == "start":
        result = exp.start(a.prepared, owner=bindings["owner"])
    else:
        observations = json.loads(a.observations.read_bytes()) if a.observations else {}
        need(isinstance(observations, dict), "expected reproduction evidence keyed by source ID")
        result = exp.run(poll_seconds=30, review=review, observations=observations)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, Refused, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Chufu command blocked: {exc}")
