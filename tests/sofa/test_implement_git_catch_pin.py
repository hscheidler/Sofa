"""AST pin for the git-refusal contract (task sofa-8dcd6917; review finding 6bbdae3c).

``Worker.git`` turns a failed spawn into ``Refused``; every caller catch in this module handles the refusal, or
reads a best-effort file, and none may expect the raw ``OSError``/``subprocess.SubprocessError`` that
``Worker.git`` normalizes. ``tests/sofa/test_implement_stamp_degrade.py`` pins that with a line scan, which is
blind to a tuple wrapped across lines and to an alias such as ``_SPAWN_ERRORS`` (both spellings this change
introduced). This pin reads the module as an AST, so a widened catch fails however it is spelled: a raw class
name, a new alias, a multi-line tuple, or a pinned alias folded into a larger tuple.
"""
import ast
import unittest
from pathlib import Path

import sofa.implement

# The forms a catch outside Worker.git may take: the refusal channel itself, the two best-effort tuples named
# once at module level, and the unrelated handlers this module already carries. Anything else is a new catch
# site and must be a deliberate edit of this list, never a side effect of widening a call around Worker.git.
PINNED = frozenset({"Refused", "_READ_ERRORS", "_SPAWN_ERRORS", "Exception", "NotDispatched", "ValueError",
                    "HTTPError"})
RAW = ("OSError", "subprocess.SubprocessError")


def worker_git(tree):
    """The ``Worker.git`` FunctionDef: the one place the raw spawn classes may be caught."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "Worker":
            for member in node.body:
                if isinstance(member, ast.FunctionDef) and member.name == "git":
                    return member
    raise AssertionError("Worker.git is gone: the refusal channel this pin guards no longer exists")


def spelled(handler):
    """The caught type as one normalized line, so a tuple wrapped across source lines reads the same; a bare
    ``except:`` is named as such instead of matching an empty string."""
    return "bare" if handler.type is None else " ".join(ast.unparse(handler.type).split())


class CallersCatchOnlyTheRefusalChannel(unittest.TestCase):
    """C6: caller catches stay Refused-only or one of the module's two named tuples, however spelled."""

    def test_every_catch_outside_git_is_a_pinned_form(self):
        source = Path(sofa.implement.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        inside = {id(node) for node in ast.walk(worker_git(tree))}
        outside = [node for node in ast.walk(tree)
                   if isinstance(node, ast.ExceptHandler) and id(node) not in inside]
        self.assertGreaterEqual(len(outside), 5,
                                "the module has no caller catches at all: this pin would be vacuous")
        widened = sorted({spelled(node) for node in outside} - PINNED)
        self.assertEqual(widened, [],
                         "caller catch(es) outside Worker.git catch the raw spawn classes, or a form this pin "
                         "does not know: %s" % widened)

    def test_the_raw_classes_are_handled_only_inside_git(self):
        source = Path(sofa.implement.__file__).read_text(encoding="utf-8")
        git_source = ast.get_source_segment(source, worker_git(ast.parse(source))) or ""
        for raw in RAW:
            self.assertIn(raw, git_source,
                          "Worker.git no longer names %s: its spawn normalization was removed" % raw)
        self.assertIn("raise Refused(", git_source,
                      "Worker.git no longer normalizes a spawn failure into Refused")
