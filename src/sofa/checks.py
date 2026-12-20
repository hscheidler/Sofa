"""Revision-bound project checks: run the profile's `project_checks.<project>.commands` in a candidate
worktree and judge the result — the evidence the local merge metric needs.

Chufu's Catch2 path stays in candidate_checks; this runs any project's declared commands (for Sofa: ruff,
mypy, the unittest suite) and reads their output. run() never executes a command from a work item or a
model; run_criteria() runs only the `check` strings of kind=executable done criteria in the candidate tree
under `timeout` and the wall `budget`, and never an empty or prose check (see _is_shell_command).
"""

import os
import re
import signal
import subprocess
import time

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


def _partial(exc):
    """The stdout and stderr a killed child wrote before its timeout, decoded and cleaned.

    `subprocess.TimeoutExpired` always carries `.output` and `.stderr`; they are text when the call decoded and
    bytes otherwise, and both are None when the child wrote nothing (or the runner supplied no captured
    payload). Returning "" for that case keeps the old record instead of raising AttributeError/TypeError.
    """
    parts = []
    for value in (exc.output, exc.stderr):
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace")
        if value:
            parts.append(value)
    return _clean("".join(parts))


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
    # start_new_session makes the shell a session and process-group leader, so everything it forks (a compiler,
    # a test runner, a backgrounded helper) can be killed together. A bare subprocess.run timeout kills the
    # direct child only: the grandchildren keep running, hold the captured pipes and outlive the check.
    with subprocess.Popen(command, cwd=tree, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, errors="replace", start_new_session=True) as p:
        try:
            out, err = p.communicate(timeout=timeout)
        except BaseException:
            # Every exit path cleans up, not just the timeout. subprocess.run killed the direct child on any
            # exception escaping communicate; a handler for TimeoutExpired alone would leave the session leader
            # and everything it forked running detached (start_new_session puts them outside the terminal's
            # group), unreaped and holding the captured pipes, so an aborted check leaks the failure mode this
            # change exists to close. The group signal is best effort: a group that already exited has nothing
            # left to kill, and the Popen context manager reaps and closes the pipes on the way out.
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                p.communicate()   # reap the leader and drain the pipes so the caller is never left waiting
            except (OSError, ValueError):
                pass   # the pipes are already gone; the context manager still reaps the child below
            raise
        return p.returncode, (out or "") + (err or "")


def run(tree, commands, *, timeout=1800, execute=_subprocess):
    """Run each configured command in order in `tree`; stop at the first failure and return the report."""
    report = {"checks": [], "passed": False}
    for c in commands:
        timed_out = False
        try:
            exit_code, output = execute(tree, c["cmd"], timeout)
        except subprocess.TimeoutExpired as exc:
            # Keep what the check wrote before it was killed, then the reason last: a reader diagnosing the
            # hang needs the evidence, and a payload-less timeout still reduces to the old "timed out".
            timed_out = True
            exit_code, output = 124, _partial(exc) + "timed out"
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
        record = dict(name=c["name"], command=c["cmd"], exit=exit_code, diagnostics=diags,
                      counts=found, failures=failures(output), passed=passed)
        if timed_out:
            # Only a timeout record grows an `output` key: every consumer of a normal record keeps the shape it
            # already reads, while a hang is diagnosable from the partial output the check produced.
            record["output"] = _capped(output)[0]
        report["checks"].append(record)
        if not passed:
            break
    report["passed"] = bool(report["checks"]) and len(report["checks"]) == len(commands) and all(
        c["passed"] for c in report["checks"])
    return report


OUTPUT_LIMIT = 16384

# The head of a real command is a program name: one of these, a path, or a flag. Anything else at the head of a
# multi-word string is natural language, and a criterion nobody can run must never be executed.
_COMMANDS = frozenset({
    "bash", "cat", "cd", "cp", "curl", "echo", "env", "false", "find", "git", "grep", "head", "ls",
    "make", "mkdir", "mv", "node", "npm", "printf", "pytest", "python", "python3", "rm", "sed", "sh",
    "sleep", "sort", "tail", "tee", "test", "touch", "true", "wc", "xargs"})
