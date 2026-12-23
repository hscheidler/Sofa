"""Project declarations select resources; only the operator binds executable commands and endpoints.

The ledger pool and the operator binding are one pair: `initialize_config` refuses a project holding only one
of them before it asks anything, so a half-configured pair is repaired rather than answered past.
"""

import getpass
import hashlib
import json
import os
import re
import shutil
import tempfile
import yaml
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit

from diwan import Refused

from .gateway import local_json


LIB = Path(__file__).resolve().parents[1]
INSTALLED = LIB.parent.name == "libexec"
SHARED = LIB.parents[1] / "share/sofa" if INSTALLED else LIB.parent
WORKFLOWS = SHARED / "config" / "workflows"
MODELS = SHARED / "config" / "models"
CHUFU = "shared:chufu-intake.json"
SOFA = "shared:sofa-native.json"
SPEC = "shared:spec-driven.json"
# `sofa init` choices that bind a workflow: choice -> (shared workflow reference, process profile name).
WORKFLOW_CHOICES = {"chufu": (CHUFU, "mvp"), "sofa": (SOFA, "sofa"), "spec": (SPEC, "spec")}
# The Sofa-native default binding: a hosted implementer and an independent verifier behind the operator's
# gateway, and the local flat-rate model for the high-volume classification steps.
DEFAULT_IMPLEMENTER = "deepseek/deepseek-v4.1-flash-1017"
DEFAULT_VERIFIER = "z-ai/glm-5.3-flash"
DEFAULT_CLASSIFIER = "strata"
DEFAULT_OUTPUT_TOKENS = 32768
# The verifier reasons longer than the implementer before it writes its answer, and its answer is a JSON
# object the step must not lose. Default it above the implementer so a long deliberation cannot truncate it;
# an operator's explicit `verifier_output` still wins.
DEFAULT_VERIFIER_OUTPUT_TOKENS = 65536


def state_dir(repo):
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home()/".local/state")).expanduser()
    # Key by the canonical absolute path so "." or a trailing slash does not mint a second state directory for
    # the same project; a project must have exactly one.
    key = Path(repo).resolve()
    path = base / "sofa/projects" / hashlib.sha256(os.fsencode(key)).hexdigest()
    if not path.is_absolute() or path.resolve().is_relative_to(key):
        raise ValueError("operator state must be outside the project at an absolute path")
    return path


def ledger_path(repo):
    """The project's accounting ledger, beside the issue store so project runtime state is project-local."""
    return Path(repo) / ".sofa" / "ledger.db"


def local_file(folder, name):
    if not isinstance(name, str) or not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError(f"invalid configuration resource: {name!r}")
    path = folder / name
    if folder.is_symlink() or path.resolve() != path or not path.is_file():
        raise ValueError(f"missing or linked configuration resource: {path}")
    return path


def gateway_rows():
    """The installed LiteLLM catalog (`share/sofa/config/gateway/strata.yaml`) model entries."""
    from .profile import load_yaml
    return load_yaml(local_file(SHARED/"config"/"gateway", "strata.yaml").read_text())["model_list"]


def gateway_catalog():
    """Alias to (billing provider, input rate, output rate, upstream model) from the catalog.

    The catalog is keyed by gateway alias; callers display the upstream model, never the alias or
    the transport provider name such as strata.
    """
    try:
        rows = gateway_rows()
    except Exception:
        return {}
    catalog = {}
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        name = row.get("model_name")
        params = row.get("litellm_params")
        if isinstance(name, str) and isinstance(params, dict):
            try:
                provider = model_entry(row)[0]
            except Exception:
                provider = None
            route = params.get("model")
            upstream = str(route).split("/", 1)[1] if isinstance(route, str) and "/" in route else (
                str(route) if isinstance(route, str) else "")
            catalog[name] = (provider, params.get("input_cost_per_token"),
                             params.get("output_cost_per_token"), upstream)
    return catalog


def model_history(model=None):
    """Historical ``(provider, upstream, input_rate, output_rate)`` rows by ledger model id.

    A stable ledger id can route to different upstream models over time. The registry records
    those previous bindings so provider-spend readers can attribute older settled requests to the
    model that actually served them instead of calling the shared id a model or a provider.
    Malformed or unreadable entries are ignored so a broken optional block cannot fail a report.
    """
    try:
        doc = registry_document()
    except REGISTRY_READ_ERRORS:
        return {}
    raw = doc.get("model_history") if isinstance(doc, dict) else None
    table: dict[str, list[dict[str, object]]] = {}
    if not isinstance(raw, dict):
        return table
    for alias, entries in raw.items():
        if not isinstance(alias, str) or not alias or not isinstance(entries, list):
            continue
        rows: list[dict[str, object]] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            provider = entry.get("provider")
            upstream = entry.get("upstream")
            if not isinstance(provider, str) or not provider or not isinstance(upstream, str) or not upstream:
                continue
            row: dict[str, object] = {"provider": provider, "upstream": upstream}
            for key in ("input_rate", "output_rate"):
                value = entry.get(key)
                row[key] = float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None
            rows.append(row)
        if rows:
            table[alias] = rows
    return table.get(model, []) if model is not None else table


def display_model(model, catalog=None):
    """Return the upstream model name for a controller/ledger model alias.

    Historical aliases (``strata``, ``z-ai/glm-5.3-flash``,
    ``deepseek/deepseek-v4.1-flash-1017``) are routing ids, not current
    model names. The gateway catalog maps each to its configured upstream model;
    an unknown model is left unchanged so a retired route still renders literally.
    """
    raw = str(model or "")
    if not raw:
        return ""
    info = (catalog if catalog is not None else gateway_catalog()).get(raw)
    if isinstance(info, (tuple, list)) and len(info) > 3 and info[3]:
        return str(info[3])
    return raw


