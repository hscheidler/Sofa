"""Install the project CLI (Linux). No project data or services are created."""

import argparse
import os
import sys
from importlib import metadata
from pathlib import Path

try:
    # PyYAML is vendored at install time; a missing reader must fail closed inside install(),
    # not at import time, so install() can name PyYAML in its ValueError.
    import yaml
except ImportError:
    yaml = None


SOFA_MODULES = (
    "__init__.py",
    "activity.py",
    "backup.py",
    "baseline.py",
    "beads.py",
    "candidate_checks.py",
    "checks.py",
    "chufu.py",
    "controller.py",
    "decisions.py",
    "delivery.py",
    "experiment.py",
    "experiment_report.py",
    "failure.py",
    "gateway.py",
    "implement.py",
    "intake.py",
    "ledger.py",
    "opencode.py",
    "operator.py",
    "planning.py",
    "preflight.py",
    "preview.py",
    "profile.py",
    "project.py",
    "project_config.py",
    "project_gc.py",
    "project_planner.py",
    "promote.py",
    "reaper.py",
    "recovery.py",
    "report.py",
    "research.py",
    "runner.py",
    "sandbox.py",
)


def package_files(source):
    """Return source and destination paths for every declared sofa module."""
    source = Path(source)
    sofa = source / "sofa"
    destinations = [Path("sofa") / name for name in SOFA_MODULES]
    declared = set(destinations)
    declared_flat = {name for name in SOFA_MODULES if Path(name).parent == Path(".")}
    actual = {path.relative_to(source) for path in sofa.rglob("*.py")}
    actual_flat = {path.name for path in sofa.glob("*.py")}

    extra = actual - declared
    missing = declared - actual
    extra.update(Path("sofa") / name for name in actual_flat - declared_flat)
    missing.update(Path("sofa") / name for name in declared_flat - actual_flat)

    if extra or missing:
        problems = [f"undeclared sofa module: {path}" for path in sorted(extra, key=str)]
        problems += [f"declared sofa module missing: {path}" for path in sorted(missing, key=str)]
        raise ValueError("; ".join(problems))

    return [(source / destination, destination) for destination in destinations]


def install(source, prefix, home=None):
    """Write the CLI and its data under prefix, then link bd and dolt.

    home is the directory whose .sofa/tools tree supplies bd and dolt, so a
    caller can keep the run independent of host state; it defaults to the
    invoking user's home directory.
    """
    lib = prefix / "libexec/sofa"
    share = prefix / "share/sofa"

    def put(src, dst, mode=0o644, *, lf=False):
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_symlink():
            raise ValueError(f"refusing to overwrite symlink {dst}")
        data = src.read_bytes()
        if lf:
            # The launcher and shell entry points run on Linux; a CRLF shebang breaks them
            # when the source is checked out on Windows. tests/test_install.py pins this
            # normalisation (mode 0755, LF line endings, sys.path.insert).
            data = data.replace(b"\r\n", b"\n")
        dst.write_bytes(data)
        dst.chmod(mode)

    for src, destination in package_files(source):
        put(src, lib / destination)
    # The isolated /usr/bin/python3 launcher does not inherit the installer's venv.
    # Vendor the installed pure-Python reader and its license, not a relocatable virtualenv.
    yaml_files = []
    yaml_metadata_files = []
    try:
        dist = metadata.distribution("PyYAML")
    except metadata.PackageNotFoundError:
        dist = None
    if dist is not None and dist.files is not None:
        for file in dist.files:
            if file.parts[0] == "yaml" and file.suffix == ".py":
                yaml_files.append((Path(dist.locate_file(file)), lib / file))
            elif (file.parts[0].endswith(".dist-info") and
                    ("license" in str(file).lower() or file.name == "METADATA")):
                yaml_metadata_files.append((Path(dist.locate_file(file)), lib / file))
    if not yaml_files:
        yaml_file = getattr(yaml, "__file__", None) if yaml is not None else None
        if yaml_file is not None:
            source_yaml = Path(yaml_file).parent
            yaml_files = [
                (path, lib / "yaml" / path.name)
                for path in sorted(source_yaml.glob("*.py"))
            ]
    if not yaml_files:
        raise ValueError("PyYAML is not available: no yaml/*.py files to vendor")
    for src, destination in yaml_files:
        put(src, destination)
    for src, destination in yaml_metadata_files:
        put(src, destination)
    for src in (source / "Project Configuration").glob("*.yaml"):
        if src.name in {"process.mvp.yaml", "process.sofa.yaml", "estimate-bands.yaml", "priority.yaml",
                        "risk.yaml", "severity.yaml"}:
            put(src, share / "config" / src.name)
    for group in ("Process Skill Drafts", "Review Skill Drafts", "Smell Mapping Skill Drafts"):
        for src in (source / group).glob("*/SKILL.md"):
            put(src, share / "skills" / src.parent.name / "SKILL.md")
    for name in ("hand-over", "retrospective"):
        put(source / "Common Activity Blurbs" / (name + ".md"), share / "activities" / (name + ".md"))
    for src in (source / "examples").glob("*.json"):
        put(src, share / "workflows" / src.name)
    put(source / "defaults/static.json", share / "models/static.json")
    put(source / "defaults/planner-timing.json", share / "models/planner-timing.json")
    put(source / "gateway/strata.yaml", share / "gateway/strata.yaml")
    put(source / "bin/sofa", prefix / "bin/sofa", 0o755, lf=True)
    link_tools(prefix, home)


