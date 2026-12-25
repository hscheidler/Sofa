"""Install the project CLI (Linux). No project data or services are created."""

import argparse
import shutil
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


def _revision(source):
    """Return the commit install() is copying, or "unknown" for a plain directory.

    Recording a parent repository's HEAD would name a revision that does not hold
    the copied code, so the checkout's toplevel must be source itself. A missing
    git or a non-repository source records "unknown"; neither fails the install.
    """
    source = Path(source).resolve()
    git = shutil.which("git")
    if git is None:
        return "unknown"

    def probe(*argv):
        # text=True decodes strict: an undecodable path raises UnicodeDecodeError,
        # a ValueError, so it must degrade to "unknown" like any other bad probe
        # instead of aborting an install that already copied part of the prefix.
        try:
            result = subprocess.run([git, "-C", str(source), *argv],
                                    capture_output=True, text=True, check=False)
        except (OSError, ValueError):
            return None
        if result.returncode != 0:
            return None
        return result.stdout.strip() or None

    revision = probe("rev-parse", "HEAD")
    toplevel = probe("rev-parse", "--show-toplevel")
    if revision is None or toplevel is None or Path(toplevel).resolve() != source:
        return "unknown"
    return revision


def install(source, prefix, gateway=False):
    """Write the CLI and its data under prefix.

    The only program under prefix/bin is the sofa launcher: host binaries are
    never symlinked, because the task store is ottoman and the installer has no
    external tool to find.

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
    # Keep the shipped installer importable from an installed libexec too: deploy.install() resolves
    # this top-level module at update time, and an old installed prefix may not have it yet.
    put(Path(__file__).resolve(), lib / "install.py")
    # Static dashboard assets (vendored Chart.js, local CSS and JS) live beside the module so
    # the loopback server serves them without any CDN or release-time network fetch.
    assets = source / "src" / "sofa" / "assets"
    if assets.is_dir():
        for src in sorted(assets.iterdir()):
            if src.is_file() and not src.name.startswith("."):
                put(src, lib / "sofa" / "assets" / src.name)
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
    registry = source / "config" / "models" / "models.yaml"
    if registry.is_file():
        put(registry, share / "config" / "models/models.yaml")
    put(source / "config" / "gateway" / "strata.yaml", share / "config" / "gateway/strata.yaml")
    launcher = source / "src" / "install" / "sofa"
    if not launcher.is_file():
        launcher = Path(__file__).resolve().parent / "sofa"
    put(launcher, prefix / "bin/sofa", 0o755, lf=True)
    if gateway:
        install_gateway(prefix)
    # Written last: a self-deploy compares this marker with the wanted revision
    # and skips the reinstall on a match, so the marker must not exist until every
    # artifact above is on disk; an interrupted install then leaves no marker (or
    # an old one) and the mismatch still forces the repair. write_text also keeps
    # the marker out of the put() layout contract.
    marker = lib / ".revision"
    marker.parent.mkdir(parents=True, exist_ok=True)
    if marker.is_symlink():
        raise ValueError(f"refusing to overwrite symlink {marker}")
    marker.write_text(_revision(source) + "\n", encoding="utf-8")
    marker.chmod(0o644)


def _log(message):
    """Write one diagnostic line to stderr; a skip never aborts the install."""
    print(f"install: {message}", file=sys.stderr)


GATEWAY_REQUIREMENT = "litellm[proxy]>=1.113,<2"


def install_gateway(prefix):
    """Ensure the shared machine-level LiteLLM gateway venv (with the proxy extras) under prefix.

    Every failure path - venv create, the import probe, or the pip install - is logged and
    returns None, so a host without network or with a damaged venv python never aborts the
    otherwise offline install. A probe that times out falls through to the pip repair; one that
    cannot even be executed degrades like a failed venv create. A failed create also removes the
    half-built venv, so a later run recreates it instead of the guard skipping creation forever.
    """
    target = prefix / "lib/sofa/venvs/gateway"
    python, binary = target / "bin/python", target / "bin/litellm"
    if not python.is_file():
        _log(f"creating the LiteLLM gateway venv: {target}")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            venv.EnvBuilder(with_pip=True).create(target)
        except OSError as exc:
            _log(f"gateway venv could not be created ({exc})")
            # Drop the half-built venv, else the guard above skips creation forever.
            shutil.rmtree(target, ignore_errors=True)
            return None
    # Bare `litellm` lacks the proxy extras (websockets, prisma, ...) the server needs. Importing
    # the server module is the definitive check, so an existing partial venv is repaired.
    # The probe imports a large module tree, so it needs a timeout; a failed probe must not abort
    # the install, so the failure falls through to the pip repair below.
    try:
        probe = subprocess.run([str(python), "-c", "import litellm.proxy.proxy_server"],
                               capture_output=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError) as exc:
        if isinstance(exc, subprocess.TimeoutExpired):
            _log(f"gateway probe failed ({exc}); repairing")
            probe = None
        else:
            # Exec-time OSError degrades like a failed venv create: never reroute to a pip
            # repair, never abort the whole install.
            _log(f"gateway probe failed ({exc}); remove {target} and reinstall with --gateway")
            return None
    if probe is not None and probe.returncode == 0:
        _log(f"gateway present: {binary}")
        return target
    _log(f"installing the LiteLLM gateway (needs network): {target}")
    try:
        subprocess.run([str(python), "-m", "pip", "install", "--quiet", GATEWAY_REQUIREMENT],
                       check=True, timeout=1800)
    except (OSError, subprocess.SubprocessError) as exc:
        _log(f"gateway install failed ({exc}); install '{GATEWAY_REQUIREMENT}' in {target} manually")
        return None
    _log(f"installed the LiteLLM gateway: {binary}")
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, default=Path.home() / "devtools")
    parser.add_argument("--gateway", action="store_true",
                        help="also create the shared machine-level LiteLLM gateway venv (needs network)")
    args = parser.parse_args()
    install(SOURCE, args.prefix.resolve(), gateway=args.gateway)
