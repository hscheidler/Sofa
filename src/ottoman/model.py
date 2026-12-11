"""Record semantics shared by every adapter."""

import json
from copy import deepcopy


class IssueError(ValueError):
    """A refused issue-store operation."""


def _identity(value):
    return json.dumps(value, sort_keys=True, default=str)


def merge_metadata(old, patch):
    """JSON-merge `patch` into `old`.

    Objects merge recursively; arrays **union** (append semantics, de-duplicated), so a
    running list such as ``step_runs`` accumulates instead of being clobbered; scalars
    overwrite; ``None`` removes a key. This is the one place that decides whether an edit
    is an append or an update.
    """
    if not isinstance(patch, dict):
        return deepcopy(patch)
    base = deepcopy(old) if isinstance(old, dict) else {}
    for key, value in patch.items():
        if value is None:
            base.pop(key, None)
        elif isinstance(value, dict):
            base[key] = merge_metadata(base.get(key), value)
        elif isinstance(value, list):
            current = base.get(key)
            current = current if isinstance(current, list) else []
            seen = {_identity(item) for item in current}
            for item in value:
                if _identity(item) not in seen:
                    current.append(deepcopy(item))
                    seen.add(_identity(item))
            base[key] = current
        else:
            base[key] = deepcopy(value)
    return base