def route_parallel_caps():
    """{alias: cap} from the installed catalog's `litellm_params.max_parallel_requests`.

    The profile's per-provider key lumps every hosted alias together, so a burst on one
    alias either blocks unrelated work or misses the verifier fan-out. LiteLLM's own
    `max_parallel_requests` is the limit it enforces per deployment, so the admission
    bound is read from the catalog row, never guessed from the route name. A row that
    lists no cap, or no positive integer cap, sits at the floor 1: an alias the catalog
    does not bound is never more permissive than the default. A row without a
    `litellm_params.model_name` alias is skipped, because there is no alias to bound.
    An unreadable catalog returns {} so the caller records route.cap_unavailable and its
    `caps.get(alias, 1)` fallback admits one turn instead of failing the tick. Every catalog
    state that cannot yield the alias->cap map degrades the same way: a read error, a parser
    error outside the OSError/ValueError family, and a payload that parses but is not a list
    (`model_list:` left null, or a scalar) all return {} instead of escaping and failing the
    tick. The degrade promise is total, because the caller relies on the empty map rather than
    on catching anything itself. Degrading totally and flooring per row are two layers, not
    one: the total degrade covers a catalog that cannot be read or is not a list of rows, and
    the per-row floor covers a cap the row cannot represent as a positive integer -- a
    non-numeric cap raises ValueError or TypeError, `.inf`/`-.inf` raises OverflowError -- so a
    single misconfigured row never discards the caps of the rest of the catalog.
    """
    try:
        rows = gateway_rows()
        # A wrong-shaped payload is raised here on purpose so it takes the same degrade path as a
        # raised read error; the loop below stays inside this same boundary.
        if not isinstance(rows, list):
            raise ValueError("catalog model_list is not a list of rows")
        caps: dict[str, int] = {}
        # The iteration stays inside the read boundary: a row shape that raises while being
        # unwrapped returns {} like every other unusable catalog state, so the caller's
        # caps.get(alias, 1) fallback still admits one turn instead of failing the tick.
        for row in rows:
            # LiteLLM's catalog names the alias at the row top level; older fixtures put it inside
            # litellm_params, so accept that spelling as a fallback but never ignore the real one.
            alias = row.get("model_name") if isinstance(row, dict) else None
            params = row.get("litellm_params") if isinstance(row, dict) else None
            if not isinstance(alias, str) or not alias:
                alias = params.get("model_name") if isinstance(params, dict) else None
            if not isinstance(alias, str) or not alias:
                continue
            # The floor lives in one per-row clause, so a bad cap floors that alias alone and leaves
            # the rest of the catalog intact: `.get(..., 1)` covers an absent key, `int()` a
            # non-numeric cap, the tuple covers `.inf`/`-.inf` (a plausible spelling for "unlimited")
            # which raises OverflowError, and `max()` clamps a zero or negative cap up to the floor.
            try:
                cap = int(params.get("max_parallel_requests", 1))
            except (TypeError, ValueError, OverflowError):
                cap = 1
            caps[alias] = max(1, cap)
    # The read boundary names Exception on purpose: load_yaml() behind gateway_rows() raises a
    # parser-specific type that (OSError, ValueError, KeyError, TypeError) does not cover, and an
    # unreadable catalog must degrade to a one-turn admission rather than fail the tick.
    # gateway_binding() widens the same way for the same fail-soft reason.
    except Exception:
        return {}
    return caps


def model_entry(row: object) -> tuple[str, str]:
    """The registry entry's (provider, kind): its own fields, else the route prefix.

    A model entry declares the provider that bills it and whether it is served locally.
    `litellm_params.model` is the gateway route, not the billing party (an `openai/…` route is the
    local `strata` engine, an `openrouter/…` route the OpenRouter broker), so the prefix is only the
    fallback a catalog written before the entries carried those fields still needs: reading the
    prefix first is what mislabels a second hosted provider as OpenRouter.
    """
    provider = row.get("provider") if isinstance(row, dict) else None
    kind = row.get("kind") if isinstance(row, dict) else None
    params = row.get("litellm_params") if isinstance(row, dict) else None
    model = params.get("model") if isinstance(params, dict) else None
    prefix = model.partition("/")[0] if isinstance(model, str) else ""
    if not (isinstance(provider, str) and provider):
        provider = {"openai": "strata", "openrouter": "openrouter"}.get(prefix, prefix)
    if not (isinstance(kind, str) and kind):
        kind = "local" if provider == "strata" else "hosted"
    return provider, kind


def openrouter_rates() -> dict[str, tuple[float, float]]:
    """{alias: (input_usd_per_token, output_usd_per_token)} for the priced OpenRouter entries.

    Keyed by the registry alias, so a caller reserving a route reads the rate the entry declares.
    The map stays OpenRouter-only on purpose: `sofa init` refuses an implementer or verifier that is
    not in it (project_config.py:initialize_config), so the name is the contract every caller relies
    on and a priced entry on another provider is left out. Who bills the entry comes from
    `model_entry`, not from the route prefix, so a differently named route still counts.
    """
    rates: dict[str, tuple[float, float]] = {}
    for row in gateway_rows():
        params = row["litellm_params"]
        if model_entry(row)[0] != "openrouter":
            continue
        if "input_cost_per_token" not in params and "output_cost_per_token" not in params:
            continue
        rates[row["model_name"]] = (float(params.get("input_cost_per_token", 0)),
                                    float(params.get("output_cost_per_token", 0)))
    return rates


def gateway_providers() -> dict[str, list[str]]:
    """{provider: [model, ...]} from the installed catalog.

    The provider is the entry's own (`model_entry`), so two entries sharing a route prefix but
    billed by different parties stay apart. The name is the last segment of `litellm_params.model`:
    `beta` for a single-segment route (`vertex/beta`), and `alpha` for a namespaced route
    (`openrouter/lab/alpha`), where the vendor namespace is stripped with the broker prefix.
    """
    routed: dict[str, list[tuple[str, str, str]]] = {}
    for row in gateway_rows():
        model = row["litellm_params"]["model"]
        alias = row.get("model_name")
        # The catalog's own alias is carried beside the route, so a name later found to repeat has a
        # spelling the catalog already declares; nothing is invented out of the route string.
        routed.setdefault(model_entry(row)[0], []).append(
            (model.rsplit("/", 1)[-1], model, alias if isinstance(alias, str) and alias else model))
    providers: dict[str, list[str]] = {}
    for provider, entries in routed.items():
        leaves = [leaf for leaf, _, _ in entries]
        # Two aliases can route to the same leaf (`openrouter/lab/alpha`, `openrouter/z-ai/alpha`, or a
        # namespaced `vertex/beta` beside a single-segment `beta`); the leaf alone would collapse them
        # into one indistinguishable entry. The whole provider's names are decided after every row is
        # read, so a colliding alias keeps its routed path regardless of which row came first, and the
        # two billable routes stay tellable apart.
        collided = {leaf for leaf in leaves if leaves.count(leaf) > 1}
        names = [model if leaf in collided else leaf for leaf, model, _ in entries]
        # Two distinct aliases can also route to one model (a second deployment of the same upstream
        # model). The routed name then repeats and cannot tell them apart, so every occurrence of it is
        # renamed to its catalog alias together: decided per provider, never per arriving row, so the
        # answer cannot depend on which row came first (an order-dependent arm collapsed them).
        repeated = {name for name in names if names.count(name) > 1}
        providers[provider] = [alias if name in repeated else name
                               for name, (_, _, alias) in zip(names, entries)]
    return providers


