"""M1.2 one-step coordinator. No live provider, store or credential defaults."""

import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .gateway import BudgetExceeded, NotDispatched, bridge
from .ledger import HardLimit, Refused, encode, identity
from .sandbox import CAPACITY_PROBE


FIELDS = {
    "handover": ("done", "remains", "next", "decided", "invariants", "verified", "assumed"),
    "retrospective": ("fit", "missing", "wanted", "cost", "friction", "cheaper", "notes"),
}


def freeze(settings, capacity):
    """Run on the operator side; return a portable pinned category-only step bundle."""
    from .operator import blockers, duration, resolve
    from .profile import ROOT, digest, load_profile, load_yaml
    p, versions = load_profile()
    if errors := blockers(p, settings, capacity):
        raise Refused("; ".join(errors))
    version = digest(json.dumps({"profile": resolve(p, settings), "versions": versions},
                                sort_keys=True, allow_nan=False).encode())

    def pinned(name):
        data = (ROOT / name).read_bytes()
        if versions[name] != digest(data):
            raise Refused("profile changed while freezing step: " + name)
        return data.decode("utf-8-sig")

    proc, = (proc for proc in p["processes"] if proc["name"] == "internal-intake")
    step, next_step = (s.strip() for s in proc["graph"].split("->"))
    spec = p["steps"][step]
    if step != "separate-defects" or spec["mode"] != "category-only":
        raise Refused("M1.2 only activates the category-only intake step")
    skill = "Process Skill Drafts/" + spec["skill"] + "/SKILL.md"
    vocab = {s: pinned(f"Project Configuration/{s}.yaml") for s in ("risk", "severity", "priority",
                                                                       "estimate-bands")}
    band, = (b for b in load_yaml(vocab["estimate-bands"])["bands"] if b["name"] == spec["cost"])
    budget = settings["budget_classes"][band["budget_class"]]
    prompt = "\n\n".join((pinned(skill), "Mode: category-only. Project vocabulary:",
                           encode(p["classification"]), *vocab.values(),
                           *(pinned(f"Common Activity Blurbs/{s}.md") for s in p["common_activities"]),
                           "Return one JSON object: work_class, disposition, evidence (nonempty text), "
                           "retrospective and handover (objects, all named fields nonempty strings)."))
    strata = dict(provider="strata", model=settings["strata_model"], version=settings["strata_model"],
                  options={}, input_usd_per_token=0, output_usd_per_token=0,
                  max_output_tokens=budget["tokens"])
    return {"step": step, "next": next_step, "queue": proc["in"], "process": proc["name"],
            "version": version, "skill": spec["skill"], "skill_version": versions[skill], "prompt": prompt,
            "classes": list(proc["out_by_class"]), "dispositions": list(p["classification"]["dispositions"]),
            "routes": [r for rows in settings["copilot_variants"].values() for r in rows] + [strata],
            "tokens": budget["tokens"], "iterations": band["max_iterations"], "reserve_usd": budget["usd"],
            "host_limits": settings["host_limits"], "timeout": duration(settings["step_timeout"])}


def worktree(state, checkout, revision, name):
    if not re.fullmatch(r"[a-f0-9]{40}", revision) or not re.fullmatch(r"[a-f0-9]{32}", name):
        raise ValueError("invalid worktree revision or name")
    state, checkout = Path(state).resolve(strict=True), Path(checkout).resolve(strict=True)
    if state.is_relative_to(checkout) or checkout.is_relative_to(state):
        raise ValueError("private runner state must be separate from checkout")
    repo, tree = state / "source.git", state / name

    def git(*args):
        return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", *args],
                                       text=True, stderr=subprocess.PIPE).strip()

    if not repo.exists():
        git("init", "--bare", "--quiet", str(repo))
    if not tree.exists():
        git("--git-dir", str(repo), "fetch", "--no-tags", "--quiet", str(checkout), revision)
        git("--git-dir", str(repo), "worktree", "add", "--no-checkout", "--detach", str(tree), revision)
        # Routing needs only the source document, never executable repo-local OpenCode configuration.
        git("-C", str(tree), "sparse-checkout", "set", "--no-cone", "/TODO.md")
        git("-C", str(tree), "checkout", "--quiet", "--detach", revision)
    if (git("-C", str(tree), "rev-parse", "HEAD") != revision or
            Path(git("-C", str(tree), "rev-parse", "--path-format=absolute", "--git-common-dir")) != repo
            or git("-C", str(tree), "status", "--porcelain")
            or {p.name for p in tree.iterdir()} != {".git", "TODO.md"} or (tree / "TODO.md").is_symlink()):
        raise Refused("unsafe or changed category-only worktree")
    return tree


def result(text, bundle):
    value = json.loads(text)
    if (value["work_class"] not in bundle["classes"] or value["disposition"] not in bundle["dispositions"]
            or not isinstance(value["evidence"], str) or not value["evidence"].strip()):
        raise ValueError("invalid category-only result")
    for name, fields in FIELDS.items():
        block = value[name]
        if not isinstance(block, dict) or set(block) != set(fields) or not all(
                isinstance(v, str) and v.strip() for v in block.values()):
            raise ValueError("incomplete " + name)
    if value["retrospective"]["cheaper"] not in ("yes", "no", "unsure"):
        raise ValueError("invalid retrospective.cheaper")
    return value


