"""Record semantics shared by every adapter."""

from copy import deepcopy


class IssueError(ValueError):
    """A refused issue-store operation."""


def merge_metadata(old, patch):
    """JSON-merge `patch` into `old` (RFC 7386 semantics).

    Objects merge recursively; arrays **replace**; scalars overwrite; ``None`` removes a key. Every workflow
    writer builds the whole array it wants (a rebuilt guard set, a new inventory, ``step_runs`` appended in
    Python) and hands back the full metadata object, so a shrinking array must take effect. Unioning arrays
    silently re-added dropped entries (a deduped guard set grew back), which is why arrays replace.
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
            # RFC 7386: arrays replace. The workflow appends in Python and writes the full list, so a
            # shrinking list takes effect; unioning re-added dropped entries.
            base[key] = deepcopy(value)
        else:
            base[key] = deepcopy(value)
    return base
