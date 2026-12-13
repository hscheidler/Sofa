"""Revision-bound project checks: run the profile's `project_checks.<project>.commands` in a candidate
worktree and judge the result — the evidence the local merge metric needs.

Chufu's Catch2 path stays in candidate_checks; this runs any project's declared commands (for Sofa: ruff,
mypy, the unittest suite) and reads their output. It never executes a command from a work item or a model.
"""

import re
import subprocess

ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
# Lines that fail a check even when the process exits zero: a compiler/linter/type diagnostic, a unittest
# failure line, a traceback, or a sanitizer report.
DIAGNOSTIC = re.compile(
    r"(?i)(?:^|\s)(?:error|warning):|^\S+\.py:\d+:\d+:|^FAIL: |^FAILED |^ERROR |"
    r"^[A-Za-z_][\w.]*(?:Error|Exception):|^Traceback \(most recent call last\):"
    # A Python traceback's last line is `<module>.<Class>: <message>`. Sofa's own exceptions do not all end in
    # Error/Exception (diwan.HardLimit, diwan.Refused, ...), so match any qualified name with a capitalised
    # class: the `<test>.python: ...` and `word: value` lines keep their lowercase segment and stay unmatched.
    r"|^\w+(?:\.\w+)*\.(?-i:[A-Z])\w*: "
    r"|(?:ERROR|SUMMARY): (?:Address|Leak|UndefinedBehavior|Thread)Sanitizer")


def _clean(text):
    return ANSI.sub("", text)


def counts(text):
    """The unittest summary as {total, passed[, failed]}, or None when the run reported none."""
    text = _clean(text)
    total = re.search(r"^Ran (\d+) tests? in ", text, re.M)
    if not total:
        return None
    n = int(total.group(1))
    if re.search(r"^OK( \(.*\))?$", text, re.M):
        return {"total": n, "passed": n}
    failed = re.search(r"^FAILED \((.*)\)$", text, re.M)
    errors = failures = 0
    if failed:
        for name, value in re.findall(r"(errors|failures)=(\d+)", failed.group(1)):
            if name == "errors":
                errors = int(value)
            else:
                failures = int(value)
    return {"total": n, "passed": n - errors - failures, "failed": errors + failures}


def diagnostics(text):
    lines = [line.strip() for line in _clean(text).splitlines() if DIAGNOSTIC.search(line)]
    # A bare traceback header tells a corrector nothing; put it after the line that names the failure — the
    # `FAIL: <case>` line, the assertion (`AssertionError: ...`), or the linter/type diagnostic. The sort is
    # stable, so the rest keep their report order.
    lines.sort(key=lambda line: bool(re.match(r"(?i)^Traceback \(most recent call last\):", line)))
    return lines


def failures(text):
    """The names of the test cases that failed, from a unittest/`FAIL:`/`ERROR:` report (a mutation proof needs
    to know whether the guard's own case is among them, not just that the suite went red)."""
    return [name for name in re.findall(r"^(?:FAIL|ERROR): (\S+)", _clean(text), re.M)]


def _subprocess(tree, command, timeout):
    p = subprocess.run(command, cwd=tree, shell=True, capture_output=True, text=True, errors="replace",
                       timeout=timeout)
    return p.returncode, p.stdout + p.stderr


def run(tree, commands, *, timeout=1800, execute=_subprocess):
    """Run each configured command in order in `tree`; stop at the first failure and return the report."""
    report = {"checks": [], "passed": False}
    for c in commands:
        try:
            exit_code, output = execute(tree, c["cmd"], timeout)
        except subprocess.TimeoutExpired:
            exit_code, output = 124, "timed out"
        found, diags = counts(output), diagnostics(output)
        if exit_code != 0 and not diags:
            # A non-zero check with no recognised diagnostic line must still hand the model the output: ruff's
            # `invalid-syntax:` header and compiler banners are real evidence, and "no diagnostic" leaves the
            # correction round with nothing to act on.
            lines = [line.strip() for line in _clean(output).splitlines() if line.strip()]
            diags = list(dict.fromkeys(lines[:10] + lines[-5:]))
        full = c.get("expect") == "full-unfiltered-suite-passed"
        passed = exit_code == 0 and not diags and (
            not full or bool(found and found["total"] > 0 and found["total"] == found["passed"]))
        report["checks"].append(dict(name=c["name"], command=c["cmd"], exit=exit_code, diagnostics=diags,
                                     counts=found, failures=failures(output), passed=passed))
        if not passed:
            break
    report["passed"] = bool(report["checks"]) and len(report["checks"]) == len(commands) and all(
        c["passed"] for c in report["checks"])
    return report