def local_models() -> set[str]:
    """Catalog aliases whose registry entry says they are served locally.

    The gateway's /v1/models reports `owned_by: openai` for every alias regardless of the real
    provider (BerriAI/litellm#5275), so the kind comes from the catalog, which is authoritative.
    """
    return {row["model_name"] for row in gateway_rows() if model_entry(row)[1] == "local"}


def _preferred(inventory, wanted, exclude=None):
    """`wanted` when the gateway advertises it, otherwise the first advertised name that is not excluded."""
    if wanted in inventory and wanted != exclude:
        return wanted
    return next((name for name in inventory if name != exclude), "")


def materialize_workflow(repo, ref):
    """Copy a selected shared workflow into .sofa so the selection lives with the project, and return the
    project-local filename. A ref that is already project-local is returned unchanged."""
    if not ref.startswith("shared:"):
        return ref
    name = Path(ref.removeprefix("shared:")).name
    target = Path(repo) / ".sofa" / name
    if not target.exists():
        target.write_bytes(local_file(WORKFLOWS, name).read_bytes())
    return name


def _chosen(inventory, value):
    if value not in inventory:
        raise ValueError(f"choose a model from the advertised inventory: {value}")
    return value


def gateway_binding():
    """The machine gateway binding when `sofa gateway up` has run, else {}."""
    try:
        from . import gateway_admin
        return gateway_admin.load_binding()
    except Exception:
        return {}


def gateway_bearer(machine):
    key = machine.get("master_key")
    return {"Authorization": "Bearer " + key} if key else {}


def write_json(path, value, *, mode=None):
    """Write `value` atomically; `mode`, when given, is set on the temp file before the replace.

    Setting the mode before the swap is what keeps a private file private for its whole life:
    `os.replace` carries the temp file's mode, so a chmod after it leaves a permissive window and a
    crash between the two leaves the file readable for good. Absent, the umask default is unchanged.
    """
    if path.is_symlink():
        raise ValueError(f"refusing linked configuration: {path}")
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(value, f, indent=None if path.suffix == ".jsonl" else 2)
            f.write("\n")
            f.close()
            if mode is not None:
                tmp.chmod(mode)
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def write_jsonl(path, records):
    """Write one JSON object per line, atomically.

    The append-safe form for a step's per-run records: a step can make several metered runs (the adversarial
    review runs one per perspective), and each run's record is its own line, so a second run extends the file
    instead of colliding with the first."""
    if path.is_symlink():
        raise ValueError(f"refusing linked configuration: {path}")
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            for record in records:
                f.write(json.dumps(record) + "\n")
            f.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


# Bounds for the optional store.commit knobs, declared once so selection() and store_commit.settings()
# cannot disagree about what project.json accepts.
STORE_COMMIT_BOUNDS = {"max_files": (1, 1000000), "max_minutes": (1, 1440)}
STORE_COMMIT_DEFAULTS = {"max_files": 100, "max_minutes": 60}


def commit_settings(cfg):
    """The normalized store.commit mapping from a project.json object.

    Absent `store` keeps every existing project.json valid and yields the 100/60 defaults. Present, the
    section admits only `commit`, and `commit` only the two bounded positive-integer knobs; `type(...) is int`
    keeps a bool (a JSON true/false) from passing as a number. store_commit.settings delegates here so the
    store and selection share one rule instead of two copies that drift.
    """
    store = cfg.get("store", {})
    if not isinstance(store, dict) or set(store) - {"commit"}:
        raise ValueError("expected only a commit section in project store")
    commit = store.get("commit", {})
    if not isinstance(commit, dict):
        raise ValueError("expected a store commit object")
    if set(commit) - set(STORE_COMMIT_BOUNDS):
        raise ValueError("expected only " + ", ".join(STORE_COMMIT_BOUNDS) + " in store.commit")
    values = dict(STORE_COMMIT_DEFAULTS)
    for name, (low, high) in STORE_COMMIT_BOUNDS.items():
        if name not in commit:
            continue
        value = commit[name]
        # Two separate refusals, not one combined condition: a bool/str and an out-of-bounds int are distinct
        # inputs, and each must be named so a caller reads which rule it broke.
        if type(value) is not int:
            raise ValueError(f"expected an integer {name} in store.commit")
        if not low <= value <= high:
            raise ValueError(f"expected {name} in {low}..{high} in store.commit")
        values[name] = value
    return values


def selection(repo):
    path = local_file(repo/".sofa", "project.json")
    cfg = read_json(path)
    if not isinstance(cfg, dict) or set(cfg) - {"store", "gateway_optimizer"} != {"workflow", "skills", "models"}:
        raise ValueError(f"expected workflow, skills and models in {path}")
    commit_settings(cfg)
    from . import gateway_optimizer
    gateway_optimizer.configured(cfg)
    if cfg["workflow"] is None:
        raise ValueError(f"no project workflow configured: {path}")
    ref = cfg["workflow"]
    if not isinstance(ref, str):
        raise ValueError("expected a project workflow filename or shared: reference")
    shared = ref.startswith("shared:")
    source = local_file(WORKFLOWS if shared else path.parent, ref.removeprefix("shared:"))
    return cfg, source, shared


def workflow_path(referrer, ref):
    if not isinstance(ref, str) or not ref or ref.startswith("/") or ".." in Path(ref).parts:
        raise ValueError("expected a workflow filename or shared: reference")
    if ref.startswith("shared:"):
        return local_file(WORKFLOWS, ref.removeprefix("shared:"))
    return local_file(referrer.parent, ref)


