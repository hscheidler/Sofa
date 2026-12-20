"""Resolve citation tokens against a read-only snapshot tree.

Why: an answer that cites ``src/x.py:1-3`` or ``tests/t.py:Case.test_x`` is a
claim about the base revision. A citation the tree refutes must not reach a
gate as if it were checked, so the scanner returns the first refusal and lets
the caller act on it. The scanner never raises: an unreadable file is a skip,
not a crash in the middle of a gate. ``strict=True`` turns the skips that hide
an unverified claim — an unreadable source and an unparseable one — into
refusals: a caller that must not publish an unchecked citation cannot read
"could not check" as "nothing wrong".

Limits (documented, not bugs): a token with no ``/`` and no known file suffix
is not treated as a citation, nor is an extension-only token or a bare basename
that matches several files in the tree (a shared name such as ``SKILL.md`` names
a kind, not one path); a dotted symbol only has its first component verified
against module-level names.
"""

from __future__ import annotations

import ast
import os
import re
import urllib.parse

ABSENT_PATH = "cited path absent at base revision: "
RANGE_PAST_EOF = "cited range past EOF: "
SYMBOL_UNDEFINED = "cited symbol not defined: "
TEST_CASE_MISSING = "cited test case not found: "
UNREADABLE = "cited source unreadable at base revision: "
UNPARSEABLE = "cited source unparseable at base revision: "

_EXEMPT_PREFIXES = (
    ".sofa/issues",
    ".sofa/history",
    ".sofa/attachments",
    # Operator state is described in prose as private/operator.json, never a repository path.
    "private",
)
_SUFFIXES = frozenset(
    {
        "py",
        "md",
        "txt",
        "yaml",
        "yml",
        "json",
        "jsonl",
        "toml",
        "cfg",
        "ini",
        "sh",
        "rst",
    }
)
_TRIM = ",;.)]}\"'`"
_TRIM_LEAD = "`'\"([{"
_RANGE_RE = re.compile(r"^\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*$")


def resolve(
    tree: str | None,
    text: str,
    *,
    tests_only: bool = False,
    strict: bool = False,
) -> str:
    """Return "" when every citation resolves, else the first refusal message.

    ``strict`` decides what a check that cannot be made means. By default an
    unreadable or unparseable source is a skip; in strict mode it is a refusal
    (UNREADABLE, UNPARSEABLE), so a gate that must not pass an unverified
    citation sees the uncheckable case as a refusal instead of a pass. A range
    that cannot be counted (MemoryError) refuses as UNREADABLE too; the default
    ``False`` keeps every existing caller on the documented skip.
    """
    if not tree or not text:
        return ""
    for token, negated, optional in _token_pairs(text):
        if negated or not _is_citation(token):
            continue
        normalized = _normalize_token(token)
        if normalized is None:
            continue
        path = normalized.partition(":")[0]
        if _is_prose_slash(path, tree):
            continue
        refusal = _check(tree, normalized, tests_only, strict)
        if refusal:
            if optional and refusal.startswith(ABSENT_PATH):
                continue
            return refusal
    return ""


def _normalize_token(token: str) -> str | None:
    """Strip revision prefixes and URL quoting; None for globs, templates and code fragments."""
    if any(ch in token for ch in "=(){}<>*;\\\"'`"):
        return None
    match = re.match(r"^[0-9a-fA-F]{7,40}:(.+)$", token)
    if match is not None:
        token = match.group(1)
    path, sep, rest = token.partition(":")
    if "%" in path:
        path = urllib.parse.unquote(path)
    if path.startswith("/source/"):
        path = path[len("/source/"):]
    while path.startswith("./"):
        path = path[2:]
    if re.search(r"N{3,}|X{3,}|<[^>]+>|\{[^}]+\}", path):
        return None
    return path + (":" + rest if sep else "")