def publish(ledger, store, traces, run):
    row = ledger.get(run)
    if row["state"] == "done":
        return
    if row["state"] != "publishing":
        raise Refused("run has no durable completion")
    pin = json.loads(row["pin"])
    traces.publish(row, ledger.usage(run))
    store.project_step(row["item"], run, "sofa-" + run, row["trace"], pin, json.loads(row["output"]))
    ledger.published(run)


def dispatch(ledger, store, traces, gateway, bundle, *, routes, output_cap, checkout, state, transport):
    if (not routes or any(r not in bundle["routes"] for r in routes) or
            type(output_cap) is not int or output_cap <= 0):
        raise ValueError("expected pinned route selection and positive output cap")
    queue = bundle["queue"]
    ready = sorted(store.step_ready(queue), key=lambda i: (i["priority"],
                   datetime.fromisoformat(i["created_at"].replace("Z", "+00:00")), i["id"]))
    if ready:
        capacity = json.loads(subprocess.check_output([sys.executable, "-c", CAPACITY_PROBE, str(state)]))
        limits = bundle["host_limits"]
        if (capacity["cpu"] < limits["cpu"] or
                capacity["memory"] < limits["memory_bytes"] + limits["min_free_memory_bytes"] or
                capacity["disk"] < limits["workspace_bytes"] + limits["min_free_disk_bytes"]):
            ledger.pause("insufficient host capacity")
            raise Refused("insufficient host capacity; work remains queued")
    candidates = []
    for item in ready:
        meta = item["metadata"]["sofa"]
        if (meta["schema_version"] != 1 or meta.get("untrusted") or meta.get("next_step")
                or meta["source"]["path"] != "TODO.md" or not item["title"] or not item["description"]):
            raise Refused("invalid trusted intake record: " + item["id"])
        candidates.append({**{k: bundle[k] for k in ("queue", "step", "process", "next", "version", "skill",
                                                      "skill_version", "tokens", "iterations")},
                           "reserve_usd": bundle["reserve_usd"] if any(r["provider"] == "copilot"
                                                                       for r in routes) else 0,
                           "priority": item["priority"], "item": item["id"], "family": item["id"],
                           "workspace": hashlib.sha256(item["id"].encode()).hexdigest()[:32],
                           "base": meta["source"]["revision"], "routes": routes,
                           "source_version": meta["source"]["entry_sha256"]})
    try:
        run = ledger.admit(candidates)
    except HardLimit:
        # The refusal was committed before attempting to look up a reset.
        if reset := gateway.reset_at():
            ledger.pause("budget-exhausted", reset)
        raise
    if run is None:
        return None
    pin = json.loads(ledger.get(run)["pin"])
    actor = "sofa-" + run
    try:
        for route in routes:
            gateway.health(route)
    except Exception as exc:
        ledger.cancel(run, "metering unavailable: " + type(exc).__name__)
        ledger.pause("metering unavailable")
        raise
    # Recheck readiness atomically in Beads itself, not just at list time.
    claimed = store.step_ready(queue, actor=actor, priority=pin["priority"])
    if isinstance(claimed, list):
        claimed = claimed[0] if claimed else None
    if not claimed or claimed["id"] != pin["item"]:
        if claimed:
            store.release(claimed["id"], actor)
        ledger.cancel(run, "queue changed before claim")
        raise Refused("queue changed before claim; nothing dispatched")
    try:
        item = store.issue(pin["item"])
        if (item["assignee"] != actor or item["status"] != "in_progress" or
                item["metadata"]["sofa"]["source"]["revision"] != pin["base"] or
                hashlib.sha256(item["description"].encode()).hexdigest() != pin["source_version"]):
            raise Refused("claim or source changed")
        tree = worktree(state, checkout, pin["base"], pin["workspace"])
        prompt = bundle["prompt"] + "\nWork item data:\n" + encode({k: item[k] for k in (
            "id", "title", "description", "metadata")})
        deadline = time.monotonic() + bundle["timeout"]
        for index, route in enumerate(routes):
            alias = "route-" + hashlib.sha256(encode(identity(route)).encode()).hexdigest()[:16]
            try:
                timeout = int(deadline - time.monotonic())
                if timeout < 1:
                    raise Refused("step deadline reached")
                cap = min(output_cap, route["max_output_tokens"])
                with bridge(ledger, run, route, alias, gateway, cap) as (url, turn):
                    text = transport(cwd=tree, home=Path(state) / ("home-" + run + "-" + str(index)),
                                     session=pin["session"], model=alias, base_url=url, prompt=prompt,
                                     max_output_tokens=cap, timeout=timeout)
                if not turn["charged"]:
                    raise Refused("assistant output without a settled request")
                ledger.complete(run, result(text, bundle))
                break
            except BudgetExceeded:
                store.release(pin["item"], actor)
                if reset := gateway.reset_at():
                    ledger.pause("gateway budget-exhausted", reset)
                raise
            except NotDispatched:
                if index + 1 == len(routes):
                    raise
    except Exception as exc:
        if ledger.get(run)["state"] == "reserved":
            ledger.cancel(run, f"{type(exc).__name__}: {exc}")
        raise
    publish(ledger, store, traces, run)
    return run
