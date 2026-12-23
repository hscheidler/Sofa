"""The project memory graph is well-formed and reachable.

The graph is how agents navigate instead of scanning the tree; a dangling link dead-ends navigation, and a
guessed key that misses ("sofa", "controller", "planning") is what sent agents to "no such memory". This guard
keeps the committed graph walkable: every note parses, its `key` matches its filename, every `links` target
exists, and no note is unreachable (the entry nodes are the roots, so they may have no inbound link).

Skipped when the project keeps no memory notes, so the check travels with the notes, not the checkout.
"""
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
MEMORY = ROOT / ".sofa" / "memory"
# The nodes the general task instructions point an agent at; the roots of the graph.
ENTRY = frozenset({"architecture", "project", "process", "inventory"})
# File-memory observation notes are leaf records keyed by source path and consumed by the scanner
# (src/sofa/improvements.py); retrospective memory notes are leaf records consumed by the
# retrospective scanner/review (src/sofa/self_improvement.py). They are read by key, not
# navigation nodes of this graph.
LEAF_PREFIX = ("source-file--", "retrospective-learning--")
FRONT = "---"


def unreachable(found):
    inbound = {link for front in found.values() for link in (front.get("links") or [])}
    return sorted(key for key in found
                  if key not in inbound and key not in ENTRY and not key.startswith(LEAF_PREFIX))


def notes():
    found = {}
    for path in sorted(MEMORY.glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        if not lines or lines[0].strip() != FRONT:
            raise AssertionError("missing front matter: " + str(path))
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == FRONT), None)
        if end is None:
            raise AssertionError("unterminated front matter: " + str(path))
        found[path.stem] = yaml.safe_load("\n".join(lines[1:end])) or {}
    return found


@unittest.skipUnless(MEMORY.is_dir() and any(MEMORY.glob("*.md")), "the project keeps no memory notes")
class MemoryGraphTests(unittest.TestCase):
    def test_every_note_key_matches_its_filename(self):
        for key, front in notes().items():
            self.assertEqual(front.get("key"), key)

    def test_every_link_resolves_to_a_note(self):
        found = notes()
        dangling = ["%s -> %s" % (key, link) for key, front in found.items()
                    for link in (front.get("links") or []) if link not in found]
        self.assertEqual(dangling, [], "dangling memory links")

    def test_the_entry_nodes_exist(self):
        found = notes()
        self.assertEqual(sorted(ENTRY - set(found)), [], "missing memory entry node(s)")

    def test_no_note_is_unreachable(self):
        orphans = unreachable(notes())
        self.assertEqual(orphans, [], "unreachable memory notes (no inbound link): " + ", ".join(orphans))

    def test_file_memory_leaf_notes_are_not_navigation_orphans(self):
        self.assertEqual(unreachable({"architecture": {"links": []},
                                      "source-file--src_a.py": {"links": []}}), [])
        self.assertEqual(unreachable({"architecture": {"links": []},
                                      "unlinked-navigation": {"links": []}}), ["unlinked-navigation"])


class RequiredMemoryNoteGuards(unittest.TestCase):
    """Every key the sofa profile requires is a committed note with text.

    implement reads project_memory.required from the shipped profile and maps
    a missing key to None (src/sofa/implement.py:1518-1530); a required key
    without a note file, or whose body — the text Store.recall returns
    (src/sofa/storage.py:399-402) — is empty, is reported missing and sends
    the agent to no such memory. The required list is read from the shipped
    profile, so a renamed list without matching notes fails here, and a note
    renamed without the profile fails here too.
    """

    def test_every_required_key_has_a_note_with_nonempty_recall_text(self):
        from sofa.profile import load_profile

        p, _ = load_profile(name="sofa")
        self.assertEqual(p["project_memory"]["required"],
                         ["architecture", "inventory", "conventions",
                          "build-and-check-commands"])
        found = notes()
        for key in p["project_memory"]["required"]:
            self.assertIn(key, found, "required memory key with no note: " + key)
            lines = (MEMORY / (key + ".md")).read_text(encoding="utf-8").splitlines()
            end = next((i for i in range(1, len(lines)) if lines[i].strip() == FRONT),
                       None)
            body = "\n".join(lines[end + 1:]) if end is not None else "\n".join(lines)
            self.assertTrue(body.strip(),
                            "required note with empty recall text: " + key)

    def test_no_stale_required_key_name_survives_in_the_shipped_tree(self):
        """c10 guard: the rename leaves no stale key reference in the shipped tree.

        Scans exactly the live-reference surfaces: the shipped profile that
        names the required keys and the two test modules that pin the list.
        A stale name in any of the three breaks the profile, so each is
        scanned in full. Wider rglobs were tried and are not usable as a
        guard here: the first matched the append-only records under `.sofa`
        (past prompts and step runs carry the pre-rename profile text), and
        even narrowed to the config/src/tests tops the second still matched
        paths outside the three touchpoints at head -- matches there are
        build artifacts or history, not references. The residual wide sweep
        is filed as a separate item.
        """
        stale = ("architecture" + "-overview", "module" + "-map")
        hits = []
        surfaces = ("config/process/process.sofa.yaml",
                    "tests/sofa/test_profile.py",
                    "tests/sofa/test_memory_graph.py")
        for name in surfaces:
            path = ROOT / name
            if not path.is_file():
                hits.append("%s: live-reference surface missing" % path)
                continue
            text = path.read_text(encoding="utf-8")
            for needle in stale:
                if needle in text:
                    hits.append("%s: %s" % (path, needle))
        self.assertEqual(hits, [],
                         "stale memory key names survive in: " + "; ".join(hits))

    def test_each_required_note_file_exists_with_nonempty_recall_text(self):
        """c1 guard: every required key has a note file with nonempty text.

        Walks project_memory.required from the shipped profile and asserts
        `.sofa/memory/<key>.md` exists and its body - the text Store.recall
        returns (src/sofa/storage.py:399-402) - is nonempty. Per-key
        assertions only, no list equality, so the red reason is the
        missing-note failure itself. Red at the pinned revision a1dea1aa:
        three of four required keys MISSING, only conventions PRESENT.
        """
        from sofa.profile import load_profile

        p, _ = load_profile(name="sofa")
        found = notes()
        for key in p["project_memory"]["required"]:
            with self.subTest(key=key):
                self.assertIn(key, found,
                              "required memory key with no note: " + key)
                lines = (MEMORY / (key + ".md")).read_text(
                    encoding="utf-8").splitlines()
                end = next((i for i in range(1, len(lines))
                            if lines[i].strip() == FRONT), None)
                body = ("\n".join(lines[end + 1:]) if end is not None
                        else "\n".join(lines))
                self.assertTrue(
                    body.strip(),
                    "required note with empty recall text: " + key)


if __name__ == "__main__":
    unittest.main()
