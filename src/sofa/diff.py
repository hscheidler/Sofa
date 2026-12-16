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
    """Drop CR, ESC, NUL, C0/C1 and U+2028/U+2029 so a captured diff cannot drive a terminal."""
    return "".join(
        char for char in text
        if char in "\t\n"
        or 0x20 <= ord(char) < 0x7F
        or (ord(char) > 0x9F and ord(char) not in (0x2028, 0x2029))
    )


def number_diff(text: str, *, context: int = DIFF_CONTEXT_LINES) -> str:
    """Number each added or kept line by its head line; header lines stay verbatim."""
    del context  # the window is git's argument; the numbering never depends on it
    out: list[str] = []
    head = 0
    inside = False
    lines = strip_controls(text).split("\n")
    for index, raw in enumerate(lines):
        line = raw + "\n" if index < len(lines) - 1 else raw
        if line.startswith("diff --git "):
            # A new file section resets the hunk state; otherwise a later file's
            # ---/+++ headers would look like body lines.
            inside = False
            out.append(line)
            continue
        match = HUNK.match(line)
        if match:
            head = int(match.group(1))
            inside = True
            # git appends the enclosing function's text after the closing @@; that
            # text can name a line outside the window (C2). Keep header bytes only.
            out.append(line[:match.end()] + ("\n" if line.endswith("\n") else ""))
            continue
        kind = line[:1]
        if not inside or kind not in (" ", "+", "-"):
            # Classification is by kind character, never by a header prefix: the
            # `diff --git` reset above sends a later file's ---/+++ headers here
            # (C6 fixture), while inside a hunk a body line such as `--- c` (a
            # deletion of `-- c`) is body content and keeps its blank gutter.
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


def _unquote(name: str) -> str:
    """Decode git's C-quoted path; a control byte must never reach a marker."""
    if not (name.startswith('"') and name.endswith('"')):
        return name
    body = name[1:-1]
    out: list[str] = []
    index = 0
    while index < len(body):
        char = body[index]
        if char != "\\":
            out.append(char)
            index += 1
            continue
        index += 1
        if index >= len(body):
            out.append("\\")
            break
        escape = body[index]
        index += 1
        simple = {"n": "\n", "t": "\t", "r": "\r", "b": "\b",
                  "f": "\f", "v": "\v", "\\": "\\", '"': '"'}
        if escape in simple:
            out.append(simple[escape])
        elif escape == "x" and index + 2 <= len(body):
            out.append(chr(int(body[index:index + 2], 16)))
            index += 2
        elif escape in "01234567":
            digits = escape
            while len(digits) < 3 and index < len(body) and body[index] in "01234567":
                digits += body[index]
                index += 1
            out.append(chr(int(digits, 8)))
        else:
            out.append(escape)
    return "".join(char if char == "\t" or ord(char) >= 0x20 else "?" for char in out)


def _header_name(line: str, marker: str) -> str | None:
    """Take the path after a ---/+++ marker, unquoting git's C form."""
    if not line.startswith(marker):
        return None
    rest = line[len(marker):].rstrip("\n")
    if rest.startswith('"'):
        quote = rest.rfind('"')
        if quote <= 0:
            return None
        rest = _unquote(rest[:quote + 1])
    else:
        rest = rest.rstrip("\t")
    return rest


def _diff_name(line: str) -> str:
    """Take the b/ path from a git header without assuming it has no spaces."""
    rest = line[len("diff --git "):].rstrip("\n")
    quoted = re.fullmatch(r'("(?:[^"\\]|\\.)*") ("(?:[^"\\]|\\.)*")', rest)
    if quoted:
        name = _unquote(quoted.group(2))
        return name[2:] if name.startswith("b/") else name
    if rest.startswith("a/"):
        tail = rest[2:]
        start = 0
        while (index := tail.find(" b/", start)) >= 0:
            if tail[:index] == tail[index + 3:]:
                return tail[index + 3:]
            start = index + 1
    # A header with no b/ prefix (rename or combined diff) still must not leak
    # C-quoting bytes into an elision marker name: that name is what a reader
    # uses to find the elided file, and what the bounded render sorts by, so a
    # truncated fragment is a wrong diagnostic on the degraded path.
    fields = rest.split()
    name = fields[-1] if len(fields) > 1 else rest
    if name.startswith('"'):
        name = _unquote(name)
    if name.startswith("b/") or name.startswith("a/"):
        name = name[2:]
    return name


def _chunks(text: str) -> list[tuple[str, int, list[str]]]:
    """Split numbered output (body lines carry gutters) into path-ordered chunks."""
    chunks: list[tuple[str, int, list[str]]] = []
    for line in text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            chunks.append((_diff_name(line), 0, [line]))
        elif not chunks:
            chunks.append(("", 0, [line]))
        else:
            name, hunks, lines = chunks[-1]
            lines.append(line)
            if line.startswith("@@ "):
                hunks += 1
            # A path containing " b/" defeats the header split; the ---/+++ lines
            # carry the same path unambiguously and are never inside a hunk here.
            for marker, prefix in (("+++ ", "b/"), ("--- ", "a/")):
                header = _header_name(line, marker)
                if header and header.startswith(prefix):
                    name = header[len(prefix):]
                    break
            chunks[-1] = (name, hunks, lines)
    chunks.sort(key=lambda chunk: chunk[0])
    return chunks


def _bounded(text: str, limit: int) -> str:
    """Keep whole files in path order, cut one file at a line break, elide the rest."""
    chunks = _chunks(text)
    out: list[str] = []
    used = 0
    for index, (path, hunks, lines) in enumerate(chunks):
        blob = "".join(lines)
        # Reserve a truncation-sized marker for every later chunk. Without this,
        # a whole file kept on an elided-marker budget can leave too little room
        # for the truncation marker, making a cut render read as complete.
        reserve = sum(
            max(len(ELIDED % (later[0], later[1])),
                len("diff-truncated: %s (%s)\n" % (later[0], DIFF_NOTE)))
            for later in chunks[index + 1:]
        )
        if used + len(blob) + reserve <= limit:
            out.append(blob)
            used += len(blob)
            continue
        marker = "diff-truncated: %s (%s)\n" % (path, DIFF_NOTE)
        later_reserve = sum(len(ELIDED % (later[0], later[1]))
                            for later in chunks[index + 1:])
        budget = limit - used - len(marker) - later_reserve
        for line in lines:
            if len(line) > budget:
                break
            out.append(line)
            used += len(line)
            budget -= len(line)
        if used + len(marker) > limit:
            while out and used + len(marker) > limit:
                dropped = out.pop()
                used -= len(dropped)
        if used + len(marker) <= limit:
            out.append(marker)
            used += len(marker)
        else:
            # A limit below one marker cannot hold the whole note; keep the
            # caller's bound and still leave the fitting marker prefix.
            return (marker[:limit] if not out else "".join(out) + marker)[:limit]
        for later in chunks[index + 1:]:
            elided = ELIDED % (later[0], later[1])
            if used + len(elided) <= limit:
                out.append(elided)
                used += len(elided)
        return "".join(out)
    return "".join(out)
