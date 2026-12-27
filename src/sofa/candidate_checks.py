"""Revision-bound Chufu checks. Run inside the Linux devcontainer, never in the developer checkout."""

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from .baseline import ANSI, APPLICATION, CHECKS, CRC_CASE, CRC_PATH, allowed_crc_skip, evidence, save
from .git_guard import forbid_destructive_git
from .planning import need


REF = "refs/sofa/experiment"
COMMANDS = (CHECKS[0], APPLICATION, CHECKS[1])
SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")


def git(directory, *args, data=None):
    forbid_destructive_git(args)
    from contextlib import nullcontext
    from .git_guard import worktree_admin_lock
    guard = worktree_admin_lock(directory) if args and str(args[0]) == "worktree" else nullcontext()
    with guard:
        return subprocess.check_output(["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false",
                                        "-C", directory, *args], input=data).decode().rstrip("\n")


def initialize(state, checkout, base):
    state, checkout = Path(state).resolve(), Path(checkout).resolve(strict=True)
    need(SHA.fullmatch(base) and not state.is_relative_to(checkout) and not checkout.is_relative_to(state),
         "expected separate new experiment directory and full commit SHA")
    state.mkdir(mode=0o700, exist_ok=False)
    repo = state / "repo.git"
    object_format = "sha256" if len(base) == 64 else "sha1"
    git(state, "init", "--quiet", "--bare", f"--object-format={object_format}", str(repo))
    git(repo, "fetch", "--quiet", "--no-tags", str(checkout), f"{base}:{REF}")
    need(git(repo, "rev-parse", REF + "^{commit}") == base, "experiment base mismatch")
    (state / "origin.json").write_text(json.dumps({"ref": REF, "base": base}))
    return repo


def workspace(state, item):
    tree = state / ("task-" + hashlib.sha256(item.encode()).hexdigest()[:32])
    repo = state / "repo.git"
    if not tree.exists():
        git(repo, "worktree", "add", "--quiet", "--detach", str(tree), REF)
    need(git(tree, "rev-parse", "--path-format=absolute", "--git-common-dir") == str(repo)
         and not git(tree, "branch", "--show-current"), "not an experiment-owned detached workspace")
    return tree


def clean(tree, revision):
    need(SHA.fullmatch(revision) and git(tree, "rev-parse", "HEAD") == revision
         and not git(tree, "status", "--porcelain", "--untracked-files=all", "--ignored"),
         "candidate revision or workspace changed")


def offline_catch(state, source):
    """Import only the object for Chufu's pinned public FetchContent dependency, not build outputs."""
    dep = state / "catch.git"
    sha = "317ac1ed4c0bb6e6b91eafc817e05c488feffcb3"
    git(state, "init", "--quiet", "--bare", str(dep))
    git(dep, "fetch", "--quiet", "--update-shallow", "--no-tags", str(source), f"{sha}:refs/tags/v3.16.0")
    need(git(dep, "rev-parse", "refs/tags/v3.16.0^{commit}") == sha, "offline Catch2 tag not installed")
    git(dep, "update-ref", "refs/heads/pinned", sha)
    git(dep, "symbolic-ref", "HEAD", "refs/heads/pinned")


# Mount only disposable outputs over the clean tree. Drop namespace capabilities before executing
# any candidate code. No host HOME, inherited credentials, network, or writable runner evidence.
ISOLATE = r"""
set -eu
tree=$1; out=$2; repo=$3; shift 3
mount --make-rprivate /
mount --bind "$out/build" "$tree/build"
mount --bind "$out/build.log" "$tree/build.log"
if [ -d "$out/include" ]; then
  mount --bind "$out/include" "$tree/include"
  while IFS= read -r -d '' path; do
    mount --bind "$path" "$path"; mount -o remount,bind,ro "$path"
  done < <(find "$tree/include" -mindepth 1 -maxdepth 1 ! -name 'Chufu_Database*_version_string.h' -print0)
fi
mount -t tmpfs tmpfs /tmp
mount -t devpts devpts /dev/pts -o newinstance,ptmxmode=0666,mode=0620
mount --bind /dev/pts/ptmx /dev/ptmx
mkdir /tmp/home
ro=execute,read-dir,read-file
rw=$ro,write-file,remove-dir,remove-file,make-dir,make-reg,make-sock,make-fifo,make-sym,refer,truncate
rules=(--landlock-access "fs:$rw,make-char,make-block")
rule() { rules+=(--landlock-rule "path-beneath:$1:$2"); }
for dir in /usr /etc/alternatives /etc/ssl/certs /proc "$tree" "$repo"; do rule "$ro" "$dir"; done
for file in /etc/ld.so.cache /etc/passwd /etc/group /etc/localtime /dev/urandom /dev/random; do
  [ ! -e "$file" ] || rule read-file "$file"
done
for file in /dev/null /dev/zero /dev/tty /dev/ptmx; do rule read-file,write-file "$file"; done
rule "$ro,write-file" /dev/pts
rule "$rw" /tmp; rule "$rw" "$tree/build"; rule read-file,write-file,truncate "$tree/build.log"
[ ! -d "$out/include" ] || rule "$rw" "$tree/include"
for dir in bin lib lib64 include libexec share src/imgui x86_64-pc-linux-gnu; do
  path=/home/vscode/devtools/$dir; [ ! -d "$path" ] || rule "$ro" "$path"
done
if [ -d "${repo%/*}/catch.git" ]; then rule "$ro" "${repo%/*}/catch.git"; fi
exec setpriv --no-new-privs --bounding-set=-all --inh-caps=-all --ambient-caps=-all "${rules[@]}" "$@"
"""


