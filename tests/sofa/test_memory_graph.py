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
FRONT = "---"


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
        found = notes()
        inbound = {link for front in found.values() for link in (front.get("links") or [])}
        orphans = sorted(key for key in found if key not in inbound and key not in ENTRY)
        self.assertEqual(orphans, [], "unreachable memory notes (no inbound link): " + ", ".join(orphans))


if __name__ == "__main__":
    unittest.main()
