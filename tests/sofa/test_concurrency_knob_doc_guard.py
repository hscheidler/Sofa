"""Guards for the concurrency-knob table in docs/design/process-definition.md.

The doc-table change edits the ``max_parallel_requests`` row and the prose under
the concurrency-knob table in Process Definition.md section 6. These guards pin
what must not change while that edit happens: the four-column table shape, the
row's citation of ``gateway/strata.yaml`` as the single source of the documented
deployment caps, the enforcement attribution (controller-enforced per-alias
admission, reported as ``route_saturated``), and the profile values the per_provider row documents.

Criterion: C5 (executable check on the full unfiltered suite). Each case
asserts the documented contract, not the pre-change wording of the false
``other deployments 1`` claim, so the guards stay green through the planned
correction and keep failing for a wrong edit afterwards.
"""

import pathlib
import unittest

_DOC = (
    pathlib.Path(__file__).resolve().parents[2]
    / "docs" / "design" / "process-definition.md"
)
_HEADER = "| Knob | Where it is read | Documented value | Enforced today |"
_SEPARATOR = "| --- | --- | --- | --- |"
_ROW_MARKER = "`max_parallel_requests`"
_ROW_SOURCE = "deployment entry in `gateway/strata.yaml`"
_ROW_ENFORCEMENT = "controller-enforced per-alias admission"
_ROW_CAP = "deepseek 8"
_ROW_FALSE_CLAIM = "other deployments 1"
_ROW_CORRECTED_CLAIM = "other catalog routes 8"
_PROVIDER_ROW = (
    "| `per_provider` | `profile.validate_profile` (`sofa/profile.py:83-94`) "
    "| Sofa: strata 4, copilot 1; Chufu 1 | declared and validated only |"
)
_PROSE_PREFIX = "Values are taken from"
_PROSE_CITATIONS = (
    "`Project Configuration/process.sofa.yaml:400-407`",
    "`gateway/strata.yaml:28`",
    "`Project Configuration/process.mvp.yaml:375-379`",
)


def _table_block() -> list[str]:
    """Return the header, separator and data rows of the knob table."""
    lines = _DOC.read_text(encoding="utf-8").splitlines()
    start = lines.index(_HEADER)
    block = [lines[start]]
    for line in lines[start + 1 :]:
        if not line.startswith("|"):
            break
        block.append(line)
    return block


def _prose_paragraph() -> str:
    """Return the documented-values paragraph under the knob table."""
    lines = _DOC.read_text(encoding="utf-8").splitlines()
    for line in lines:
        if line.startswith(_PROSE_PREFIX):
            return line
    raise AssertionError("documented-values paragraph missing")


class ConcurrencyKnobTableGuard(unittest.TestCase):
    """Pin the shape and the contract of the concurrency-knob table."""

    def test_table_keeps_four_columns(self) -> None:
        block = _table_block()
        self.assertEqual(block[0], _HEADER)
        self.assertEqual(block[1], _SEPARATOR)
        for line in block:
            self.assertEqual(
                line.count("|"),
                5,
                f"row lost the four-column shape: {line}",
            )

    def test_max_parallel_requests_row_keeps_gateway_source_and_enforcement(
        self,
    ) -> None:
        block = _table_block()
        row = next((line for line in block if _ROW_MARKER in line), None)
        if row is None:
            self.fail("max_parallel_requests row missing from the knob table")
        self.assertIn(_ROW_SOURCE, row)
        self.assertIn(_ROW_ENFORCEMENT, row)
        self.assertNotIn(_ROW_FALSE_CLAIM, row)
        self.assertIn(_ROW_CORRECTED_CLAIM, row)

    def test_max_parallel_requests_row_names_route_saturated(self) -> None:
        block = _table_block()
        row = next((line for line in block if _ROW_MARKER in line), None)
        if row is None:
            self.fail("max_parallel_requests row missing from the knob table")
        self.assertIn("route_saturated", row)

    def test_row_documents_the_deepseek_cap_and_per_provider_row_keeps_profile_values(
        self,
    ) -> None:
        block = _table_block()
        row = next((line for line in block if _ROW_MARKER in line), None)
        if row is None:
            self.fail("max_parallel_requests row missing from the knob table")
        self.assertIn(_ROW_CAP, row)
        self.assertIn(_PROVIDER_ROW, block)

    def test_prose_keeps_the_source_citations(self) -> None:
        prose = _prose_paragraph()
        for citation in _PROSE_CITATIONS:
            self.assertIn(citation, prose)


if __name__ == "__main__":
    unittest.main()
