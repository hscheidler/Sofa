"""Capture local baseline evidence. No work item, provider or agent integration."""

import json
import re
import shlex
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import PurePosixPath


# Only these operator-reviewed commands may be executed, never arbitrary project YAML.
CHECKS = (
    ("configure", "./c.sh -c -d -s -a", "exit-zero"),
    ("unit-tests", "./b.sh -a -u", "full-unfiltered-suite-passed"),
)
APPLICATION = ("build-chufu", "cmake --build build --target Chufu_Database", "exit-zero")
CRC_PATH = "test/LogManagerTests.cpp"
CRC_BLOB = "2b13ec0dc1a00fec678e19313515ae7e39fe4e2c"
CRC_CASE = "WAL record roundtrip + CRC validation"
CRC_REASON = "CRC disabled for performance"
ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
DIAGNOSTIC = re.compile(
    r"(?:\b(?:warning|error|fatal error):|CMake (?:Error|Warning)\b|runtime error:"
    r"|(?:ERROR|SUMMARY): (?:Address|Leak|UndefinedBehavior)Sanitizer"
    r"|:\d+(?::\d+)?: (?:style|performance|portability|information):"
    r"|:\d+(?::\d+)?: [A-Z]+[0-9]+ "
    r"|\bFound \d+ errors?\b"
    r"|\]: \((?:error|warning|style|performance|portability)\))", re.I)

# FAILED-summary labels that fail a unittest run; "expected failures" does not.
_FAILING = ("failures", "errors", "unexpected successes")


def _summary_failures(summary):
    """Count the failing parts of a unittest ``FAILED (...)`` summary.

    Each ``<label>=<n>`` pair is read as a whole, so ``unexpected successes``
    counts as a failure and ``expected failures`` is ignored.
    """
    return sum(int(number) for label, number in
               re.findall(r"([A-Za-z][A-Za-z ]*?)\s*=\s*(\d+)", summary)
               if label.strip().lower() in _FAILING)


def evidence(path):
    counts = None
    diagnostics = []
    unittest_total = None
    with path.open(encoding="utf-8", errors="replace") as log:
        for raw in log:
            line = ANSI.sub("", raw).strip()
            if DIAGNOSTIC.search(line):
                diagnostics.append(line)
            match = re.fullmatch(r"test cases:\s*(\d+)((?:\s*\|.*)?)", line, re.I)
            if match:
                counts = {"total": int(match[1]), **{
                    label.lower(): int(n) for n, label in
                    re.findall(r"(\d+)\s+(passed|failed as expected|failed|skipped)\b", match[2], re.I)
                }}
            match = re.fullmatch(r"All tests passed \(\d+ assertions? in (\d+) test cases?\)", line, re.I)
            if not match:
                match = re.fullmatch(r"Passed (?:all |both )?(\d+) test cases? with \d+ assertions?\.", line, re.I)
            if match:
                counts = {"total": int(match[1]), "passed": int(match[1])}
            match = re.fullmatch(r"Ran (\d+) tests? in [\d.]+s", line, re.I)
            if match:
                unittest_total = int(match[1])
                counts = {"total": unittest_total}
            if unittest_total is not None:
                # "Ran N tests" arms the total; OK/FAILED completes the summary.
                # unittest prints OK only on success, so an annotated
                # "OK (skipped=1)" still certifies N passes; a bare "Ran" line
                # stays at {"total": N} so a killed run is not certified.
                match = re.fullmatch(r"OK(?:\s*\(.*\))?", line, re.I)
                if match:
                    counts = {"total": unittest_total, "passed": unittest_total}
                match = re.fullmatch(r"FAILED\s*\((.*)\)", line, re.I)
                if match:
                    counts = {"total": unittest_total,
                              "failed": _summary_failures(match[1])}
    return counts, diagnostics


def allowed_crc_skip(log, inventory, tree, blob, counts):
    """The count alone cannot distinguish the approved case from a newly skipped test."""
    if not counts or blob != CRC_BLOB or counts != {
            "total": counts["total"], "passed": counts["total"] - 1, "skipped": 1}:
        return False
    path = str(PurePosixPath(tree) / CRC_PATH)
    root = ET.fromstring(inventory)
    cases = root.findall("TestCase")
    if len(cases) != counts["total"] or sum(
        c.findtext("Name") == CRC_CASE and c.findtext("SourceInfo/File") == path
        and c.findtext("SourceInfo/Line") == "233" for c in cases
    ) != 1:
        return False
    skips = []
    with log.open(encoding="utf-8", errors="replace") as lines:
        for raw in lines:
            line = ANSI.sub("", raw).strip()
            if re.search(r":\d+: skipped:", line):
                skips.append((line, ANSI.sub("", next(lines, "")).strip()))
    return (len(skips) == 1 and skips[0][0] == f"{path}:234: skipped: '{CRC_REASON}'"
            and re.fullmatch(r"\d+\.\d+ s: " + re.escape(CRC_CASE), skips[0][1]) is not None)


def save(directory, report):
    tmp = directory / "manifest.tmp"
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(directory / "manifest.json")


