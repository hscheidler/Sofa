"""Project declarations select resources; only the operator binds executable commands and endpoints."""

import getpass
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from .gateway import local_json


LIB = Path(__file__).resolve().parents[1]
SHARED = LIB.parents[1] / "share/sofa" if LIB.parent.name == "libexec" else LIB
WORKFLOWS = SHARED / ("examples" if SHARED == LIB else "workflows")
MODELS = SHARED / ("defaults" if SHARED == LIB else "models")
CHUFU = "shared:chufu-intake.json"


def state_dir(repo):
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home()/".local/state")).expanduser()
    path = base / "sofa/projects" / hashlib.sha256(os.fsencode(repo)).hexdigest()
    if not path.is_absolute() or path.resolve().is_relative_to(repo):
        raise ValueError("operator state must be outside the project at an absolute path")
    return path


def local_file(folder, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError(f"invalid configuration resource: {name!r}")
    path = folder / name
    if folder.is_symlink() or path.resolve() != path or not path.is_file():
        raise ValueError(f"missing or linked configuration resource: {path}")
    return path


def write_json(path, value):
    if path.is_symlink():
        raise ValueError(f"refusing linked configuration: {path}")
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(value, f, indent=None if path.suffix == ".jsonl" else 2)
            f.write("\n")
            f.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def selection(repo):
    path = local_file(repo/".sofa", "project.json")
    cfg = read_json(path)
    if not isinstance(cfg, dict) or set(cfg) != {"workflow", "skills", "models"}:
        raise ValueError(f"expected workflow, skills and models in {path}")
    if cfg["workflow"] is None:
        raise ValueError(f"no project workflow configured: {path}")
    ref = cfg["workflow"]
    if not isinstance(ref, str):
        raise ValueError("expected a project workflow filename or shared: reference")
    shared = ref.startswith("shared:")
    source = local_file(WORKFLOWS if shared else path.parent, ref.removeprefix("shared:"))
    return cfg, source, shared


def model_inventory(base):
    u = urlsplit(base)
    if (u.scheme != "http" or u.hostname not in ("host.docker.internal", "127.0.0.1", "localhost", "::1")
            or not u.port or u.path.rstrip("/") != "/v1" or u.query or u.fragment
            or u.username is not None or u.password is not None):
        raise ValueError("use a local OpenAI-compatible HTTP URL with a port and /v1; no credentials in the URL")
    data, _ = local_json(base.rstrip("/") + "/models", {}, None, 10)
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("model server returned no data inventory")
    models = {r["id"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)
              and re.fullmatch(r"[\w./:+-]{1,256}", r["id"])}
    if rows and not models:
        raise ValueError("model server advertised no usable model IDs")
    return models


def prompt(label, default):
    try:
        return input(f"{label} [{default}]: ").strip() or str(default)
    except EOFError:
        raise ValueError("setup requires confirmation; rerun sofa init in a terminal") from None


def validate_timing(timeout, reserve):
    if type(timeout) is not int or not 1 <= timeout <= 3600:
        raise ValueError("expected a 1..3600 second step timeout")
    if type(reserve) is not int or not 0 <= reserve < timeout:
        raise ValueError("final-answer reserve must be in seconds, at least zero and less than the step timeout")


def initialize_config(repo, choice=None):
    folder = repo/".sofa"
    if folder.is_symlink():
        raise ValueError(f"refusing linked project configuration: {folder}")
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder/"project.json"
    private = state_dir(repo)
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    existing = read_json(local_file(folder, path.name)) if path.exists() else None
    reuse_workflow = existing is not None and choice is None
    if existing is not None and choice is None:
        if isinstance(existing, dict) and existing.get("workflow") is None:
            return path
        cfg, source, _ = selection(repo)
        if "planner" not in read_json(source) or (private/"operator.json").is_file():
            return path
        choice = "chufu"
    default = "chufu" if repo == Path("/workspaces/b-tree") else "none"
    if choice is None:
        import sys
        choice = prompt("Project workflow (chufu for local intake/planning, none to configure later)", default
                        ) if sys.stdin.isatty() else default
    if choice not in ("none", "chufu"):
        raise ValueError("workflow must be chufu or none")
    if choice == "none":
        write_json(path, dict(workflow=None, skills={}, models={}))
        return path

    if not shutil.which("opencode"):
        raise ValueError("Chufu planning requires opencode on PATH")
    from .profile import load_profile
    load_profile()
    local_file(WORKFLOWS, CHUFU.removeprefix("shared:"))
    base = prompt("Local static model API base (no key)", "http://host.docker.internal:8080/v1").rstrip("/")
    models = sorted(model_inventory(base))
    if not models:
        raise ValueError(f"{base}/models returned an empty inventory; load a model on the server and rerun init")
    for i, name in enumerate(models, 1):
        print(f"  {i}. {name}")
    number = prompt("Planner model number", 1)
    if not number.isdecimal() or not 1 <= int(number) <= len(models):
        raise ValueError("choose a model number from the advertised inventory")
    model = models[int(number)-1]
    owner = prompt("Human decision owner", getpass.getuser())
    timing = read_json(local_file(MODELS, "planner-timing.json")).get(model, {})
    if (private/"operator.json").exists():
        previous = read_json(local_file(private, "operator.json"))
        if (previous["base"], previous["model"]) == (base, model):
            timing = {**timing, **previous}
    timeout = int(prompt("Step timeout in seconds", timing.get("timeout", 300)))
    reserve = int(prompt("Seconds to keep for the final answer instead of research (0 disables reserve)",
                         min(timing.get("final_answer_reserve_seconds", 0), max(0, timeout-1))))
    validate_timing(timeout, reserve)
    print(f"On launch, send issue text and evidence from committed source/tests to {model} at {base} "
          "for intake and planning only. Classification shell commands run offline on a read-only snapshot. "
          "No paid routes, code edits or automatic merges.")
    if prompt("Save these settings (yes/no)", "yes").lower() not in ("yes", "y"):
        raise ValueError("setup not approved; no model binding saved")
    from .ledger import Ledger
    db = private/"ledger.db"
    if not db.exists():
        if (private/"operator.json").exists():
            raise ValueError("operator binding exists but ledger is missing; restore it before running")
        Ledger.create(db, 1, 1)  # Positive pool required by the ledger; only zero-cost static routes are admitted.
    cfg = dict(workflow=existing["workflow"] if reuse_workflow else CHUFU,
               skills=existing.get("skills", {}) if isinstance(existing, dict) else {}, models={"planner": model})
    write_json(private/"operator.json", dict(base=base, model=model, owner=owner, timeout=timeout,
                                             source_research="offline-read-only", final_answer_reserve_seconds=reserve))
    write_json(path, cfg)
    return path
