"""Regression guards for the root README visitor-content contract.

The done criterion pins what a first-time visitor reads first: the five
visitor topics lead ``README.md`` as markdown headings, in this order --
``What this project does``, ``Why it is useful``, ``Getting started``,
``Contributing`` and ``Support`` -- and the operator-facing sections
(``Use it in Chufu``, ``Where files live``, ``Pool models for initial
classification``, ``Daily free budgets``, ``Install from source``) stay
below them. These guards pin that documented contract, never the wording
the current README happens to produce: a README that leads with an
operator section, or drops a visitor heading, must fail here.
"""

import unittest
from pathlib import Path

README = Path(__file__).resolve().parents[2] / "README.md"

VISITOR_HEADINGS = (
    "## What this project does",
    "## Why it is useful",
    "## Getting started",
    "## Contributing",
    "## Support",
)

ABSENT_OPERATOR_HEADINGS = (
    "## Use it in Chufu",
    "## Where files live",
    "## Pool models for initial classification",
    "## Daily free budgets",
)

OPERATOR_HEADINGS = ABSENT_OPERATOR_HEADINGS + (
    "## Install from source",
)


def readme_heading_lines() -> list[tuple[str, int]]:
    """Return every markdown heading line of the root README with its 1-based number.

    Fenced code blocks are skipped: the README's bash blocks carry shell
    comments starting with ``#``, which must never be read as section
    headings, so a visitor heading cannot be spuriously matched or ordered
    against a comment inside a fence.
    """
    headings: list[tuple[str, int]] = []
    in_fence = False
    for number, line in enumerate(README.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence and stripped.startswith("#"):
            headings.append((stripped, number))
    return headings


def heading_number(headings: list[tuple[str, int]], heading: str) -> int:
    for text, number in headings:
        if text == heading:
            return number
    return -1


class RootReadmeVisitorContent(unittest.TestCase):
    def test_the_five_visitor_headings_are_present_and_in_order(self) -> None:
        headings = readme_heading_lines()
        numbers = [heading_number(headings, heading) for heading in VISITOR_HEADINGS]
        for heading, number in zip(VISITOR_HEADINGS, numbers):
            self.assertNotEqual(number, -1, f"visitor heading missing: {heading}")
        self.assertEqual(
            numbers,
            sorted(numbers),
            "the five visitor headings are not in the documented order",
        )

    def test_every_operator_heading_stays_below_the_visitor_block(self) -> None:
        headings = readme_heading_lines()
        numbers = [heading_number(headings, heading) for heading in VISITOR_HEADINGS]
        for heading, number in zip(VISITOR_HEADINGS, numbers):
            self.assertNotEqual(number, -1, f"visitor heading missing: {heading}")
        self.assertEqual(
            numbers,
            sorted(numbers),
            "the five visitor headings are not in the documented order",
        )
        last_visitor = max(numbers)
        for heading in ABSENT_OPERATOR_HEADINGS:
            self.assertEqual(
                heading_number(headings, heading),
                -1,
                f"agent-facing section returned to the root README: {heading}",
            )
        for heading in OPERATOR_HEADINGS:
            number = heading_number(headings, heading)
            if number == -1:
                continue
            self.assertGreater(
                number,
                last_visitor,
                f"operator heading leads the visitor content: {heading}",
            )


if __name__ == "__main__":
    unittest.main()