def run_baseline(box, directory, manifest, snapshot, *, timeout=None, allow_crc_skip=False):
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "TODO.md").write_bytes(snapshot)
    checks = [{"name": name, "command": cmd, "status": "not-run"} for name, cmd, _ in CHECKS]
    report = {**manifest, "baseline": "incomplete", "checks": checks, "accepted_merges": 0,
              "started_at": datetime.now(timezone.utc).isoformat(),
              "baseline_blockers": ["No completed baseline verdict yet."]}
    save(directory, report)
    state = box.read("mktemp", "-d", "/var/tmp/sofa-m10.XXXXXXXX").decode().strip()
    repo, tree = state + "/repo.git", state + "/baseline"
    ref = "refs/sofa/experiment"
    report.update(container_state=state, experiment_ref=ref, allow_crc_skip=allow_crc_skip)
    save(directory, report)
    sha = report["base_revision"]
    object_format = "sha256" if isinstance(sha, str) and len(sha) == 64 else "sha1"
    box.read("git", "init", "--bare", "--quiet", f"--object-format={object_format}", repo)
    git = ("git", "--git-dir", repo)
    box.read(*git, "fetch", "--quiet", "--no-tags", box.checkout, f"{sha}:{ref}")
    box.read(*git, "worktree", "add", "--quiet", "--detach", tree, ref)
    try:
        for check in checks:
            log = directory / (check["name"] + ".log")
            actual = box.read("git", "rev-parse", "HEAD", cwd=tree).decode().strip()
            if actual != sha or box.read("git", "status", "--porcelain", "-uno", cwd=tree):
                raise ValueError("baseline no longer matches the unchanged selected revision")
            check.update(status="incomplete", revision=actual, log=log.name)
            save(directory, report)
            with log.open("wb") as stream:
                bound = ["timeout", "--kill-after=10s", f"{timeout}s"] if timeout is not None else []
                result = subprocess.run(box.command("env", "TERM=dumb",
                                                    f"CHUFU_TEST_DB_DIR={tree}/build/test_database",
                                                    f"CHUFU_TEST_LOG_DIR={tree}/build/logs",
                                                    *bound, "nice", "-n", "10",
                                                    *shlex.split(check["command"]), cwd=tree),
                                        stdout=stream, stderr=subprocess.STDOUT)
            counts, diagnostics = evidence(log)
            check.update(exit_code=result.returncode, diagnostics=diagnostics)
            if check["name"] == "unit-tests":
                check["test_counts"] = counts
                if not result.returncode:
                    try:
                        inventory = box.read("./build/Chufu_Database_unittests", "--list-tests",
                                             "--reporter", "xml", cwd=tree)
                        (directory / "unit-inventory.xml").write_bytes(inventory)
                        root = ET.fromstring(inventory)
                        tests = root if root.tag == "MatchingTests" else root.find(".//MatchingTests")
                        check["expected_tests"] = len(tests.findall("TestCase")) if tests is not None else 0
                        if allow_crc_skip and counts and counts.get("skipped") and allowed_crc_skip(
                                log, inventory, tree, box.read("git", "rev-parse", f"{sha}:{CRC_PATH}",
                                                             cwd=tree).decode().strip(), counts):
                            check["allowed_skip"] = CRC_CASE
                    except subprocess.CalledProcessError as exc:
                        diagnostics.append(f"Catch2 unit inventory exited {exc.returncode}")
                    except ET.ParseError as exc:
                        diagnostics.append(f"invalid Catch2 unit inventory: {exc}")
                files = box.read("find", ".", "-type", "f", "(", "-name", "ASAN_output*",
                                 "-o", "-name", "UBSan_output*", "-o", "-name", "LSAN_output*",
                                 "-o", "-name", "TSAN_output*", ")", "-print0", cwd=tree)
                for i, file in enumerate(filter(None, files.split(b"\0"))):
                    name = f"sanitizer-{i}.log"
                    (directory / name).write_bytes(box.read("cat", file.decode(), cwd=tree))
                    diagnostics.append(f"{file.decode()}: {name}")
            if timeout is not None and result.returncode in (124, 137):
                check.update(status="incomplete", timeout_seconds=timeout)
            elif result.returncode or diagnostics:
                check["status"] = "failed"
            elif check["name"] == "unit-tests" and not (
                counts and counts["total"] > 0 and
                counts["total"] == check.get("expected_tests") and
                (counts == {"total": counts["total"], "passed": counts["total"]} or check.get("allowed_skip"))
            ):
                check["status"] = "incomplete"
            else:
                check["status"] = "passed"
            save(directory, report)
            if result.returncode:
                for pending in checks:
                    if pending["status"] == "not-run":
                        pending["blocked_by"] = check["name"]
                break
        if box.read("git", "rev-parse", "HEAD", cwd=tree).decode().strip() != sha or box.read(
                "git", "status", "--porcelain", "-uno", cwd=tree):
            raise ValueError("baseline changed the revision or tracked files")
        report["baseline"] = ("passed" if all(c["status"] == "passed" for c in checks)
                              else "blocked")
        report["baseline_blockers"] = [f"{c['name']}: {c['status']}" for c in checks
                                       if c["status"] != "passed"]
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        save(directory, report)
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
        report.update(baseline="incomplete", baseline_blockers=[
            f"{type(exc).__name__}: {exc}; private worktree retained for inspection"])
        save(directory, report)
        raise
    box.read(*git, "worktree", "remove", "--force", tree)
    return report
