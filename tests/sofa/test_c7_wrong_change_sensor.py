"""Criterion C7: prompt and skill declare wrong_change as the guard sensor.

A protection guard is declared by naming the wrong change it catches, never by
transcribing an implementation preimage. The protect-tests prompt block in
src/sofa/implement.py and config/skills/process/protect-tests/SKILL.md must
state that guard shape and keep the exact textual mutation an optional fast
path only (task sofa-3036dbb4686ececda9d0552d6870200a).
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "config" / "skills" / "process" / "protect-tests" / "SKILL.md"
IMPL = ROOT / "src" / "sofa" / "implement.py"


class WrongChangeSensorTests(unittest.TestCase):
    """The declared-sensor contract the protection prompt and skill must carry."""

    def test_the_skill_declares_wrong_change_and_never_a_preimage(self):
        lowered = SKILL.read_text(encoding="utf-8").lower()
        self.assertIn("declare wrong_change", lowered)
        self.assertIn("never transcribe a preimage", lowered)

    def test_the_protect_prompt_names_the_guard_shape_and_optional_mutation(self):
        source = IMPL.read_text(encoding="utf-8")
        # Target the model-facing prompt block. The first occurrence appends to bundle["prompt"]; a later
        # branch handles the step's answer. rfind picked the later one, so this case greened on a code
        # comment and would miss a regression of the text actually shipped to the protection turn.
        start = 0
        while True:
            start = source.find('if step == "protect-tests":', start)
            self.assertNotEqual(start, -1)
            end = source.find("\n        if step ==", start)
            block = source[start:] if end == -1 else source[start:end]
            if 'bundle["prompt"] +=' in block:
                break
            start += 1
        self.assertIn('bundle["prompt"] +=', block)
        self.assertIn("wrong_change", block)
        self.assertIn("Declare each guard by the wrong change it catches", block)
        compact = re.sub(r"[\s{}]+", "", block)
        self.assertIn("criterion,path,case,wrong_change", compact)
        self.assertIn("optional", block)
        self.assertIn("fast path", block)

    def test_the_protect_prompt_keeps_the_short_reasoning_guidance(self):
        source = IMPL.read_text(encoding="utf-8")
        start = 0
        while True:
            start = source.find('if step == "protect-tests":', start)
            self.assertNotEqual(start, -1)
            end = source.find("\n        if step ==", start)
            block = source[start:] if end == -1 else source[start:end]
            if 'bundle["prompt"] +=' in block:
                break
            start += 1
        self.assertIn("Keep your reasoning short", block)

    def test_the_generic_edit_preimage_line_is_qualified_to_code_edits(self):
        source = IMPL.read_text(encoding="utf-8")
        index = source.find("Reason concisely")
        self.assertNotEqual(index, -1)
        window = re.sub(r'[\s"\']+', "", source[index:index + 400])
        if "everyeditisaminimal" not in window:
            return
        condition = source.rfind("if step in (", 0, index)
        self.assertNotEqual(condition, -1)
        scope = source[condition:source.find("):", condition) + 2]
        self.assertNotIn("protect-tests", scope)
