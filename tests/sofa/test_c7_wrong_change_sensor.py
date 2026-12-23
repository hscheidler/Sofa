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
GUARD_SENTENCE = "Declare each guard by the wrong change it catches"


def prompt_block(source):
    """The protect-tests prompt block that ships guidance to the model.

    Anchored on the guard-shape sentence appended to bundle["prompt"], never on the step name:
    `if step == "protect-tests":` also opens the step-handling branch in apply_model_step,
    where a code comment names the same shape, so a step-name anchor greened on comment text
    and missed a regression of the guidance actually shipped to the protection turn.
    """
    tail = source.find(GUARD_SENTENCE)
    if tail == -1:
        return ""
    head = source.rfind('if step == "protect-tests":', 0, tail)
    # No prompt-building condition before the sentence means the shipped append is gone; a
    # fallback window around the sentence would green on a comment that named the same shape.
    return source[head:tail + 1200] if head != -1 else ""


class WrongChangeSensorTests(unittest.TestCase):
    """The declared-sensor contract the protection prompt and skill must carry."""

    def test_the_skill_declares_wrong_change_and_never_a_preimage(self):
        lowered = SKILL.read_text(encoding="utf-8").lower()
        self.assertIn("declare wrong_change", lowered)
        self.assertIn("never transcribe a preimage", lowered)

    def test_the_protect_prompt_names_the_guard_shape_and_optional_mutation(self):
        block = prompt_block(IMPL.read_text(encoding="utf-8"))
        self.assertNotEqual(block, "", "the protect-tests prompt block no longer states the guard shape")
        self.assertIn('bundle["prompt"] +=', block)
        # Assert on the shipped text, not on a comment: a code comment naming the same shape must
        # never satisfy the sensor while the prompt append has lost its guidance.
        code = "\n".join(line for line in block.splitlines() if not line.strip().startswith("#"))
        self.assertIn("wrong_change", code)
        self.assertIn(GUARD_SENTENCE, code)
        compact = re.sub(r"[\s{}]+", "", code)
        self.assertIn("criterion,path,case,wrong_change", compact)
        self.assertIn("optional", code)
        self.assertIn("fast path", code)

    def test_the_protect_prompt_keeps_the_short_reasoning_guidance(self):
        block = prompt_block(IMPL.read_text(encoding="utf-8"))
        self.assertNotEqual(block, "", "the protect-tests prompt block is missing")
        code = "\n".join(line for line in block.splitlines() if not line.strip().startswith("#"))
        self.assertIn("Keep your reasoning short", code)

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
