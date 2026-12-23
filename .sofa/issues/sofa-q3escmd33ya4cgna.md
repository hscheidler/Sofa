---
schema: 1
id: sofa-q3escmd33ya4cgna
title: 'File as its own item: read the internal subparser loop in src/sofa/project.py;…'
type: chore
created: '2026-12-14T14:28:38Z'
author: sofa
source: null
external_ref: sofa:review-finding:9a0ad5e12dbe02eebfea1c586cf62fe4b1aff9d4f1b21ec3f162187898ecd61b
links:
- type: discovered-from
  target: sofa-d1bab6d1cc03bbf32d3f1809176d8d6e
- type: blocks
  target: sofa-blo2bgrx4gyh4eeh
attachments: []
---

Independently found by the review of sofa-d1bab6d1cc03bbf32d3f1809176d8d6e (pull request #144) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project.py:236-239 (internal subparser registration loop) and :179-180 (metavar literal)
scenario: An operator runs `sofa --help`; argparse lists every registered subparser in the command section while the usage braces name only the ten public commands.
expected: Every subcommand visible in the parent help listing is named by the usage metavar, or internal commands are suppressed from the listing, so usage and listing agree — the same truthfulness class this task fixes for public commands.
observed: Diff context shows `_controller` registered with notify_fd/listener_fd arguments before parse_args (src/sofa/project.py:236-238) and absent from the metavar; whether the loop registers internal parsers with help=argparse.SUPPRESS cannot be determined from the supplied materials, so _controller's listing visibility is unresolved. The omission predates this change and is not altered by it, so it does not hold this pull request.
evidence: Diff context at src/sofa/project.py:236-239; C5 case test_metavar_names_exactly_the_listed_subcommands passes, proving the braces hold exactly the ten documented tokens and nothing else; no guard checks the registered-to-listed direction for internal commands; suite green 693/693 (runner-executed).
suggested fix: File as its own item: read the internal subparser loop in src/sofa/project.py; if internal parsers are help-listed, either register them with help=argparse.SUPPRESS or extend the usage-metavar truth guard to the registered-to-listed direction. Do not widen the public metavar to include _controller.
