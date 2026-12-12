"""Install the project CLI (Linux). No project data or services are created."""

import argparse
import os
import subprocess
import sys
import venv
from importlib import metadata
from pathlib import Path

try:
    # PyYAML is vendored at install time; a missing reader must fail closed inside install(),
    # not at import time, so install() can name PyYAML in its ValueError.
    import yaml
except ImportError:
    yaml = None


# This file lives at src/install/install.py, so the repository root is two levels up.
SOURCE = Path(__file__).resolve().parents[2]
PACKAGES = ("sofa", "ottoman", "diwan")

CONFIG_NAMES = {"process.mvp.yaml", "process.sofa.yaml", "estimate-bands.yaml", "priority.yaml",
                "risk.yaml", "severity.yaml"}
SKILL_GROUPS = ("process", "review", "smell")


def package_files(source=SOURCE):
    """Every module of every package under src/, as (source, destination) pairs.

    Destination is relative to src/ (for example ``sofa/controller.py``), so the installed
    lib keeps one directory per package. rglob installs any module, so a new file cannot be
    forgotten by a maintained list.
    """
    source = Path(source)
    files = []
    for package in PACKAGES:
        package_dir = source / "src" / package
        if not (package_dir / "__init__.py").is_file():
            raise ValueError(f"missing package: {package_dir}")
        for path in sorted(package_dir.rglob("*.py")):
            files.append((path, path.relative_to(source / "src")))
    return files


def install(source, prefix, home=None, gateway=False):
    """Write the CLI and its data under prefix, then link bd and dolt.

    home is the directory whose .sofa/tools tree supplies bd and dolt, so a
    caller can keep the run independent of host state; it defaults to the
    invoking user's home directory.

    gateway also creates the shared machine-level LiteLLM gateway venv; it
    needs network access, so it is opt-in and the default install stays offline.
    """
    source = Path(source)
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
    for src in (source / "config" / "process").glob("*.yaml"):
        if src.name in CONFIG_NAMES:
            put(src, share / "config" / "process" / src.name)
    for group in SKILL_GROUPS:
        for src in (source / "config" / "skills" / group).glob("*/SKILL.md"):
            put(src, share / "config" / "skills" / group / src.parent.name / "SKILL.md")
    for name in ("hand-over", "retrospective"):
        put(source / "config" / "blurbs" / (name + ".md"),
            share / "config" / "blurbs" / (name + ".md"))
    for src in (source / "config" / "workflows").glob("*.json"):
        put(src, share / "config" / "workflows" / src.name)
    put(source / "config" / "models" / "static.json", share / "config" / "models/static.json")
    put(source / "config" / "models" / "planner-timing.json",
        share / "config" / "models/planner-timing.json")
    put(source / "config" / "gateway" / "strata.yaml", share / "config" / "gateway/strata.yaml")
    put(Path(__file__).resolve().parent / "sofa", prefix / "bin/sofa", 0o755, lf=True)
    link_tools(prefix, home)
    if gateway:
        install_gateway(prefix)


def _note(message):
    """Write one diagnostic line to stderr; a skip never aborts the install."""
    print(f"install: {message}", file=sys.stderr)


def _version_key(version):
    """Return a sortable key for a version directory name such as 1.10.0."""
    key = []
    for part in version.split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        key.append(int(digits) if digits else -1)
    return key


def link_tools(prefix, home=None):
    """Link the newest bd and dolt from <home>/.sofa/tools into <prefix>/bin."""
    try:
        base = Path(home).expanduser() if home is not None else Path.home()
        root = (base.resolve() if home is not None else base) / ".sofa" / "tools"
    except (OSError, RuntimeError) as exc:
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
                pass
        elif link.exists():
            _note(f"skipping {link}: exists and is not a symlink")
            continue
        try:
            bin_dir.mkdir(parents=True, exist_ok=True)
            staged = link.with_name(f".{link.name}.new")
            if staged.is_symlink() or staged.exists():
                staged.unlink()
            staged.symlink_to(target)
            os.replace(staged, link)
        except OSError as exc:
            _note(f"skipping {link}: link could not be written ({exc})")


GATEWAY_REQUIREMENT = "litellm[proxy]>=1.113,<2"


def install_gateway(prefix):
    """Ensure the shared machine-level LiteLLM gateway venv (with the proxy extras) under prefix."""
    target = prefix / "lib/sofa/venvs/gateway"
    python, binary = target / "bin/python", target / "bin/litellm"
    if not python.is_file():
        _note(f"creating the LiteLLM gateway venv: {target}")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            venv.EnvBuilder(with_pip=True).create(target)
        except OSError as exc:
            _note(f"gateway venv could not be created ({exc})")
            return None
    # Bare `litellm` lacks the proxy extras (websockets, prisma, ...) the server needs. Importing
    # the server module is the definitive check, so an existing partial venv is repaired.
    if subprocess.run([str(python), "-c", "import litellm.proxy.proxy_server"],
                      capture_output=True).returncode == 0:
        _note(f"gateway present: {binary}")
        return target
    _note(f"installing the LiteLLM gateway (needs network): {target}")
    try:
        subprocess.run([str(python), "-m", "pip", "install", "--quiet", GATEWAY_REQUIREMENT],
                       check=True, timeout=1800)
    except (OSError, subprocess.SubprocessError) as exc:
        _note(f"gateway install failed ({exc}); install '{GATEWAY_REQUIREMENT}' in {target} manually")
        return None
    _note(f"installed the LiteLLM gateway: {binary}")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, default=Path.home() / "devtools")
    parser.add_argument("--gateway", action="store_true",
                        help="also create the shared machine-level LiteLLM gateway venv (needs network)")
    args = parser.parse_args()
    install(SOURCE, args.prefix.resolve(), gateway=args.gateway)
