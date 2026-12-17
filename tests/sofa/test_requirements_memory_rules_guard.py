'''Guards for the five memory/decision rules in docs/design/requirements.md section 7.

c3: section 7 keeps the admission test, the decision-record trigger, the
writer rule, the reader rule and the staleness rules.
c8: no memories-ADRs document and no ADR convention is introduced.
'''

import re
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_REQUIREMENTS = _ROOT / 'docs' / 'design' / 'requirements.md'
_DESIGN = _ROOT / 'docs' / 'design'


def _section_7() -> str:
    text = _REQUIREMENTS.read_text(encoding='utf-8')
    start = text.index('## 7. Project Memory')
    end = text.index('## 8. Interfaces', start)
    return text[start:end]


class SectionSevenMemoryRulesGuard(unittest.TestCase):
    '''c3: each rule stays a grep-verifiable promise in section 7.'''

    def test_the_admission_test_rule_stays_in_section_7(self):
        section = _section_7()
        self.assertIn(
            're-derive',
            section,
            'section 7 must keep the admission test: would a fresh agent '
            're-derive the fact from code, and does re-derivation cost more '
            'than the note',
        )

    def test_the_decision_record_trigger_stays_in_section_7(self):
        section = _section_7()
        self.assertIn(
            'design-decisions',
            section,
            'section 7 must keep the decision-record trigger: the record is '
            'a row in the design-decisions note, the argument lives in '
            'docs/design',
        )

    def test_the_writer_rule_stays_in_section_7(self):
        section = _section_7()
        self.assertIn(
            'reviewed like code',
            section,
            'section 7 must keep the writer rule: the agent that found the '
            'fact commits it with code, reviewed like code',
        )

    def test_the_reader_rule_stays_in_section_7(self):
        section = _section_7()
        self.assertIn(
            'humans read',
            section,
            'section 7 must keep the reader rule: agents read the memory, '
            'humans read the generated representation',
        )

    def test_the_staleness_rules_stay_in_section_7(self):
        section = _section_7()
        self.assertIn(
            'expires',
            section,
            'section 7 must keep the staleness rules: each entry carries '
            'source, date and expires',
        )
        self.assertIn(
            'supersedes',
            section,
            'section 7 must keep the staleness rules: expired entries are '
            'filtered on read, corrected via supersedes, and the changing '
            'task updates the note',
        )


class NoAdrConventionGuard(unittest.TestCase):
    '''c8: no new memories document, no ADR convention.'''

    def test_requirements_md_names_no_adr_or_memories_adrs(self):
        text = _REQUIREMENTS.read_text(encoding='utf-8')
        self.assertNotIn(
            'memories-ADRs',
            text,
            'docs/design/requirements.md must not introduce a memories-ADRs '
            'document or convention',
        )
        self.assertIsNone(
            re.search(r'\bADR\b', text),
            'docs/design/requirements.md must not introduce ADR terminology',
        )

    def test_no_memories_adr_file_is_created_under_docs_design(self):
        for path in sorted(_DESIGN.rglob('*')):
            if 'memories-ADRs' not in path.name:
                continue
            self.assertEqual(
                '',
                path.read_text(encoding='utf-8') if path.is_file() else 'dir',
                f'{path} must not be a memories-ADRs document: the rules '
                'live in requirements.md section 7',
            )

    def test_no_adr_convention_leaks_into_sofa_memory_notes(self):
        # c8 second grep leg: docs/design and .sofa/memory share one scope.
        memory = _ROOT / '.sofa' / 'memory'
        if not memory.is_dir():
            return
        for path in sorted(memory.rglob('*')):
            if not path.is_file():
                continue
            text = path.read_text(encoding='utf-8', errors='replace')
            self.assertNotIn(
                'memories-ADRs',
                text,
                f'{path} must not name the memories-ADRs convention: '
                'memory notes follow requirements.md section 7',
            )
            self.assertIsNone(
                re.search(r'\bADR\b', text),
                f'{path} must not introduce ADR terminology: memory notes '
                'follow requirements.md section 7',
            )
