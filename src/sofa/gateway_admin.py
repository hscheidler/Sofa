"""The machine-level LiteLLM gateway: one shared endpoint per machine.

The gateway is operator-owned and machine-scoped — one process, one OpenRouter key, one spend
database — shared by every Sofa instance on the host. `sofa gateway` materializes its config
from the installed catalog (idempotent, content-addressed) and starts it; `sofa init` never
writes it, so two projects cannot clobber each other's gateway.

State lives under ``$SOFA_GATEWAY_HOME`` (default ``$XDG_STATE_HOME/sofa/gateway``); point it at
a host-shared path when more than one container must reach the same gateway.
"""

import json
import os
import secrets
import shutil
import subprocess
import time
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from diwan import Refused
from .gateway import local_json
from .profile import INSTALLED, ROOT, load_yaml
from .project_config import SHARED, local_file

DEFAULT_ENDPOINT = "http://127.0.0.1:4123/v1"
DEFAULT_LOCAL_BASE = "http://localhost:8080/v1"


def gateway_home():
    base = os.environ.get("SOFA_GATEWAY_HOME")
    if not base:
        base = Path(os.environ.get("XDG_STATE_HOME", Path.home()/".local/state")) / "sofa" / "gateway"
    return Path(base).expanduser()


def installed_catalog():
    """The operator's installed LiteLLM catalog (the shared, read-only model registry)."""
    return load_yaml(local_file(SHARED/"config"/"gateway", "strata.yaml").read_text())


def endpoint_parts(endpoint):
    u = urlsplit(endpoint)
    if u.scheme != "http" or not u.hostname or not u.port or u.path.rstrip("/") != "/v1" or u.query or u.fragment:
        raise ValueError(f"gateway endpoint must be an http://host:port/v1 URL: {endpoint}")
    return u.hostname, u.port


def build_config(binding):
    """The LiteLLM config: the installed catalog with every local route rebased onto `local_base`."""
    catalog = installed_catalog()
    local_base = binding.get("local_base") or DEFAULT_LOCAL_BASE
    model_list = []
    for row in catalog["model_list"]:
        row = deepcopy(row)
        if row["litellm_params"]["model"].startswith("openai/"):
            row["litellm_params"]["api_base"] = local_base
        model_list.append(row)
    return {"model_list": model_list,
            # A master key is mandatory: LiteLLM refuses to start without one (every request would be
            # unauthenticated). It is read from the environment so the key never lands in the config file.
            "general_settings": {"master_key": "os.environ/SOFA_GATEWAY_KEY"},
            "router_settings": catalog.get("router_settings", {"num_retries": 0, "fallbacks": []}),
            "litellm_settings": catalog.get("litellm_settings", {"num_retries": 0, "cache": False})}


def config_text(config):
    return yaml.safe_dump(config, sort_keys=False, default_flow_style=False)


def write_config(path, config, *, force=False):
    """Write the config idempotently; refuse to change it under a running gateway otherwise."""
    path = Path(path)
    data = config_text(config)
    if path.exists():
        if path.read_text(encoding="utf-8") == data:
            return False
        if not force:
            raise Refused(f"gateway config changed at {path}; stop the gateway or pass --force")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".new")
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)
    return True


def read_env_file(path):
    """The gateway's secrets from an operator-owned env file (mode 600), including OPENROUTER_API_KEY."""
    path = Path(path).expanduser()
    if not path.is_file():
        raise Refused(f"gateway env file not found: {path}")
    info = path.stat()
    if os.name != "nt" and (info.st_mode & 0o077 or info.st_uid != os.getuid()):
        raise Refused(f"gateway env file must be a private regular file you own (mode 600): {path}")
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        if not sep or not name.strip():
            raise Refused(f"malformed line in {path}: {line!r}")
        env[name.strip()] = value.strip()
    if not env.get("OPENROUTER_API_KEY"):
        raise Refused(f"gateway env file must set OPENROUTER_API_KEY: {path}")
    return env


def binding_path():
    return gateway_home()/"binding.json"