def resolve_workflow(path, seen=()):
    """Resolve a workflow selection, following `extends` so a project customizes a
    shared default instead of copying it: a later edit to the default reaches every
    project that extends it. `processes` may be replaced, or adjusted with `include`
    and `exclude`; `profile`/`planner` and other keys override the base."""
    if path in seen:
        raise ValueError(f"workflow extends cycle: {path}")
    data = read_json(path)
    if not isinstance(data, dict):
        raise ValueError(f"workflow must be an object: {path}")
    data = dict(data)
    parent = data.pop("extends", None)
    if parent is None:
        return data
    merged = resolve_workflow(workflow_path(path, parent), (*seen, path))
    for key in ("profile", "planner"):
        if key in data:
            merged[key] = data.pop(key)
    for extra in data.pop("include", []):
        if extra not in merged.get("processes", []):
            merged.setdefault("processes", []).append(extra)
    exclude = set(data.pop("exclude", []))
    if "processes" in data:
        merged["processes"] = data.pop("processes")
    if "processes" in merged:
        merged["processes"] = [p for p in merged["processes"] if p not in exclude]
    merged.update(data)
    return merged


def load_workflow(repo):
    """The resolved workflow selection for a project: (config, template, shared)."""
    cfg, source, shared = selection(repo)
    spec = resolve_workflow(source)
    if "processes" in spec and (not isinstance(spec["processes"], list) or not spec["processes"]):
        raise ValueError("workflow selects no processes")
    return cfg, spec, shared


def classifier_headers(private):
    name = "classifier-gateway.key"
    if not os.path.lexists(private/name):
        return {}
    keyfile = local_file(private, name)
    info = keyfile.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f"{keyfile} must be a private gateway client key owned by the operator")
    key = keyfile.read_text().strip()
    if not key or any(c.isspace() for c in key):
        raise ValueError(f"expected a single nonempty gateway key in {keyfile}")
    return {"Authorization": "Bearer " + key}


def _local_v1_models_url(base):
    """The `/models` URL for a local OpenAI-compatible base, refusing anything else.

    The guard lives in one place so a caller (a health probe as well as the
    inventory read) cannot fetch a remote or credentialed base by accident, and
    so a bad base is named before any request is made. The message is the
    reviewed text an operator sees.
    """
    u = urlsplit(base)
    if (u.scheme != "http" or u.hostname not in ("host.docker.internal", "127.0.0.1", "localhost", "::1")
            or not u.port or u.path.rstrip("/") != "/v1" or u.query or u.fragment
            or u.username is not None or u.password is not None):
        raise ValueError("use a local OpenAI-compatible HTTP URL with a port and /v1; no credentials in the URL")
    return base.rstrip("/") + "/models"


def model_inventory(base, *, headers=None):
    data, _ = local_json(_local_v1_models_url(base), headers or {}, None, 10)
    rows = data.get("data") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise ValueError("model server returned no data inventory")
    models = {r["id"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)
              and re.fullmatch(r"[\w./:+-]{1,256}", r["id"])}
    if rows and not models:
        raise ValueError("model server advertised no usable model IDs")
    return models


def service_health(base, *, headers=None, timeout=10):
    """Report whether a local model gateway answers its `/models` endpoint; never raise.

    A health report is a result, not a fault: the base guard's refusal, a
    transport fault, an HTTP error status and the gateway's own empty/non-JSON
    refusal are all reported with an actionable remedy, so a caller (a preflight
    or an operator command) can show a down gateway instead of crashing on it.
    The body is not inspected: any JSON document behind a 200 means the endpoint
    serves requests; `model_inventory` is what validates the inventory shape.
    """
    endpoint = base.rstrip("/")
    try:
        local_json(_local_v1_models_url(base), headers or {}, None, timeout)
    # URLError is an OSError subclass, so the transport-fault clause needs no
    # separate name. http.client's HTTPException family (BadStatusLine,
    # LineTooLong, IncompleteRead) is NOT an OSError: urllib re-raises it raw
    # from getresponse()/read(), so without its own name here a gateway that
    # answers garbage or truncates its body makes the probe raise — exactly the
    # fault it exists to report.
    except (ValueError, Refused, HTTPError, HTTPException, OSError) as exc:
        if isinstance(exc, ValueError):
            remedy = ("use a local OpenAI-compatible HTTP base with an explicit port and /v1, "
                      "and no credentials in the URL")
        elif isinstance(exc, HTTPError):
            remedy = f"start or repair the gateway behind {endpoint}; its log shows HTTP {exc.code}"
        elif isinstance(exc, HTTPException):
            remedy = (f"the service at {endpoint} did not answer as HTTP; check what listens on that "
                      f"port and that the gateway is healthy")
        else:
            remedy = f"start the model server at {endpoint} and check that {endpoint}/models answers"
        return {"ok": False, "endpoint": endpoint, "error": str(exc), "remedy": remedy}
    return {"ok": True, "endpoint": endpoint}


POOL_NAMES = ("implementation", "verification", "classification", "decision")
MODELS_FILE = "config/models/models.yaml"
# One name for the registry read/shape error family: every reader below degrades on the same
# failures, so a site that widened or narrowed its own tuple would change one fallback silently.
# The YAML parser's own exception class is not in this tuple: registry_document translates a parser
# failure into this family at its single read site. Every reader then degrades on one closed tuple
# instead of each guessing whether a malformed document escapes it.
REGISTRY_READ_ERRORS = (OSError, ValueError, KeyError, TypeError)


def registry_document():
    """The model-pool registry document, read through the installed share path.

    A malformed document is raised as ValueError, so no caller can miss it: a hand-edited or
    wrong-shaped models.yaml takes the same degrade path as a missing one, not a bare traceback out
    of container start or init.
    """
    # The import stays local like gateway_rows': profile is loaded lazily, so importing
    # project_config never pulls the profile module in at import time.
    from .profile import load_yaml
    try:
        return load_yaml(local_file(MODELS, "models.yaml").read_bytes())
    except REGISTRY_READ_ERRORS:
        raise
    except yaml.YAMLError as exc:
        # The parser's own class is caught by name here, at the one read site: a hand-edited
        # models.yaml is translated so every reader below degrades on the closed
        # REGISTRY_READ_ERRORS tuple, while an unrelated defect in the loader still raises instead
        # of being relabelled as a bad registry file. tests/sofa/test_mypy_config_guard.py pins one
        # bare `import yaml` in chufu/preflight/profile, not this import; a removed import here is
        # caught by the pinned ruff F821 rule instead.
        raise ValueError(f"{MODELS_FILE} is not readable YAML: {exc}") from exc


