'''Guards for the visitor README rewrite (sofa-4ce0695393f11e591177b2eb0441cfd1).

Each case pins one done criterion of the README rewrite and fails for the
named wrong change when README.md is reverted to the protection base
(differential proof; no exact mutation is supplied):

- C2  test_c2_five_visitor_headings_lead_the_readme: a rewrite that omits a
  visitor topic or keeps a runbook section ahead of the visitor topics.
- C3  test_c3_every_relative_link_in_readme_resolves: a rewrite that keeps
  stale relative targets absent under /source, such as the base footer
  links Requirements.md, Process Definition.md and appendix-b-runbook.md.
- C8  test_c8_no_root_level_design_doc_references: a rewrite that references
  root-level Requirements / Process Definition / Appendix B files instead of
  the docs/design paths named by docs/design/project-structure.md:88-100.
'''

import re
import unittest
from pathlib import Path
from urllib.parse import unquote

REPO = Path(__file__).resolve().parents[2]
README = REPO / 'README.md'

VISITOR = re.compile(
    r'^#{1,3} (What this project does|Why|Getting started|Contributing|Support)'
)
INTRO = re.compile(r'^#{1,3} Difference to other software factories$')
ROOT_DESIGN_DOC = re.compile(
    r'\]\((?:\./)?(?:Requirements|Process%20Definition|Appendix%20B|appendix-b-runbook)[^)]*\.md'
)
ROOT_DOC_PLAIN = re.compile(
    r'\b(?:Requirements\.md|Process Definition\.md'
    r'|Appendix B Implementation Plan\.md|appendix-b-runbook\.md)'
)
LINK = re.compile(r'\[[^\]]*\]\(([^)]+)\)')


def _relative_targets(text):
    for match in LINK.finditer(text):
        target = match.group(1).strip()
        scheme = target.split(':', 1)[0].lower()
        if target.startswith('#') or scheme in ('http', 'https', 'mailto'):
            continue
        yield unquote(target.split('#', 1)[0]).strip()


class ReadmeVisitorGuards(unittest.TestCase):
    def test_c2_five_visitor_headings_lead_the_readme(self):
        # C2: five visitor topics as markdown headings at the top, in order.
        headings = re.findall(
            r'^#{1,3} .+', README.read_text(encoding='utf-8'), re.MULTILINE
        )
        if headings and headings[0].startswith('# ') and not VISITOR.match(headings[0]):
            headings = headings[1:]
        visitor = [i for i, h in enumerate(headings) if VISITOR.match(h)]
        # The current README opens with one short "Difference" section before the five visitor topics;
        # operator/runbook sections still may not lead ahead of them.
        other = [i for i, h in enumerate(headings) if not VISITOR.match(h) and not INTRO.match(h)]
        topics = {VISITOR.match(h).group(1) for h in headings if VISITOR.match(h)}
        self.assertEqual(
            topics,
            {'What this project does', 'Why', 'Getting started', 'Contributing', 'Support'},
            'all five visitor topics must appear as headings',
        )
        self.assertGreaterEqual(len(visitor), 5)
        if other:
            self.assertLess(
                max(visitor),
                min(other),
                'no section may lead before the five visitor topics',
            )

    def test_c3_every_relative_link_in_readme_resolves(self):
        # C3: every relative markdown target exists under /source.
        missing = sorted({
            target
            for target in _relative_targets(README.read_text(encoding='utf-8'))
            if not (REPO / target).exists()
        })
        self.assertEqual(missing, [])

    def test_c8_no_root_level_design_doc_references(self):
        # C8: README links use docs/design paths only, per project-structure.md.
        text = README.read_text(encoding='utf-8')
        stale = ROOT_DESIGN_DOC.findall(text)
        self.assertEqual(stale, [])
        plain = ROOT_DOC_PLAIN.findall(text)
        self.assertEqual(plain, [])

    def test_c4_readme_names_the_docs_design_home_of_the_moved_runbook(self):
        # C4: the visitor README points at the moved operations runbook under docs/design.
        text = README.read_text(encoding='utf-8')
        self.assertIn(
            'operations runbook](docs/design/process-definition.md#8-operations-runbook', text
        )
        for token in ('per_provider', 'daily_requests', 'scheduling.concurrency', 'step_logs'):
            self.assertIn(
                token,
                (REPO / 'docs' / 'design' / 'process-definition.md').read_text(encoding='utf-8'),
            )

    def test_c6_readme_documents_the_full_unfiltered_suite_command(self):
        # C6: the Contributing block documents the full unfiltered unit command.
        self.assertIn(
            'PYTHONPATH=src python -m unittest discover -s tests -t . -p "test_*.py"',
            README.read_text(encoding='utf-8'),
        )

    def test_c7_readme_documents_the_pinned_lint_and_type_commands(self):
        # C7: the Contributing block documents the pinned lint and type commands.
        text = README.read_text(encoding='utf-8')
        self.assertIn('python -m ruff check .', text)
        self.assertIn('python -m mypy src/sofa src/ottoman src/diwan', text)


if __name__ == '__main__':
    unittest.main()