def run_checks(tree, revision, phase, *, timeout, allow_crc_skip=False, confirm_failure=None):
    from .recovery import current_operation
    options = dict(timeout=timeout, allow_crc_skip=allow_crc_skip, confirm_failure=confirm_failure)
    if op := current_operation.get():
        return op.check(tree, revision, phase, options)
    return _run_checks(tree, revision, phase, **options)


def _run_checks(tree, revision, phase, *, timeout, allow_crc_skip, confirm_failure, out=None, lock_fd=None):
    need(phase in ("check-build", "merge") and type(timeout) is int and timeout > 0, "invalid check or deadline")
    tree = tree.resolve(strict=True)
    repo = tree.parent / "repo.git"
    need(git(tree, "rev-parse", "--path-format=absolute", "--git-common-dir") == str(repo),
         "not a private experiment worktree")
    clean(tree, revision)
    if out is None:
        out = tree.parent / (phase + "-" + uuid.uuid4().hex)
        out.mkdir(mode=0o700)
    (out / "build").mkdir()
    (out / "build.log").touch()
    if (tree / "include").is_dir():
        need(not (tree / "include").is_symlink() and not any((tree / "include").glob("Chufu_Database*_version_string.h"))
             and not any(p.is_symlink() for p in (tree / "include").rglob("*")), "unsafe generated-header overlay")
        shutil.copytree(tree / "include", out / "include")
    report = dict(phase=phase, revision=revision, directory=str(out), checks=[], passed=False,
                  allow_crc_skip=allow_crc_skip)
    save(out, report)
    tools = "/home/vscode/devtools"
    env = dict(PATH=tools + "/bin:/usr/bin:/bin", HOME="/tmp/home", LC_ALL="C", TERM="dumb",
               CMAKE_PREFIX_PATH=tools, CPATH=tools + "/include", CMAKE_BUILD_PARALLEL_LEVEL="2",
               LIBRARY_PATH=tools + "/lib:" + tools + "/lib64", LD_LIBRARY_PATH=tools + "/lib:" + tools + "/lib64",
               CHUFU_TEST_DB_DIR=str(tree / "build/test_database"), CHUFU_TEST_LOG_DIR=str(tree / "build/logs"),
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url." + (repo.parent / "catch.git").as_uri() + ".insteadOf",
               GIT_CONFIG_VALUE_0="https://github.com/catchorg/Catch2.git")
    def execute(args, path):
        with path.open("xb") as stream:
            return subprocess.run(["timeout", "--kill-after=10s", str(timeout), "nice", "-n", "10",
                                   "unshare", "-Urnimpf", "--mount-proc", "bash", "-c", ISOLATE,
                                   "check", tree, out, repo, *args], env=env, cwd=tree,
                                  stdout=stream, stderr=subprocess.STDOUT,
                                  pass_fds=(lock_fd,) if lock_fd is not None else ()).returncode

    # Empty mountpoints, created exclusively; do not remove anything supplied by the repository.
    (tree / "build").mkdir()
    try:
        (tree / "build.log").touch(exist_ok=False)
        try:
            if lock_fd is not None:
                (out / "mountpoints.json").write_text(json.dumps({
                    n: (tree/n).stat().st_ino for n in ("build", "build.log")}))
            for name, command, _ in COMMANDS:
                log = out / (name + ".log")
                rc = execute(shlex.split(command), log)
                counts, diagnostics = evidence(log)
                row = dict(name=name, command=command, revision=revision, exit=rc, diagnostics=diagnostics)
                report["checks"].append(row)
                if name == "unit-tests":
                    row.update(counts=counts, selection="unfiltered")
                    if confirm_failure is not None and rc not in (0, 124, 137) and counts and counts.get("failed"):
                        need(isinstance(confirm_failure, str) and confirm_failure and
                             not re.search(r'^[~-]|[,*?"\\\[\]]', confirm_failure), "expected an exact Catch2 case")
                        probe = out / "guard-case.log"
                        code = execute(["./build/Chufu_Database_unittests", confirm_failure, "--reporter", "compact"], probe)
                        measured, _ = evidence(probe)
                        row["guard_probe"] = dict(case=confirm_failure, exit=code, counts=measured)
                if name == "build-chufu":
                    app = out / "build/Chufu_Database"
                    row["application_linked"] = (app.is_file() and not app.is_symlink() and os.access(app, os.X_OK))
                    if row["application_linked"]:
                        with app.open("rb") as binary:
                            header = binary.read(18)
                            row["application_linked"] = (header.startswith(b"\x7fELF") and
                                                         header[16:18] in (b"\x02\x00", b"\x03\x00"))
                if name == "unit-tests" and not rc:
                    inventory = out / "unit-inventory.xml"
                    irc = execute(["./build/Chufu_Database_unittests", "--list-tests", "--reporter", "xml"], inventory)
                    row.update(inventory_exit=irc, counts=counts, selection="unfiltered")
                    if not irc:
                        try:
                            cases = ET.parse(inventory).getroot().findall("TestCase")
                        except ET.ParseError as exc:
                            diagnostics.append(f"invalid Catch2 inventory: {exc}")
                            cases = []
                        names = [c.findtext("Name") for c in cases]
                        row["inventory"] = len(names) if all(names) and len(set(names)) == len(names) else 0
                        with log.open(errors="replace") as stream:
                            if any(ANSI.sub("", line).lstrip().startswith(("Filters:", "Test filters:")) for line in stream):
                                row["selection"] = "filtered"
                        if allow_crc_skip and counts and counts.get("skipped") and cases:
                            blob = git(tree, "rev-parse", f"{revision}:{CRC_PATH}")
                            if allowed_crc_skip(log, inventory.read_bytes(), tree, blob, counts):
                                row["allowed_skip"] = CRC_CASE
                for p in (out / "build").rglob("*"):
                    if p.name.startswith(("ASAN_output", "UBSan_output", "LSAN_output", "TSAN_output")):
                        diagnostics.append("sanitizer output: " + str(p.relative_to(out)))
                save(out, report)
                if rc or diagnostics or row.get("application_linked") is False:
                    break
        finally:
            (tree / "build.log").unlink()
    finally:
        (tree / "build").rmdir()
    clean(tree, revision)
    report["passed"] = checks_pass(report, revision, phase)
    if lock_fd is not None:
        report["files_sha256"] = {p.name: file_hash(p) for p in out.iterdir() if p.is_file() and
                                 p.name not in ("manifest.json", ".active", "mountpoints.json")}
        report["complete"] = True
    save(out, report)
    return report


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def checks_pass(report, head, phase):
    rows = report["checks"]
    if (report["revision"] != head or report["phase"] != phase or len(rows) != 3
            or any((r["name"], r["command"], r["revision"], r["exit"], r["diagnostics"]) !=
                   (name, command, head, 0, []) for r, (name, command, _) in zip(rows, COMMANDS))
            or rows[1].get("application_linked") is not True):
        return False
    unit = rows[-1]
    n, counts = unit.get("inventory", 0), unit.get("counts")
    return bool(n > 0 and unit.get("inventory_exit") == 0 and unit.get("selection") == "unfiltered"
                and (counts == {"total": n, "passed": n} or (report.get("allow_crc_skip") is True
                and unit.get("allowed_skip") == CRC_CASE and counts == {"total": n, "passed": n-1, "skipped": 1})))