def registry_aliases() -> set[str]:
    """Registered model aliases, falling back to the gateway catalog when the registry is absent."""
    try:
        doc = registry_document()
    except REGISTRY_READ_ERRORS:
        try:
            return {row["model_name"] for row in gateway_rows()}
        except REGISTRY_READ_ERRORS:
            return set()
    models = doc.get("models") if isinstance(doc, dict) else None
    if not isinstance(models, dict):
        return set()
    return {name for name in models if isinstance(name, str)}


def registry_rates() -> dict[str, tuple[float, float]]:
    """Rates from registry entries, with the gateway catalog only as a fallback."""
    rates: dict[str, tuple[float, float]] = {}
    try:
        doc = registry_document()
    except REGISTRY_READ_ERRORS:
        doc = {}
    models = doc.get("models") if isinstance(doc, dict) else None
    if isinstance(models, dict):
        for alias, entry in models.items():
            if not isinstance(alias, str) or not isinstance(entry, dict):
                continue
            input_rate = entry.get("input_rate")
            output_rate = entry.get("output_rate")
            if input_rate is None or output_rate is None:
                continue
            try:
                rates[alias] = (float(input_rate), float(output_rate))
            except (TypeError, ValueError):
                continue
    try:
        fallback = openrouter_rates()
    except REGISTRY_READ_ERRORS:
        fallback = {}
    for alias, pair in fallback.items():
        rates.setdefault(alias, pair)
    return rates


def registry_degraded() -> bool:
    """True when the registry file itself could not be read, so an alias set is a fallback.

    `registry_aliases` answers with the gateway catalog when the registry read fails, and that set
    cannot tell a retired alias from an unreadable registry. A refusal that blames retirement must
    know which of the two happened, so this asks the same read once more instead of guessing from a
    set that already lost the distinction.
    """
    try:
        registry_document()
    except REGISTRY_READ_ERRORS:
        return True
    return False


def bound_models(binding):
    """The implementer, verifier and classifier aliases a binding's pools name, else None.

    `pools` is the binding's contract, so a reader derives the alias from its role instead of a mirrored
    model/verifier_model/classifier_model key a pool retarget would leave stale. A missing or malformed
    pool yields None, which the caller reports as unbound rather than guessing an alias. The first member
    of a role's list is the active alias; later members are fallbacks no reader consumes yet, so a
    multi-member pool resolves to members[0] by this rule and not by accident of list order.
    """
    pools = binding.get("pools") if isinstance(binding, dict) else None
    pools = pools if isinstance(pools, dict) else {}

    def first(role):
        members = pools.get(role)
        return members[0] if isinstance(members, list) and members and isinstance(members[0], str) else None

    return {"model": first("implementation"), "verifier_model": first("verification"),
            "classifier_model": first("classification")}


def _pools_block(value: dict[str, object]) -> dict[str, list[str]] | None:
    """The optional `pools` block, or None when the file declares no block at all.

    A pool is one of the four roles the workflow fills from the catalog, so every pool lists distinct
    registered aliases. A name outside `POOL_NAMES` is a typo in the file an operator edits, not a new
    role, so it is refused by name instead of being carried along unnoticed. The None return keeps an
    absent block apart from a declared-but-empty one, and the caller branches on that, not on
    truthiness: an operator who scaffolds `pools: {}` is told the block is empty instead of being sent
    to the legacy providers.openrouter rule for a block that lists no pool at all.
    """
    pools = value.get("pools")
    if pools is None:
        return None
    if not isinstance(pools, dict):
        raise ValueError(f"expected named model pools in {MODELS_FILE}")
    if not pools:
        raise ValueError(f"a declared pools block must list at least one pool in {MODELS_FILE}")
    unknown = sorted(set(pools) - set(POOL_NAMES))
    if unknown:
        raise ValueError(f"unknown model pool {unknown[0]} in {MODELS_FILE}: expected " + ", ".join(POOL_NAMES))
    for name, members in pools.items():
        if isinstance(members, list) and not members:
            # One refusal, two readers: it opens with the text C10 binds
            # (config/models/models.yaml: pools.<name> is empty) and keeps the pool-rule sentence
            # tests/sofa/test_preflight.py already asserts for a members value that is not a nonempty list.
            raise ValueError(f"{MODELS_FILE}: pools.{name} is empty: model pool {name} must be distinct "
                             f"registered gateway aliases in {MODELS_FILE}")
    registered = {row["model_name"] for row in gateway_rows()}
    checked: dict[str, list[str]] = {}
    for name, members in pools.items():
        if (not isinstance(name, str) or not isinstance(members, list) or not members
                or not all(isinstance(m, str) and m in registered for m in members)
                or len(members) != len(set(members))):
            raise ValueError(f"model pool {name} must be distinct registered gateway aliases in {MODELS_FILE}")
        checked[name] = list(members)
    return checked


def project_models(repo, value):
    if isinstance(value, str):
        folder = MODELS if value.startswith("shared:") else repo/".sofa"
        value = read_json(local_file(folder, value.removeprefix("shared:")))
    if (not isinstance(value, dict) or not isinstance(value.get("planner"), str)
            or set(value) - {"planner", "verifier", "providers", "pools", "classifiers", "daily_requests",
                             "escalation"}):
        raise ValueError("expected a planner and optional verifier, providers, pools, classifiers, "
                         "daily_requests and escalation in project models")
    pools = _pools_block(value)
    providers = value.get("providers", {})
    if not isinstance(providers, dict):
        raise ValueError("expected provider alias lists in project models")
    # The registry decides what a provider may name: any provider the installed catalog serves, not
    # only OpenRouter, so a project on a second hosted or local provider is expressible.
    registered = {row["model_name"] for row in gateway_rows()}
    for name, selected in providers.items():
        if (not isinstance(selected, list) or not selected
                or not all(isinstance(m, str) and m in registered for m in selected)
                or len(selected) != len(set(selected))):
            raise ValueError(f"{name} models must be distinct aliases from the installed gateway catalog")
    verifier = value.get("verifier")
    # A present-but-null verifier is a half-finished edit, not an absent key: without this refusal the
    # project runs planner-only while the file signals an independent verifier, so the file is named.
    if verifier is None and "verifier" in value:
        raise ValueError(f"a declared verifier must name a registered model alias in {MODELS_FILE}")
    if verifier is not None:
        if not isinstance(verifier, str) or verifier == value["planner"]:
            raise ValueError("the verifier must be a registered model alias distinct from the planner")
        if pools is not None:
            if verifier not in pools.get("verification", []):
                raise ValueError(f"the verifier must be a member of pools.verification in {MODELS_FILE}")
            if verifier in pools.get("implementation", []):
                raise ValueError("the verifier may not be an implementation model: the implementer and the "
                                 "verifier must differ")
        elif verifier not in providers.get("openrouter", []):
            raise ValueError("the verifier must be a registered OpenRouter alias in providers.openrouter, "
                             "distinct from the planner")
    escalation = value.get("escalation", [])
    if (not isinstance(escalation, list) or not all(isinstance(alias, str) for alias in escalation)
            or len(escalation) != len(set(escalation))):
        raise ValueError("escalation must be a list of distinct registered model aliases")
    if escalation:
        registered = {row["model_name"] for row in gateway_rows()}
        if any(alias not in registered for alias in escalation):
            raise ValueError("escalation aliases must be registered gateway model aliases")
        if value.get("verifier") in escalation:
            raise ValueError("the verifier may not be an escalation alias: an escalated implementer must differ "
                             "from the verifier")
    classifier_deployments(value)
    daily = value.get("daily_requests", {})
    if (not isinstance(daily, dict) or not set(daily) <= set(value.get("classifiers", []))
            or not all(type(n) is int and 0 < n <= 1000000 for n in daily.values())):
        raise ValueError("daily_requests must map extra classifiers to positive free-request counts per UTC day")
    return value