def _is_prose_slash(path: str, tree: str) -> bool:
    """A relative slash word-pair such as try/except or controller/log is prose, not a file citation.

    A token naming a real existing path without an extension stays a citation; dotfiles, relative
    traversals, known file extensions and absolute paths keep their strict review (so x/.git/config and
    /etc/passwd still refuse). A slash-separated class names such as ValueError/OSError/yaml.YAMLError
    carry dots without a known file suffix and stay prose."""
    if path.startswith("/api/"):
        return True
    if path.startswith("/") and path.count("/") == 1:
        return True
    if "/" not in path or path.startswith("/") or os.path.isabs(path):
        return False
    parts = path.rstrip("/").split("/")
    if not parts or any(part in ("", ".", "..", ".git") for part in parts):
        return False
    last = parts[-1]
    suffix = last.rsplit(".", 1)[1].lower() if ("." in last and not last.startswith(".")) else ""
    if suffix in _SUFFIXES or any(part.startswith(".") for part in parts):
        return False
    full = os.path.join(tree, path.rstrip("/"))
    try:
        if os.path.exists(full):
            return False
    except (OSError, ValueError):
        return False
    return True


_NEGATIONS = frozenset({
    "no", "not", "never", "without", "avoid", "avoids", "forbid", "forbids", "forbidden",
    "reject", "rejects", "rejected", "instead", "rather", "drop", "drops", "dropped",
    "remove", "removes", "removed", "unlike",
})
_ABSENT_OK_WORDS = frozenset({
    "add", "adds", "added", "adding", "create", "creates", "created", "creating", "new",
    "write", "writes", "written", "introduce", "introduces", "generate", "generates",
    "generated", "delete", "deletes", "deleted", "removing",
})
_SENTENCE_END = (".", "!", "?", ";")


def _tokens(text: str) -> list[str]:
    trimmed = (raw.lstrip(_TRIM_LEAD).rstrip(_TRIM) for raw in text.split())
    return [token for token in trimmed if token]


def _token_pairs(text: str) -> list[tuple[str, bool, bool]]:
    """Citation tokens with whether preceding prose negates or marks them as new/removed paths."""
    out: list[tuple[str, bool, bool]] = []
    window: list[str] = []
    for raw in text.split():
        token = raw.lstrip(_TRIM_LEAD).rstrip(_TRIM)
        if not token:
            continue
        words = [w.strip(_TRIM).lower() for w in window[-8:]]
        negated = any(word in _NEGATIONS for word in words)
        optional = negated or any(word in _ABSENT_OK_WORDS for word in words)
        out.append((token, negated, optional))
        window.append(raw)
        if raw.endswith(_SENTENCE_END):
            window = []
    return out


def _is_citation(token: str) -> bool:
    if "://" in token:
        return False
    if "/" in token:
        return True
    path = token.partition(":")[0]
    stem, dot, suffix = path.rpartition(".")
    # An extension-only token such as `.py` is prose about a file kind, not a path claim.
    return bool(stem) and bool(dot) and suffix.lower() in _SUFFIXES


def _is_exempt(path: str) -> bool:
    return any(
        path == prefix or path.startswith(prefix + "/")
        for prefix in _EXEMPT_PREFIXES
    )


def _is_safe(path: str) -> bool:
    if path.startswith("/") or os.path.isabs(path):
        return False
    return all(part not in ("", ".", "..", ".git") for part in path.split("/"))


def _check(tree: str, token: str, tests_only: bool, strict: bool) -> str:
    path, _, rest = token.partition(":")
    if not path or _is_exempt(path):
        return ""
    if path.endswith("/"):
        stripped = path.rstrip("/")
        if stripped and _is_safe(stripped):
            try:
                if os.path.isdir(os.path.join(tree, stripped)):
                    return ""
            except (OSError, ValueError):
                pass
        return ABSENT_PATH + token
    if not _is_safe(path):
        return ABSENT_PATH + token
    full = os.path.join(tree, path)
    try:
        if os.path.isdir(full):
            return ""
        found = os.path.isfile(full)
    except (OSError, ValueError):
        # A path the kernel layer cannot encode (NUL byte, lone surrogate from
        # surrogateescape decoding) makes stat raise; refuse it instead of
        # aborting the scan the module promises never to raise out of.
        return ABSENT_PATH + token
    if not found:
        if "/" not in path:
            matches = _basename_matches(tree, path)
            if len(matches) > 1:
                # A shared basename such as SKILL.md names a file kind, not one path claim.
                return ""
            resolved = matches[0] if matches else None
        else:
            resolved = _unique_suffix(tree, path)
            if resolved is None:
                resolved = _unique_basename(tree, path.rsplit("/", 1)[-1])
        if resolved is not None:
            path = resolved
            full = os.path.join(tree, path)
            found = True
    if not found:
        if path.startswith("tests/") or path.startswith(".sofa/memory/"):
            return ""
        return ABSENT_PATH + token
    rest = rest.strip(":")
    if rest.startswith("~") and _RANGE_RE.match(rest[1:].strip()):
        # A tilde-prefixed range is an approximate line hint, not a symbol name.
        return ""
    is_range = bool(rest) and bool(_RANGE_RE.match(rest))
    is_symbol = bool(rest) and not is_range and path.endswith(".py")
    if not (is_range or is_symbol):
        # A bare path token claims only existence: reading content here would
        # turn the gate into a full-file read per token and buy nothing.
        return ""
    source = _read_text(full)
    if source is None:
        return UNREADABLE + token if strict else ""
    if is_range:
        return _check_range(token, rest, source, strict)
    return _check_symbol(token, path, source, rest, tests_only, strict)


