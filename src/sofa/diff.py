"""Numbered unified-diff rendering with a bounded, deterministic window.

A review citation is a lookup only when the number printed beside a line is the
head line number, so added and kept lines are numbered from the hunk header and
a deleted line keeps a blank gutter. git is reached through
``candidate_checks.git``: the fixed argv, the explicit work tree and the decoded
output stay in one place instead of being duplicated here.
"""

import re

from . import candidate_checks

DIFF_CONTEXT_LINES = 12
DIFF_CHAR_LIMIT = 200_000
DIFF_NOTE = "cut at the character limit"

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
ELIDED = "diff-elided: %s (%d hunks)\n"


def strip_controls(text: str) -> str:
    """Drop CR, ESC, NUL and C0/C1 bytes so a captured diff cannot drive a terminal."""
    return "".join(
        char for char in text
        if char in "\t\n" or 0x20 <= ord(char) < 0x7F or ord(char) > 0x9F
    )


def number_diff(text: str, *, context: int = DIFF_CONTEXT_LINES) -> str:
    """Number each added or kept line by its head line; header lines stay verbatim."""
    del context  # the window is git's argument; the numbering never depends on it
    out: list[str] = []
    head = 0
    inside = False
    for line in strip_controls(text).splitlines(keepends=True):
        match = HUNK.match(line)
        if match:
            head = int(match.group(1))
            inside = True
            # git appends the enclosing function's text after the closing @@; that
            # text can name a line outside the window (C2). Keep header bytes only.
            out.append(line[:match.end()] + ("\n" if line.endswith("\n") else ""))
            continue
        kind = line[:1]
        if not inside or kind not in (" ", "+", "-") or line.startswith(("--- ", "+++ ")):
            out.append(line)
            continue
        body = line[1:]
        if kind == " ":
            out.append("%6d| %s" % (head, body))
            head += 1
        elif kind == "+":
            out.append("%6d|+%s" % (head, body))
            head += 1
        else:
            out.append("      |-%s" % body)
    return "".join(out)


def render_diff(tree: str, base: str, head: str, *,
                context: int = DIFF_CONTEXT_LINES,
                limit: int = DIFF_CHAR_LIMIT) -> str:
    """Render ``base..head`` with head numbers, degrading under ``limit``."""
    rendered = _render(tree, base, head, context)
    if len(rendered) <= limit:
        return rendered
    rendered = _render(tree, base, head, 3)
    if len(rendered) <= limit:
        return rendered
    return _bounded(rendered, limit)


def _render(tree: str, base: str, head: str, context: int) -> str:
    text = candidate_checks.git(tree, "diff", "--no-ext-diff", "--no-color",
                                "--no-renames", "-U%d" % context, base, head)
    if text and not text.endswith("\n"):
        text += "\n"  # git() drops the final newline; whole lines are what this emits
    return number_diff(text, context=context)


def _chunks(text: str) -> list[tuple[str, int, list[str]]]:
    chunks: list[tuple[str, int, list[str]]] = []
    for line in text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            fields = line.split()
            name = fields[-1][2:] if len(fields) > 3 else line.strip()
            chunks.append((name, 0, [line]))
        elif not chunks:
            chunks.append(("", 0, [line]))
        else:
            name, hunks, lines = chunks[-1]
            lines.append(line)
            if line.startswith("@@ "):
                hunks += 1
            chunks[-1] = (name, hunks, lines)
    chunks.sort(key=lambda chunk: chunk[0])
    return chunks


def _bounded(text: str, limit: int) -> str:
    """Keep whole files in path order, cut one file at a line break, elide the rest."""
    chunks = _chunks(text)
    out: list[str] = []
    used = 0
    cut = False
    for index, (path, hunks, lines) in enumerate(chunks):
        reserve = sum(len(ELIDED % (later[0], later[1])) for later in chunks[index + 1:])
        blob = "".join(lines)
        if not cut and used + len(blob) + reserve <= limit:
            out.append(blob)
            used += len(blob)
        elif cut:
            out.append(ELIDED % (path, hunks))
        else:
            marker = "diff-truncated: %s (%s)\n" % (path, DIFF_NOTE)
            for line in lines:
                if used + len(line) + len(marker) + reserve > limit:
                    break
                out.append(line)
                used += len(line)
            out.append(marker)
            used += len(marker)
            cut = True
    return "".join(out)