def classifier_deployments(models: dict) -> dict[str, str]:
    """Additional classification slots must be registered, price-pinned gateway deployments."""
    names = models.get("classifiers", [])
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names) or len(set(names)) != len(names):
        raise ValueError("classifiers must be a list of distinct model aliases")
    if not names:
        return {}
    rows = gateway_rows()
    # The entry's own provider decides who bills the slot (`model_entry`), not the route prefix: an
    # `openrouter/…` route whose entry names another provider is not an OpenRouter deployment, and a
    # zero-price deployment reached through a differently named route is one. Matching the route string
    # against the alias (`"openrouter/"+model_name`) read the prefix instead of the registry and silently
    # dropped any deployment whose upstream model is namespaced.
    allowed = {r["model_name"]: r["model_info"]["id"] for r in rows
               if model_entry(r)[0] == "openrouter" and r["model_name"].endswith(":free")
               and r["litellm_params"].get("extra_body", {}).get("provider") ==
               {"allow_fallbacks": False, "max_price": {"prompt": 0, "completion": 0}}}
    if any(n not in models.get("providers", {}).get("openrouter", []) or n not in allowed
           or n == models["planner"] for n in names):
        raise ValueError("each extra classifier must be a registered, zero-price OpenRouter deployment")
    return {n: allowed[n] for n in names}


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


def context_tokens(model):
    """The alias's declared context window from planner-timing.json, or a refusal naming the alias.

    The value is keyed by alias, so two variants of one provider carry their own window. An alias the file
    does not list, or an entry without a positive integer `context_tokens`, is refused before admission: the
    caller builds the route from it, so no run row and no reservation is created for an undeclared model.
    """
    from diwan import Refused
    try:
        path = local_file(MODELS, "planner-timing.json")
        rows = read_json(path)
    except (OSError, ValueError) as exc:
        # A missing, linked or unparsable timing file is the same refusal as a missing alias: no route exists for
        # an undeclared model, so nothing may reach ledger.admit and no budget may be reserved.
        raise Refused(f"planner-timing.json is unreadable for {model}: {exc}") from exc
    entry = rows.get(model) if isinstance(rows, dict) else None
    value = entry.get("context_tokens") if isinstance(entry, dict) else None
    if type(value) is not int or value <= 0:
        raise Refused(f"planner-timing.json needs a positive integer context_tokens for {model}: {path}")
    return value


def limit(label, default):
    """A typed positive USD amount: a fresh binding has no default to accept.

    Reuses `operator.positive`, the rule preflight applies to the written
    bindings, so init cannot store a value preflight would reject.
    """
    answer = prompt(label, default)
    from .operator import positive
    try:
        value = float(answer)
    except ValueError:
        value = 0.0
    if not positive(value):
        raise ValueError(f"{label}: expected a positive USD amount, got {answer!r}")
    return value


def _refuse_ledger_without_binding(db):
    """Refuse a project whose ledger exists without the operator binding that approved it.

    A pool with no binding still holds the operator's money, so init neither adopts nor re-sizes it, and no
    binding is written to justify it. One message, one raising site: the hoisted check and the ledger block
    both call this, so the two places cannot drift apart on the text an operator reads.
    """
    raise ValueError(f"ledger exists but operator binding is missing; delete {db} and rerun sofa init")


def _refuse_stale_binding(binding, binding_path):
    """Refuse a binding whose pools name aliases the registry no longer lists.

    The refusal names the stored file, not only a rerun: init re-reads that same binding, so a bare
    `rerun sofa init` re-fires the same refusal and the reachable way out is deleting or correcting
    the file the message names, exactly as the ledger refusal names its ledger.
    """
    pools = binding.get("pools") if isinstance(binding, dict) else None
    if not isinstance(pools, dict) or not pools:
        return
    registered = registry_aliases()
    # A single-model (local static) binding has no independent verifier: its pools name aliases the
    # model server advertised, which the gateway registry does not describe. Mirror the write-side
    # non-strict rule (see _refuse_unregistered_member) so an accepted local binding is not refused
    # on its own rerun. An empty registry still fails closed: nothing there can vouch for the member.
    local = pools.get("verification") is None
    stale = []
    for role in POOL_NAMES:
        members = pools.get(role)
        if members is None:
            continue
        if not isinstance(members, list):
            stale.append(f"{role}: not a member list")
            continue
        for member in members:
            if not isinstance(member, str):
                stale.append(f"{role}: not an alias")
            elif member not in registered and not (local and registered):
                stale.append(f"{role}: {member}")
    if stale and not registered:
        # The fail-closed empty set cannot tell a retired alias from an unreadable registry: name the
        # registry repair instead of telling the operator their valid binding was retired.
        raise ValueError("model registry could not be read; no alias can be checked: "
                         + ", ".join(stale) + f"; restore {MODELS_FILE} and rerun sofa init")
    if stale and registry_degraded():
        # The alias set came from the catalog fallback, so a member's absence is a read failure, not
        # a retirement: name the registry repair, never send the operator off to delete a valid
        # binding (and, via the next refusal's message, its paired ledger). The executed case for
        # this leg is CatalogFallbackDegradedStaleCheck in
        # tests/sofa/test_project_config_pair_guard.py: the registry read degrades, the catalog
        # stays readable without the stored member, and the refusal must name the read failure
        # with no delete instruction.
        raise ValueError(f"{MODELS_FILE} could not be read, so pool membership cannot be checked: "
                         + ", ".join(stale) + f"; restore {MODELS_FILE} and rerun sofa init")
    if stale:
        raise ValueError("operator binding names model pool members the registry does not list: "
                         + ", ".join(stale) + f"; if {MODELS_FILE} is missing or unreadable, restore it; "
                         f"otherwise delete {binding_path} and rerun sofa init")


