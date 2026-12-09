"""Install the project CLI (Linux). No project data or services are created."""

import argparse
from importlib import metadata
from pathlib import Path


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
    "project_planner.py",
    "promote.py",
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


def install(source, prefix):
    lib = prefix / "libexec/sofa"
    share = prefix / "share/sofa"

    def put(src, dst, mode=0o644, *, lf=False):
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_symlink():
            raise ValueError(f"refusing to overwrite symlink {dst}")
        data = src.read_bytes()
        if lf:
            # The launcher and shell entry points run on Linux; a CRLF shebang breaks them
            # when the source is checked out on Windows.
            data = data.replace(b"\r\n", b"\n")
        dst.write_bytes(data)
        dst.chmod(mode)

    for src, destination in package_files(source):
        put(src, lib / destination)
    # The isolated /usr/bin/python3 launcher does not inherit the installer's venv.
    # Vendor the installed pure-Python reader and its license, not a relocatable virtualenv.
    yaml = metadata.distribution("PyYAML")
    for file in yaml.files or ():
        if ((file.parts[0] == "yaml" and file.suffix == ".py") or
                (file.parts[0].endswith(".dist-info") and ("license" in str(file).lower() or file.name == "METADATA"))):
            put(yaml.locate_file(file), lib/file)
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, default=Path.home() / "devtools")
    install(Path(__file__).resolve().parent, parser.parse_args().prefix.resolve())
