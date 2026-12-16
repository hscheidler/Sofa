"""Guard: the gateway bytes-to-tokens contract text stays truthful.

Carries criterion c7-contract-text-truthful for task
sofa-cc7f5c4a9fa09c447466b816bcfdc39d: the stale bytes claim must never appear
anywhere in src/sofa/gateway.py (comment, docstring or string literal, matching the
criterion's whole-src grep), and the `_window_size` docstring must name the token
estimate. Written from the done criterion, not from a snapshot
of current output. Part of the protected set: implementers may not edit it.
"""

import pathlib
import unittest

GATEWAY = pathlib.Path(__file__).resolve().parents[2] / "src" / "sofa" / "gateway.py"
STALE_BYTES_CLAIM = "ledger books `max_input` in bytes"


def _comment_text(source):
    """Comment bodies with markers stripped, joined with single spaces: survives re-wrapping."""
    return " ".join(
        line.split("#", 1)[1].strip()
        for line in source.splitlines()
        if line.lstrip().startswith("#")
    )


class GatewayContractTextGuard(unittest.TestCase):
    def test_gateway_contract_text_names_tokens_not_bytes(self):
        text = GATEWAY.read_text(encoding="utf-8")
        self.assertNotIn(
            STALE_BYTES_CLAIM, text,
            "bytes contract text is back in gateway.py: the ledger books tokens",
        )
        self.assertNotIn(
            STALE_BYTES_CLAIM, _comment_text(text),
            "bytes contract text is back in a comment: the ledger books tokens, not bytes",
        )
        start = text.index("def _window_size(")
        first = text.index('"""', start)
        second = text.index('"""', first + 3)
        self.assertIn(
            "token estimate", text[first + 3:second],
            "_window_size docstring must name the token estimate",
        )


if __name__ == "__main__":
    unittest.main()