def load_binding():
    path = binding_path()
    if not path.is_file():
        raise Refused(f"no gateway binding at {path}; run sofa gateway up --endpoint URL --env-file PATH once")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("endpoint"), str) or not isinstance(data.get("env_file"), str):
        raise Refused(f"gateway binding must carry endpoint and env_file: {path}")
    endpoint_parts(data["endpoint"])
    return data


def save_binding(binding):
    path = binding_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".new")
    tmp.write_text(json.dumps(binding, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    if os.name != "nt":
        os.chmod(path, 0o600)  # the binding carries the gateway master key
    return path


def resolve_litellm():
    if explicit := os.environ.get("SOFA_LITELLM"):
        return explicit
    if INSTALLED:
        candidate = ROOT.parents[1] / "lib" / "sofa" / "venvs" / "gateway" / "bin" / "litellm"
        if candidate.is_file():
            return str(candidate)
    return shutil.which("litellm") or "litellm"


def auth_headers(binding):
    key = binding.get("master_key")
    return {"Authorization": "Bearer " + key} if key else {}


def probe(endpoint, *, headers=None, timeout=5):
    """The served model ids when a gateway answers at `endpoint`, else None."""
    try:
        data, _ = local_json(endpoint.rstrip("/") + "/models", headers or {}, None, timeout)
    except OSError:
        return None
    rows = data.get("data") if isinstance(data, dict) else None
    return sorted(r["id"] for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)) if rows else []


def status(binding):
    models = probe(binding["endpoint"], headers=auth_headers(binding))
    return {"endpoint": binding["endpoint"], "state": "running" if models is not None else "stopped", "models": models}


def _pid_path():
    return gateway_home()/"litellm.pid"


def up(binding, *, force=False, wait=60):
    binding = dict(binding)
    if not binding.get("master_key"):
        binding["master_key"] = "sk-" + secrets.token_hex(32)
        save_binding(binding)
    headers = auth_headers(binding)
    env = {**read_env_file(binding["env_file"]), "SOFA_GATEWAY_KEY": binding["master_key"]}
    config_path = gateway_home()/"litellm.yaml"
    running = probe(binding["endpoint"], headers=headers) is not None
    # Rewriting a stopped gateway's config is safe; changing a running one is not (it keeps the old config).
    changed = write_config(config_path, build_config(binding), force=force or not running)
    if running:
        return {"endpoint": binding["endpoint"], "state": "running", "reused": True,
                "config": str(config_path), "config_changed": changed}
    host, port = endpoint_parts(binding["endpoint"])
    gateway_home().mkdir(mode=0o700, parents=True, exist_ok=True)
    log = (gateway_home()/"litellm.log").open("ab")
    proc = subprocess.Popen([resolve_litellm(), "--config", str(config_path), "--host", host, "--port", str(port)],
                            env={**os.environ, **env}, stdout=log, stderr=log, start_new_session=True,
                            cwd=str(gateway_home()))
    _pid_path().write_text(str(proc.pid))
    until = time.monotonic() + wait
    while time.monotonic() < until:
        if probe(binding["endpoint"], headers=headers) is not None:
            return {"endpoint": binding["endpoint"], "state": "running", "reused": False, "pid": proc.pid,
                    "config": str(config_path), "config_changed": changed}
        if proc.poll() is not None:
            raise Refused(f"gateway exited with {proc.returncode}; see {gateway_home()/'litellm.log'}")
        time.sleep(1)
    raise Refused(f"gateway did not answer at {binding['endpoint']} within {wait}s; see {gateway_home()/'litellm.log'}")


def down(binding):
    pid_file = _pid_path()
    if not pid_file.is_file():
        return {"endpoint": binding["endpoint"], "state": "stopped"}
    pid = int(pid_file.read_text().strip())
    try:
        os.kill(pid, 15)
    except ProcessLookupError:
        pass
    pid_file.unlink(missing_ok=True)
    return {"endpoint": binding["endpoint"], "state": "stopped"}