_WALK_SKIP = (".sofa/issues", ".sofa/history", ".sofa/attachments", ".sofa/logs")


def _walk_files(tree: str):
    for root, dirs, files in os.walk(tree):
        rel_root = os.path.relpath(root, tree).replace(os.sep, "/")
        dirs[:] = [d for d in dirs
                   if d != ".git"
                   and (rel_root + "/" + d if rel_root != "." else d) not in _WALK_SKIP]
        for name in files:
            yield (name if rel_root == "." else rel_root + "/" + name)


def _basename_matches(tree: str, name: str) -> list[str]:
    return [rel for rel in _walk_files(tree) if rel.rsplit("/", 1)[-1] == name]


def _unique_basename(tree: str, name: str) -> str | None:
    """The single tree-relative path with this basename, or None when absent or ambiguous."""
    matches = _basename_matches(tree, name)
    return matches[0] if len(matches) == 1 else None


def _unique_suffix(tree: str, path: str) -> str | None:
    """The single tree-relative path ending in this relative suffix, or None when absent or ambiguous."""
    suffix = "/" + path.strip("/")
    matches = [rel for rel in _walk_files(tree) if rel.endswith(suffix)]
    return matches[0] if len(matches) == 1 else None


def _check_range(token: str, rest: str, source: str, strict: bool) -> str:
    if _RANGE_RE.match(rest) is None:
        return ""
    try:
        total = len(source.splitlines())
    except MemoryError:
        # A file that cannot be split into lines is a skip, not a crash: the
        # module promises resolve() never raises for any snapshot content. In
        # strict mode the citation stays unverified, so refuse it instead.
        return UNREADABLE + token if strict else ""
    for part in rest.split(","):
        start_text, _, end_text = part.partition("-")
        try:
            start = int(start_text)
            end = int(end_text) if end_text else start
        except ValueError:
            # A digit string past CPython's int-string conversion limit (4300
            # digits by default) cannot name a real line of any file: refuse it
            # instead of letting the conversion abort the scan mid-gate.
            return RANGE_PAST_EOF + token
        if start < 1 or end < start or end > total:
            return RANGE_PAST_EOF + token
    return ""


def _check_symbol(
    token: str,
    path: str,
    source: str,
    rest: str,
    tests_only: bool,
    strict: bool,
) -> str:
    module = _parse(source)
    if module is None:
        return UNPARSEABLE + token if strict else ""
    if tests_only and path.startswith("tests/"):
        return _check_test_case(token, module, rest)
    head = rest.split(".", 1)[0]
    if head in _module_names(module):
        return ""
    return SYMBOL_UNDEFINED + token


def _check_test_case(token: str, module: ast.Module, rest: str) -> str:
    classes = {
        node.name: node for node in module.body if isinstance(node, ast.ClassDef)
    }
    functions = {
        node.name
        for node in module.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    parts = rest.split(".")
    if len(parts) == 2:
        owner = classes.get(parts[0])
        if owner is not None and any(
            isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            and item.name == parts[1]
            for item in owner.body
        ):
            return ""
    elif len(parts) == 1 and (parts[0] in classes or parts[0] in functions):
        return ""
    return TEST_CASE_MISSING + token


def _module_names(module: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                names.update(_assigned_names(target))
        elif isinstance(node, ast.AnnAssign):
            names.update(_assigned_names(node.target))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".", 1)[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname or alias.name)
    return names


def _assigned_names(node: ast.expr) -> set[str]:
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for element in node.elts:
            names.update(_assigned_names(element))
        return names
    return set()


def _parse(source: str) -> ast.Module | None:
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def _read_text(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except (OSError, ValueError, MemoryError):
        return None
