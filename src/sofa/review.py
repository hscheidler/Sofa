"""Canonical identity for review findings."""

import hashlib
import json
import re

_LINE_SUFFIX = re.compile(r":\d+(?:-\d+)?(?::\d+)?(?=$|\s)")
# Hex case is not part of the identity: an echoed key folds to the canonical lowercase spelling, so a
# reviewer that upper-cases a stored signature still lands on that key instead of on the digest.
_SHA256 = re.compile(r"^[0-9a-fA-F]{64}$")


def _canonical_text(value):
    return " ".join(str(value or "").lower().split())


def _canonical_location(value):
    return _LINE_SUFFIX.sub("", _canonical_text(value))


def finding_signature(finding):
    """The stable identity of one review finding.

    An explicit 64-hex signature or cause wins, folded to the canonical lowercase hex spelling, so a
    reviewer that echoes a stored key keeps the finding on that key: case and padding are echo noise,
    not a new defect. Otherwise the digest is over attribution, normalized location and normalized
    cause/scenario: line ranges, a line:column suffix and whitespace drift must not make one restated
    defect look new.
    """
    finding = finding if isinstance(finding, dict) else {}
    for field in ("signature", "cause"):
        value = finding.get(field)
        if isinstance(value, str) and _SHA256.fullmatch(value.strip()):
            return value.strip().lower()
    cause = finding.get("cause")
    subject = cause if isinstance(cause, str) and cause.strip() else finding.get("scenario")
    payload = [_canonical_text(finding.get("attribution")),
               _canonical_location(finding.get("location")),
               _canonical_location(subject)]
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


__all__ = ["finding_signature"]
