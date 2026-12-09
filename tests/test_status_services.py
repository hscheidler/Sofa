'''Status and runbook checks for the start/health checklist.'''

import unittest
from pathlib import Path

RUNBOOK = Path(__file__).resolve().parents[1] / 'appendix-b-runbook.md'
SECTION = '### Start/health checklist'
BEFORE = '### OpenRouter through LiteLLM'
AFTER = '## Running M1.3'
OPENROUTER_END = 'gateway key, **not** the OpenRouter key.'
ORDERED = [
    'OPENROUTER_API_KEY',
    'Start LiteLLM at `127.0.0.1:4000`',
    '/health/readiness',
    'host.docker.internal:8080',
    '/v1/models',
    'sofa status',
    'strata',
    'litellm',
    'redo that step',
]


class StatusServices(unittest.TestCase):
    def test_runbook_checklist(self):
        text = RUNBOOK.read_text(encoding='utf-8')
        self.assertEqual(text.count(SECTION), 1)
        for anchor in (BEFORE, OPENROUTER_END, AFTER):
            self.assertIn(anchor, text, f'runbook anchor missing: {anchor}')
        section_index = text.index(SECTION)
        self.assertGreater(section_index, text.index(BEFORE))
        self.assertGreater(
            section_index,
            text.index(OPENROUTER_END),
            'checklist must start after the end of the OpenRouter section',
        )
        next_heading = text.index('\n## ', section_index)
        self.assertEqual(text[next_heading + 1:].splitlines()[0], AFTER)
        section = text[section_index:next_heading]
        cursor = -1
        for needle in ORDERED:
            found = section.find(needle, cursor + 1)
            self.assertGreater(found, cursor, f'missing or out of order: {needle}')
            cursor = found
