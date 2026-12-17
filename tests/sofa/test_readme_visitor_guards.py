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
    r'^#{1,3} (?:What this project does|Why|Getting started|Contributing|Support)'
)
ROOT_DESIGN_DOC = re.compile(
    r'\]\((?:Requirements|Process%20Definition|Appendix%20B|appendix-b-runbook)[^)]*\.md'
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
        other = [i for i, h in enumerate(headings) if not VISITOR.match(h)]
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
        stale = ROOT_DESIGN_DOC.findall(README.read_text(encoding='utf-8'))
        self.assertEqual(stale, [])


if __name__ == '__main__':
    unittest.main()
