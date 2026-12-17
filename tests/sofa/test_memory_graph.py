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
# (src/sofa/improvements.py); they are read by key, not navigation nodes of this graph.
LEAF_PREFIX = "source-file--"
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

        Scans the shipped configuration, source and tests -- the files where a
        leftover required-key name is an actual reference and would break the
        profile. The paths under `.sofa` are excluded on purpose: `.sofa/history`
        and `.sofa/issues` are append-only records of past prompts and step runs
        (this task's own description and the pre-rename profile text among them),
        so a match there is history, not a reference; `.git` is excluded for the
        same reason. The previous revision scanned the whole workspace and failed
        on exactly those record files.
        """
        stale = ("architecture" + "-overview", "module" + "-map")
        hits = []
        for top in ("config", "src", "tests"):
            base = ROOT / top
            if not base.is_dir():
                continue
            for path in sorted(base.rglob("*")):
                if ".git" in path.parts or not path.is_file():
                    continue
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for needle in stale:
                    if needle in text:
                        hits.append("%s: %s" % (path, needle))
        self.assertEqual(hits, [],
                         "stale memory key names survive in: " + "; ".join(hits))


if __name__ == "__main__":
    unittest.main()
