"""Install the project CLI (Linux). No project data or services are created."""

import argparse
from importlib import metadata
from pathlib import Path
from shutil import copyfile


def install(source, prefix):
    lib = prefix / "libexec/sofa"
    share = prefix / "share/sofa"

    def put(src, dst, mode=0o644):
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_symlink():
            raise ValueError(f"refusing to overwrite symlink {dst}")
        copyfile(src, dst)
        dst.chmod(mode)

    for src in (source / "sofa").glob("*.py"):
        put(src, lib / "sofa" / src.name)
    # The isolated /usr/bin/python3 launcher does not inherit the installer's venv.
    # Vendor the installed pure-Python reader and its license, not a relocatable virtualenv.
    yaml = metadata.distribution("PyYAML")
    for file in yaml.files or ():
        if ((file.parts[0] == "yaml" and file.suffix == ".py") or
                (file.parts[0].endswith(".dist-info") and ("license" in str(file).lower() or file.name == "METADATA"))):
            put(yaml.locate_file(file), lib/file)
    for src in (source / "Project Configuration").glob("*.yaml"):
        if src.name in {"process.mvp.yaml", "estimate-bands.yaml", "priority.yaml", "risk.yaml", "severity.yaml"}:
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
    put(source / "bin/sofa", prefix / "bin/sofa", 0o755)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, default=Path.home() / "devtools")
    install(Path(__file__).resolve().parent, parser.parse_args().prefix.resolve())
