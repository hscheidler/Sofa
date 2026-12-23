"""Check operator bindings without filling in deployment-specific defaults."""

import json
import math
import os
import re
from urllib.parse import urlsplit

from .profile import positive_int

BINDINGS = {"soft_limit_usd", "hard_limit_usd", "budget_classes", "copilot_variants", "strata_model",
            "gate_timeout", "step_timeout", "stall_timeout", "recent_closed_window",
            "diagnostic_task_limit", "host_limits", "recovery_limits", "layout"}
# Optional keys may be absent from BINDINGS: accepted, never required, validated below.
# design_revision_limit is optional: a deployment that omits it has no cap, and a required binding must
# be referenced by every profile, which the cap is not (it rides on the item, not on the process graph).
OPTIONAL_BINDINGS = {"layout", "project_retention", "design_revision_limit", "pool_parallel_tasks"}
REQUIRED_BINDINGS = BINDINGS - OPTIONAL_BINDINGS


def references(value):
    if isinstance(value, dict):
        for member in value.values():
            yield from references(member)
    elif isinstance(value, list):
        for member in value:
            yield from references(member)
    elif isinstance(value, str) and value.startswith("operator."):
        yield value.removeprefix("operator.")


def resolve(value, settings):
    if isinstance(value, dict):
        return {k: resolve(v, settings) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, settings) for v in value]
    if isinstance(value, str) and value.startswith("operator."):
        return settings[value.removeprefix("operator.")]
    return value