def _note(message):
    """Write one diagnostic line to stderr; a skip never aborts the install."""
    print(f"install: {message}", file=sys.stderr)


def _version_key(version):
    """Return a sortable key for a version directory name such as 1.10.0.

    A part with no digits keys as -1 and sorts below any numeric version, and
    digits within a part are stripped and concatenated ("0-rc1" keys as 1).
    """
    key = []
    for part in version.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        key.append(int(digits) if digits else -1)
    return key


def link_tools(prefix, home=None):
    """Link the newest bd and dolt from <home>/.sofa/tools into <prefix>/bin.

    Only bd and dolt are linked. A tool that is not installed is skipped, a
    regular file already at the link path is left alone, any other existing
    entry at the link path (such as a directory) is left alone as well, and a
    symlink that points at another version is repointed at the newest one.
    """
    try:
        base = Path(home).expanduser() if home is not None else Path.home()
        # An explicit home is made absolute: symlink_to stores its target
        # verbatim, so a relative home would write a relative target that
        # resolves against <prefix>/bin instead of the caller's CWD.
        root = (base.resolve() if home is not None else base) / ".sofa" / "tools"
    except (OSError, RuntimeError) as exc:
        # No resolvable home directory means no tool tree to link from; the
        # core install must still complete. This keeps install() independent
        # of host HOME state (the C8 regression sensor calls install() without
        # a patched HOME).
        _note(f"skipping bd/dolt links: no usable tool root ({exc})")
        return
    bin_dir = prefix / "bin"
    for name in ("bd", "dolt"):
        installed = root / name
        try:
            if not installed.is_dir():
                continue
            candidates = [d for d in installed.iterdir() if (d / name).is_file()]
        except OSError as exc:
            # An unreadable tool tree is treated like an absent tool: skip it
            # instead of aborting an install whose core outputs are written.
            _note(f"skipping {name}: tool tree unreadable ({exc})")
            continue
        if not candidates:
            continue
        newest = max(candidates, key=lambda d: (_version_key(d.name), d.name))
        target = newest / name
        link = bin_dir / name
        if link.is_symlink():
            try:
                if link.resolve() == target.resolve():
                    continue
            except (OSError, RuntimeError):
                # A looping or dangling symlink cannot be resolved to compare:
                # Path.resolve() raises OSError on a realpath implementation
                # and RuntimeError on the older pathlib one. Either way the
                # entry names the wrong version, so fall through and repoint
                # it below, exactly as C4 repoints a stale link. install()
                # must not abort after its core outputs are written, and the
                # repair must not depend on re-running install().
                pass
        elif link.exists():
            # A directory or other non-regular entry owns the name; leave it
            # and say so, so an unlinked tool is never a silent exit 0.
            _note(f"skipping {link}: exists and is not a symlink")
            continue
        try:
            bin_dir.mkdir(parents=True, exist_ok=True)
            staged = link.with_name(f".{link.name}.new")
            if staged.is_symlink() or staged.exists():
                staged.unlink()
            staged.symlink_to(target)
            # Replace atomically: a concurrent install or a crash mid-swap
            # leaves either the old link or the new one, never neither, and
            # the staged name carries the change so os.replace cannot miss.
            os.replace(staged, link)
        except OSError as exc:
            # Re-running install() repairs this, exactly as C6 repairs an
            # absent tool; the core outputs are already written.
            _note(f"skipping {link}: link could not be written ({exc})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, default=Path.home() / "devtools")
    install(Path(__file__).resolve().parent, parser.parse_args().prefix.resolve())