@dataclass(frozen=True)
class TestInventory:
    """Parsed Catch2 case inventory; artifact layout stays private to this module."""

    cases: tuple[tuple[object, str], ...]

    @property
    def names(self) -> set[object]:
        return {name for name, _ in self.cases}


@dataclass(frozen=True)
class CheckEvidence:
    """Written check manifest parsed behind the artifact boundary."""

    manifest: dict[str, object]


@dataclass(frozen=True)
class ProofEvidence:
    """Validated guard proof counts and diagnostic location for one check report."""

    proven: bool
    counts: dict[str, object]
    probe_counts: dict[str, object]
    location: str


def inventory_evidence(report):
    """Read the unit-test inventory without exposing its file layout to delivery."""
    path = Path(report["directory"]) / "unit-inventory.xml"
    cases = tuple((case.findtext("Name"), case.findtext("SourceInfo/File") or "")
                  for case in ET.parse(path).getroot().findall("TestCase"))
    return TestInventory(cases)


def check_evidence(report):
    """Read the written check report manifest as structured evidence."""
    path = Path(report["directory"]) / "manifest.json"
    return CheckEvidence(json.loads(path.read_text(encoding="utf8")))


def proof_evidence(report):
    """Validate mutation proof rows and return the counts and log location."""
    rows = report.get("checks") or []
    unit = rows[-1] if rows else {}
    probe = unit.get("guard_probe") or {}
    counts = unit.get("counts") or {}
    probe_counts = probe.get("counts") or {}
    unit_exit, probe_exit = unit.get("exit"), probe.get("exit")
    proven = (len(rows) == 3 and all(row.get("exit") == 0 and not row.get("diagnostics") for row in rows[:2])
              and unit_exit is not None and unit_exit not in (0, 124, 137)
              and counts.get("failed", 0) > 0
              and probe_counts == {"total": 1, "failed": 1}
              and probe_exit is not None and probe_exit not in (0, 124, 137))
    return ProofEvidence(proven, counts, probe_counts,
                         str(Path(report["directory"]) / "unit-tests.log"))
