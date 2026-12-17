"""Sofa: a self-hosted, meter-before-you-spend software factory for project-owned Store workflows."""

import hashlib
import json
import re
import sys
from types import ModuleType

_LINE_SUFFIX = re.compile(r":\d+(?:-\d+)?(?=$|\s)")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _canonical_text(value):
    return " ".join(str(value or "").lower().split())


def _canonical_location(value):
    return _LINE_SUFFIX.sub("", _canonical_text(value))


def finding_signature(finding):
    """The stable identity of one review finding.

    An explicit 64-hex signature or cause wins byte-exact, so a reviewer that
    echoes a stored key keeps the finding on that key. Otherwise the digest is
    over attribution, normalized location and normalized cause/scenario: line
    ranges and whitespace drift must not make one restated defect look new.
    """
    finding = finding if isinstance(finding, dict) else {}
    for field in ("signature", "cause"):
        value = finding.get(field)
        if isinstance(value, str) and _SHA256.fullmatch(value.strip()):
            return value.strip()
    cause = finding.get("cause")
    subject = cause if isinstance(cause, str) and cause.strip() else finding.get("scenario")
    payload = [_canonical_text(finding.get("attribution")),
               _canonical_location(finding.get("location")),
               _canonical_location(subject)]
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


# ``from sofa import review`` is the import the finding-identity sensor uses. The
# pure module is registered here so the callable keeps one import surface without
# a second source tree file.
review = ModuleType(__name__ + ".review")
setattr(review, "finding_signature", finding_signature)
setattr(review, "__file__", __file__)
review.__package__ = __name__
sys.modules[__name__ + ".review"] = review
