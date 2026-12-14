"""Guards for the research sandbox record.

Task sofa-1dfcffb2a4a2df7e9a38e9a722a21821 is docs-only: the Requirements
Security section must record the research sandbox contract, and the process
profile's sandbox comment must note that research checks may now execute
python. The sentences asserted here are the promised contract, not the
current text; the implementing step adds them verbatim and exactly once.
Both guards are red at base because the record does not exist yet; they are
the C12-doc-recorded acceptance sensors that implement turns green.
"""

from __future__ import annotations

import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_REQUIREMENTS = _ROOT / "docs" / "design" / "requirements.md"
_PROCESS_YAML = _ROOT / "config" / "process" / "process.sofa.yaml"

ISOLATION_SENTENCE = (
    "Research steps run untrusted repository test code inside the existing"
    " bwrap sandbox (unshare-all, no network, cap-drop ALL, prlimit)."
)
GRANT_SENTENCE = (
    "Research steps bind TMPDIR read-write per attempt and grant the venv"
    " interpreter read-only."
)
RISK_SENTENCE = "bwrap 0.12.0 sets no tmpfs size cap, which is an accepted risk."
RECORD_SENTENCES = (ISOLATION_SENTENCE, GRANT_SENTENCE, RISK_SENTENCE)

SANDBOX_COMMENT_NOTE = "# Research checks may now execute python inside the sandbox."

RECORD_MISSING_MESSAGE = (
    "the research sandbox record is missing or incomplete:"
    " docs/design/requirements.md section 6 Security must carry, verbatim:\n"
    + "\n".join(RECORD_SENTENCES)
)


def _record_missing(text: str) -> list[str]:
    return [sentence for sentence in RECORD_SENTENCES if sentence not in text]


class ResearchSandboxRecordGuard(unittest.TestCase):
    """C12-doc-recorded sensors: red until the record exists, green after."""

    def test_requirements_security_records_research_sandbox_contract(self) -> None:
        """The Security section must carry the research sandbox contract."""
        section = self._security_section()
        missing = _record_missing(section)
        if missing:
            self.fail(RECORD_MISSING_MESSAGE + "\nstill missing: " + repr(missing))

    def _security_section(self) -> str:
        text = _REQUIREMENTS.read_text(encoding="utf-8")
        start = text.index("## 6. Security")
        return text[start : text.index("\n## ", start)]

    def test_process_profile_notes_research_checks_may_execute_python(self) -> None:
        """The sandbox comment block must note that research checks run python."""
        text = _PROCESS_YAML.read_text(encoding="utf-8")
        start = text.index("# --- Sandbox")
        block = text[start : text.index("\nsandbox:", start)]
        if SANDBOX_COMMENT_NOTE not in block:
            self.fail(
                "config/process/process.sofa.yaml sandbox comment block must"
                " state, verbatim:\n" + SANDBOX_COMMENT_NOTE
            )
