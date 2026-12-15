"""The store commit knobs a project may override: max_files and max_minutes.

`store.commit` is optional in `.sofa/project.json`; a project without it keeps the 100/60 defaults. The bounds
and the type rule live in `sofa.project_config.commit_settings`, the same validator `selection()` applies, so
the store and the selection cannot accept different files (one rule, not two copies that drift).
"""

from pathlib import Path

from .project_config import commit_settings, local_file, read_json


def settings(repo):
    """The store commit knobs for a project: {'max_files': 100, 'max_minutes': 60} unless project.json
    overrides them.

    Reads through `local_file` so a linked or missing project.json is refused the same way every other
    project resource is, and validates with `commit_settings` so a bad value is named (a non-int, a bool,
    an unknown key, an out-of-bounds number) instead of reaching the commit loop.
    """
    path = local_file(Path(repo) / ".sofa", "project.json")
    return commit_settings(read_json(path))