def duration(value):
    match = re.fullmatch(r"([1-9][0-9]*)(s|m|h|d)", str(value))
    return int(match[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match[2]] if match else 0


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def layout(settings):
    value = settings.get("layout") if isinstance(settings, dict) else None
    value = value if isinstance(value, dict) else {}
    devtools = value.get("devtools")
    devtools = devtools if isinstance(devtools, dict) else {}
    return {
        "checkout": value.get("checkout", "/workspaces/b-tree"),
        "devtools": {
            "destination": devtools.get("destination", "/home/vscode/devtools"),
            "volume": devtools.get("volume", "b-tree-devtools"),
        },
        "tools": value.get("tools", "/home/vscode/devtools"),
        "model_base": value.get("model_base", "http://host.docker.internal:8080/v1"),
    }


def blockers(profile, settings, capacity):
    if not isinstance(settings, dict):
        return ["operator bindings must be a mapping"]
    errors = []
    referenced = set(references(profile))
    accepted = BINDINGS | OPTIONAL_BINDINGS
    for key in sorted((referenced - accepted) | (REQUIRED_BINDINGS - referenced)):
        errors.append(f"invalid profile binding: operator.{key}")
    for key in sorted(REQUIRED_BINDINGS - settings.keys()):
        errors.append(f"missing operator.{key}")
    for key in sorted(settings.keys() - accepted):
        errors.append(f"unknown operator.{key}")

    def check(condition, name):
        if not condition:
            errors.append(f"invalid operator.{name}")

    if "layout" in settings:
        values = settings["layout"]
        if not isinstance(values, dict):
            check(False, "layout")
        else:
            for key in ("checkout", "tools"):
                value = values.get(key)
                if not isinstance(value, str) or not value or not os.path.isabs(value):
                    check(False, "layout." + key)
            devtools = values.get("devtools")
            if not isinstance(devtools, dict):
                check(False, "layout.devtools")
            else:
                for key in ("destination", "volume"):
                    value = devtools.get(key)
                    if not isinstance(value, str) or not value:
                        check(False, "layout.devtools." + key)
                    elif key == "destination" and not os.path.isabs(value):
                        check(False, "layout.devtools." + key)
            base = values.get("model_base")
            if not isinstance(base, str) or not base:
                check(False, "layout.model_base")
            else:
                try:
                    uri = urlsplit(base)
                    port = uri.port
                except ValueError:
                    check(False, "layout.model_base")
                else:
                    check(uri.scheme == "http" and uri.hostname in {
                        "host.docker.internal", "127.0.0.1", "localhost", "::1"
                    } and port is not None and uri.path == "/v1" and
                          uri.username is None and uri.password is None and
                          not uri.query and not uri.fragment, "layout.model_base")

    for key in ("soft_limit_usd", "hard_limit_usd"):
        if key in settings:
            check(positive(settings[key]), key)
    soft, hard = (settings.get(k) for k in ("soft_limit_usd", "hard_limit_usd"))
    if positive(soft) and positive(hard):
        check(soft <= hard, "soft_limit_usd > hard_limit_usd")
    for key in ("gate_timeout", "step_timeout", "stall_timeout", "recent_closed_window"):
        if key in settings:
            check(duration(settings[key]), key)
    if "stall_timeout" in settings and "step_timeout" in settings:
        check(duration(settings["stall_timeout"]) <= duration(settings["step_timeout"]),
              "stall_timeout > step_timeout")
    if "diagnostic_task_limit" in settings:
        check(positive_int(settings["diagnostic_task_limit"]), "diagnostic_task_limit")
    if "design_revision_limit" in settings:
        check(positive_int(settings["design_revision_limit"]), "design_revision_limit")
    if "strata_model" in settings:
        check(isinstance(settings["strata_model"], str) and settings["strata_model"].strip(), "strata_model")

    def mapping(key):
        value = settings[key]
        check(isinstance(value, dict), key)
        return value if isinstance(value, dict) else {}

    if "budget_classes" in settings:
        classes = mapping("budget_classes")
        last = (0, 0)
        names = ("minimal", "standard", "generous")
        check(set(classes) == set(names), "budget_classes: expected minimal, standard, generous")
        for name in names:
            row = classes.get(name)
            if not isinstance(row, dict):
                check(False, "budget_classes." + name)
                continue
            tokens, usd = row.get("tokens"), row.get("usd")
            good = positive_int(tokens) and positive(usd)
            check(good and tokens >= last[0] and usd >= last[1], "budget_classes." + name)
            if good:
                last = (tokens, usd)
    if "copilot_variants" in settings:
        tiers = mapping("copilot_variants")
        identities = set()
        check(set(tiers) == {"cheap", "medium", "expensive"}, "copilot_variants tiers")
        for tier, rows in tiers.items():
            if not isinstance(rows, list) or len(rows) != 2:
                check(False, f"copilot_variants.{tier}: expected two variants")
                continue
            for i, row in enumerate(rows):
                name = f"copilot_variants.{tier}[{i}]"
                if not isinstance(row, dict):
                    check(False, name)
                    continue
                for key in ("input_usd_per_token", "output_usd_per_token"):
                    check(positive(row.get(key)), f"{name}.{key}")
                check(positive_int(row.get("max_output_tokens")), name + ".max_output_tokens")
                check(row.get("provider") == "copilot" and all(
                    isinstance(row.get(k), str) and row[k].strip() for k in ("model", "version")
                ) and isinstance(row.get("options"), dict), name + " identity")
                identity = json.dumps([row.get(k) for k in ("provider", "model", "version", "options")],
                                      sort_keys=True, allow_nan=False)
                check(identity not in identities, name + " duplicate identity")
                identities.add(identity)
    if "host_limits" in settings:
        limits = mapping("host_limits")
        cpu = limits.get("cpu")
        check(positive(cpu) and cpu <= capacity["cpu"], "host_limits.cpu")
        for resource, allocation, reserve in (
            ("memory", "memory_bytes", "min_free_memory_bytes"),
            ("disk", "workspace_bytes", "min_free_disk_bytes"),
        ):
            a, r = limits.get(allocation), limits.get(reserve)
            check(positive_int(a) and positive_int(r) and a + r <= capacity[resource],
                  f"host_limits.{allocation} + {reserve} exceeds or lacks available {resource}")
    if "recovery_limits" in settings:
        recovery = mapping("recovery_limits")
        for key in ("log_bytes", "artifact_bytes", "backup_bytes"):
            check(positive_int(recovery.get(key)), "recovery_limits." + key)
        for key in ("log_retention", "artifact_retention", "backup_interval", "backup_window", "restore_target"):
            check(duration(recovery.get(key)), "recovery_limits." + key)
        check(duration(recovery.get("backup_window")) >= duration(recovery.get("backup_interval")),
              "recovery_limits.backup_window < backup_interval")
        uri = urlsplit(str(recovery.get("backup_destination", "")))
        check(uri.scheme in {"s3", "https", "ssh"} and uri.hostname and
              uri.username is None and uri.password is None and not uri.query and
              uri.hostname not in {"localhost", "127.0.0.1", "::1"},
              "recovery_limits.backup_destination: expected off-instance URI")
    if "pool_parallel_tasks" in settings:
        tasks = mapping("pool_parallel_tasks")
        for name, value in tasks.items():
            check(isinstance(name, str) and bool(name) and positive_int(value),
                  "pool_parallel_tasks." + str(name))
    if "project_retention" in settings:
        retention = settings["project_retention"]
        if retention is not None:
            if not isinstance(retention, dict):
                check(False, "project_retention")
            else:
                # Settings keys may be non-strings: sort and match via str() so preflight reports a blocker instead of raising.
                for key in sorted(set(retention) - {"enabled", "keep_count", "max_age"}, key=str):
                    check(False, "project_retention." + str(key))
                enabled = retention.get("enabled")
                keep_count = retention.get("keep_count")
                max_age = retention.get("max_age")
                if enabled is not None and type(enabled) is not bool:
                    check(False, "project_retention.enabled")
                if keep_count is not None and not positive_int(keep_count):
                    check(False, "project_retention.keep_count")
                if max_age is not None and not duration(max_age):
                    check(False, "project_retention.max_age")
                if (enabled is False or enabled is None) and (keep_count is not None or max_age is not None):
                    check(False, "project_retention: disabled retention must not set keep_count or max_age")
    return errors