def _refuse_unregistered_member(role, member, registered, *, strict=True):
    """Refuse a pool member the registry the rerun stale check reads does not list.

    One refusal family for every selection site and for the pre-write backstop: the gateway only
    advertises, so an alias it lists but the installed registry omits would be accepted here and
    then refused by the rerun's stale check, which is the loop this closes (c10).

    `strict=False` is the static-local-model branch's rule. That branch answers from a model
    server's own /models inventory, which the gateway registry does not describe, so membership
    there cannot be read as staleness: only a registry that yields no aliases at all is refused,
    because nothing in it can vouch for the member and the rerun's stale check would then have no
    authority to compare against (fail-closed). Refusing every member such a registry omits instead
    breaks a workflow whose models are registered in the local server, not the gateway registry
    (tests/sofa/test_spec_workflow.py::SpecInitBindingTests.test_init_binds_spec).

    A degraded read is named as one, never as a file that does not list the alias: an empty or
    catalog-fallback set cannot tell a retired alias from an unreadable registry, and a reader told
    to choose another alias would retry forever instead of repairing the registry.
    """
    if member in registered or (not strict and registered):
        return
    detail = f"pools.{role}: {member}"
    if not registered:
        if registry_degraded():
            raise ValueError(f"{MODELS_FILE} could not be read; no alias can be checked: {detail}; "
                             f"restore {MODELS_FILE} and rerun sofa init")
    elif registry_degraded():
        raise ValueError(f"{MODELS_FILE} could not be read, so pool membership cannot be checked: {detail}; "
                         f"restore {MODELS_FILE} and rerun sofa init")
    raise ValueError(f"{MODELS_FILE} does not list {member} for pools.{role}; "
                     "choose a registered alias and rerun sofa init")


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
    db = ledger_path(repo)
    if db.exists() and not (private/"operator.json").exists():
        # Hoisted above the interview: a ledger-without-binding project is not something the operator should be
        # able to answer prompts past, so the refusal fires before the workflow and the gateway/model/owner/budget
        # prompts, and nothing is written on the way out.
        _refuse_ledger_without_binding(db)
    default = "chufu" if repo == Path("/workspaces/b-tree") else "none"
    if choice is None:
        import sys
        choice = prompt("Project workflow (sofa = Lights-out Software Factory, spec = "
                        "Specification driven development, chufu for local intake/planning, "
                        "none to configure later)", default) if sys.stdin.isatty() else default
    if choice not in ("none", *WORKFLOW_CHOICES):
        raise ValueError("workflow must be sofa, spec, chufu or none")
    if choice == "none":
        write_json(path, dict(workflow=None, skills={}, models={}))
        return path
    workflow_ref, profile_name = WORKFLOW_CHOICES[choice]

    if not shutil.which("opencode"):
        raise ValueError("Sofa planning requires opencode on PATH")
    from .profile import load_profile
    load_profile(name=profile_name)
    local_file(WORKFLOWS, workflow_ref.removeprefix("shared:"))
    operator_file = private/"operator.json"
    previous = read_json(local_file(private, operator_file.name)) if operator_file.exists() else {}
    # The stale check reads only the stored binding and the registry, so it fires before the first
    # prompt: the operator does not answer the whole interview for a binding the rerun cannot carry
    # (the ledger refusal above is hoisted for the same reason).
    _refuse_stale_binding(previous, operator_file)
    declaration = project_models(repo, existing["models"]) if existing and existing.get("models") else {}
    binding = {}
    if choice == "sofa":
        from . import gateway_admin
        machine = gateway_binding()
        bearer = gateway_bearer(machine)
        gateway = prompt("Operator gateway base (LiteLLM /v1) for the implementer, verifier and classifier",
                         machine.get("endpoint") or gateway_admin.DEFAULT_ENDPOINT).rstrip("/")
        inventory = sorted(model_inventory(gateway, headers=bearer))
        if not inventory:
            raise ValueError(f"{gateway}/models returned an empty inventory; start the gateway and rerun init")
        for i, name in enumerate(inventory, 1):
            print(f"  {i}. {name}")
        rates = registry_rates()
        # Checked as each alias is answered, against the same registry the rerun stale check reads:
        # an alias the gateway advertises but the registry omits is refused at its own prompt instead
        # of after the whole interview, and an accepted selection never becomes a refused binding.
        registered = registry_aliases()
        implementer = _chosen(inventory, prompt("Implementer model (plans and implementation)",
                                                _preferred(inventory, DEFAULT_IMPLEMENTER)))
        _refuse_unregistered_member("implementation", implementer, registered)
        verifier = _chosen(inventory, prompt("Verifier model (independent; must differ from the implementer)",
                                             _preferred(inventory, DEFAULT_VERIFIER, exclude=implementer)))
        _refuse_unregistered_member("verification", verifier, registered)
        if verifier == implementer:
            raise ValueError("the verifier must differ from the implementer")
        classifier = _chosen(inventory, prompt("Local classifier model (flat-rate; classification steps only)",
                                               _preferred(inventory, DEFAULT_CLASSIFIER)))
        _refuse_unregistered_member("classification", classifier, registered)
        if implementer not in rates or verifier not in rates:
            raise ValueError("implementer and verifier must be registered OpenRouter aliases from the installed "
                             "gateway catalog")
        declaration = {**declaration, "planner": implementer, "verifier": verifier,
                       "providers": {**declaration.get("providers", {}), "openrouter": [implementer, verifier]}}
        pools = {"implementation": [implementer], "verification": [verifier],
                 "classification": [classifier], "decision": [implementer, verifier]}
        # `pools` is the binding's contract and the only record of which alias fills which role: the old
        # model/verifier_model/classifier_model mirror is not written, so a pool retarget cannot leave a
        # stale alias beside it (c10). A reader derives the alias through `bound_models` instead.
        binding = dict(base=gateway, pools=pools,
                       output=DEFAULT_OUTPUT_TOKENS, verifier_output=DEFAULT_VERIFIER_OUTPUT_TOKENS,
                       input_usd_per_token=rates[implementer][0], output_usd_per_token=rates[implementer][1],
                       verifier_input_usd_per_token=rates[verifier][0],
                       verifier_output_usd_per_token=rates[verifier][1],
                       classifier_input_usd_per_token=0, classifier_output_usd_per_token=0,
                       # Ask the approved routes for structured output where the provider supports it; a route
                       # that refuses the parameter degrades to an unconstrained request (StaticModel.infer), so
                       # enabling it cannot turn into a new failure on a provider without structured outputs.
                       json_mode=True)
        base, model = gateway, implementer
        if bearer:
            binding["gateway_headers"] = bearer
        announced = (f"{implementer} (implementer) and {verifier} (verifier) at {gateway}, and classifications "
                     f"to {classifier}")
    else:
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
        # The local static model server is this branch's inventory authority, so membership is
        # judged once below by the non-strict backstop instead of against the gateway registry here.
        declaration = {**declaration, "planner": model}
        # A single-model deployment has no independent verifier, so `verification` is null and
        # bound_models reports it unbound instead of naming the implementer twice.
        pools = {"implementation": [model], "verification": None,
                 "classification": [model], "decision": [model]}
        binding = dict(base=base, pools=pools, output=DEFAULT_OUTPUT_TOKENS)
        announced = f"{model} at {base}"
    # Pool membership has one authority: the registry the rerun stale check reads. Refusing an alias
    # the gateway advertises but the registry omits here keeps an accepted selection from becoming a
    # refused binding on the next `sofa init` (c10-stale-binding-refused).
    registered = registry_aliases()
    # Strict for the hosted branch, whose pools name gateway aliases the rerun stale check reads;
    # non-strict for the local static branch, whose aliases come from the model server's own
    # inventory (see _refuse_unregistered_member). Both keep the refusal before any write.
    for role in POOL_NAMES:
        members = pools.get(role)
        if members is None:
            continue
        for member in members:
            _refuse_unregistered_member(role, member, registered, strict=choice == "sofa")
    project_models(repo, declaration)
    owner = prompt("Human decision owner", getpass.getuser())
    timing = read_json(local_file(MODELS, "planner-timing.json")).get(model, {})
    previous_model = bound_models(previous)["model"]
    if previous_model is None and isinstance(previous, dict) and isinstance(previous.get("model"), str):
        # A binding written before pools carried the implementer alias in `model`. That value is the alias
        # its own release recorded, not a stale mirror beside pools, so a matching rerun still pre-fills
        # the stored timeout and limits instead of dropping them. The file init writes carries no alias
        # key, so the pools contract is unchanged.
        previous_model = previous["model"]
    carried = previous if (previous.get("base"), previous_model) == (base, model) else {}
    if carried:
        timing = {**timing, **carried}
    timeout = int(prompt("Step timeout in seconds", timing.get("timeout", 300)))
    reserve = int(prompt("Seconds to keep for the final answer instead of research (0 disables reserve)",
                         min(timing.get("final_answer_reserve_seconds", 0), max(0, timeout-1))))
    validate_timing(timeout, reserve)
    soft = limit("Soft budget limit in USD (warn when exceeded)", carried.get("soft_limit_usd", ""))
    hard = limit("Hard budget limit in USD (stop before spend)", carried.get("hard_limit_usd", ""))
    if soft > hard:
        raise ValueError(f"soft budget limit {soft} exceeds hard budget limit {hard}")
    extra = classifier_deployments(declaration)
    pool = {}
    if extra:
        poolgateway = prompt("Local LiteLLM API base for classification slots",
                             "http://127.0.0.1:4000/v1").rstrip("/")
        pool = dict(classifier_gateway=poolgateway, classifier_deployments=extra)
        print(f"Initial classification may also send issue text, metadata and requested committed source/test "
              f"excerpts and Git history (commit messages, author names and emails) through {poolgateway} to "
              f"OpenRouter: {', '.join(extra)}. One issue per model at a time.")
    print(f"On launch, send issue text and evidence from committed source/tests and Git history to {announced} "
          "for intake and planning only. Classification shell commands run offline on a read-only snapshot "
          "with the history reachable from the issue's revision. "
          "No paid routes, code edits or automatic merges.")
    if prompt("Save these settings (yes/no)", "yes").lower() not in ("yes", "y"):
        raise ValueError("setup not approved; no model binding saved")
    if extra:
        inventory = model_inventory(pool["classifier_gateway"], headers=classifier_headers(private))
        if missing := extra.keys() - inventory.keys():
            raise ValueError("classification gateway does not advertise: " + ", ".join(sorted(missing)))
    from diwan import Ledger
    # One answered pair feeds both the ledger pool and the operator binding written below, so a fresh ledger and
    # operator.json cannot disagree about the spending authority the operator approved (project_config.py:399-402
    # carries the prior pair forward on a rerun).
    # The operator's answered pair, named once: `Ledger.create` sizes a fresh pool from these exact amounts and
    # `operator.json` records the same two values, so the ledger and the binding cannot disagree
    # (c1-fresh-init-pool).
    limits = dict(soft_limit_usd=soft, hard_limit_usd=hard)
    if not db.exists():
        if (private/"operator.json").exists():
            raise ValueError("operator binding exists but ledger is missing; restore it before running")
        # Only a fresh ledger is sized here; an existing pool keeps its limits, so a rerun cannot silently raise
        # the spending authority the operator already approved.
        Ledger.create(db, soft, hard)
    elif not (private/"operator.json").exists():
        # Mirror of the hoisted refusal, kept in the ledger block so the pair reads the same way at both ends of
        # init; the message lives in one place so the two refusals cannot drift (project_config.py:524 text).
        _refuse_ledger_without_binding(db)
    cfg = dict(workflow=materialize_workflow(repo, existing["workflow"] if reuse_workflow else workflow_ref),
               skills=existing.get("skills", {}) if isinstance(existing, dict) else {}, models=declaration)
    if isinstance(existing, dict) and "gateway_optimizer" in existing:
        cfg["gateway_optimizer"] = existing["gateway_optimizer"]
    write_json(private/"operator.json", dict(owner=owner, timeout=timeout, source_research="offline-read-only-history",
                                             final_answer_reserve_seconds=reserve, **limits, **binding, **pool))
    write_json(path, cfg)
    return path