# Function words that mark natural-language prose even when its first word happens to share a command name
# ("grep signature + import of ... at existing call sites"). Arguments in real checks are flags, paths,
# patterns or code, not English function words.
_PROSE_WORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "call", "calls", "can", "do", "does", "each", "enclosing",
    "every", "existing", "fail", "fails", "for", "from", "green", "has", "have", "in", "inside", "is", "must",
    "of", "on", "or", "pass", "passes", "per", "property", "resolve", "resolves", "same", "should", "still",
    "suite", "that", "the", "these", "this", "those", "to", "will", "with",
})


def _is_shell_command(check):
    """A criterion's `check` runs only when it reads like a command, never on a guess.

    Prose such as "Confirm by hand that the marker file exists." would exit 0 by accident and be recorded as a
    passing check, and a shell would happily run the first word of "touch the marker file". So a sentence — a
    closing period, question mark or exclamation mark, or a multi-word string whose head is not a program, flag
    or path — is prose. When the shape is not clearly a command the answer is False: a skipped criterion is
    reported with a reason, a wrongly executed one is not, and no prose reaches the shell.
    """
    text = (check or "").strip()
    if not text:
        return False
    # A sentence period is attached to its final word; a standalone "." argument is a path
    # ("python -m ruff check ."), not prose punctuation, and must still run.
    if text[-1] in ".?!" and not (text[-1] == "." and (len(text) == 1 or text[-2].isspace())):
        return False
    words = text.split()
    first = words[0]
    path_like = (first.startswith(("./", "../", "/", "-")) or "=" in first
                 or re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+", first) is not None)
    if not (path_like or first in _COMMANDS):
        return len(words) == 1
    if any(word.strip("`'\"").lower() in _PROSE_WORDS for word in words[1:]):
        return False
    if "`" in text:
        # Markdown code spans in prose wrap identifiers ("`project`"); shell command substitution wraps a
        # command (`printf x`). An unmatched backtick or a span whose head is not a command is prose.
        spans = re.findall(r"`([^`]*)`", text)
        if len(spans) * 2 != text.count("`"):
            return False
        for span in spans:
            inner = span.split()
            if not inner:
                return False
            head = inner[0]
            if not (head.startswith(("./", "../", "/", "-")) or "=" in head or "/" in head
                    or head in _COMMANDS):
                return False
    return True


def _capped(output):
    """Cap output at OUTPUT_LIMIT bytes on a line boundary: a report never carries a half line."""
    if not output:
        return "", False
    if len(output) <= OUTPUT_LIMIT:
        return output, False
    cut = output[:OUTPUT_LIMIT]
    boundary = cut.rfind("\n")
    if boundary >= 0:
        cut = cut[:boundary + 1]
    return cut, True


def run_criteria(tree, criteria, *, timeout=1800, budget=1800, execute=_subprocess):
    """Run each executable done criterion in `tree` and record the result, one record per criterion.

    A criterion that cannot be run (empty or prose check, timeout, spawn error, spent wall budget) is recorded as
    `not-run` with a reason, never as a pass or a fail: a silent skip hides a criterion nobody verified.
    """
    records = []
    started = time.monotonic()
    for criterion in criteria:
        if criterion.get("kind") != "executable":
            continue
        command = criterion.get("check") or ""
        record = {"id": criterion.get("id"), "command": command, "exit": None, "output": "",
                  "truncated": False, "status": "not-run", "reason": ""}
        if not _is_shell_command(command):
            record["reason"] = "no shell command to run: check is empty or prose, a human must confirm it"
            records.append(record)
            continue
        remaining = budget - (time.monotonic() - started)
        if remaining <= 0:
            record["reason"] = "wall budget exhausted before this criterion ran (budget %ss)" % budget
            records.append(record)
            continue
        limit = min(timeout, remaining)
        try:
            exit_code, output = execute(tree, command, limit)
        except subprocess.TimeoutExpired as exc:
            record.update(exit=124, reason="timeout after %ss: the check did not finish" % limit,
                          output=_capped(_partial(exc))[0])
            records.append(record)
            continue
        except OSError as exc:
            record.update(reason="could not start the check: OSError: %s" % exc)
            records.append(record)
            continue
        except Exception as exc:  # contained per criterion: one bad check must not void the other records
            record.update(reason="check failed to run: %s: %s" % (type(exc).__name__, exc))
            records.append(record)
            continue
        output, truncated = _capped(output)
        record.update(exit=exit_code, output=output, truncated=truncated, status="executed")
        records.append(record)
    return records
