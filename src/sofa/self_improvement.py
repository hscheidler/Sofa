"""Pure aggregation of published retrospective blurbs into internal-enhancement findings.

A retrospective is published as one ``*.retro.jsonl`` payload per step run
(``LocalTraces.publish``, src/sofa/project_planner.py). The findings it carries become work
items only if the same input always yields the same items, so this module keeps no clock, no
store handle and no network grant: a finding is keyed by a hash of its normalized text and a
watermark counts occurrences instead of stamping a time. A timestamp in the key would change on
every pass and re-file the same finding forever - that is the failure the key shape prevents.
"""

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

# The blurb fields that name an actionable inefficiency. The blurb's other fields (fit, notes)
# describe the step run itself and are not work items.
FIELDS = ("missing", "wanted", "friction", "cost", "cheaper")
# Every finding this scan emits is internal-enhancement work: it improves the factory, not the
# product a customer uses.
KIND = "internal-enhancements"
# The blurb writes `none` for "I looked and found nothing"; a blank is the same answer.
PLACEHOLDERS = frozenset({"", "none", "n/a", "na", "unknown"})
TITLE_MAX = 120
BODY_MAX = 1000
_WHITESPACE = re.compile(r"\s+")


def normalize(value: object) -> str:
    """One canonical form per blurb text: whitespace collapsed, lowercased.

    The finding key is built from this form, so a re-published retrospective that differs only in
    wrapping or case must not file a second item.
    """
    return _WHITESPACE.sub(" ", "" if value is None else str(value)).strip().lower()


def finding_key(step: str, field: str, text: str) -> str:
    """The dedupe key: a hash of the fixed parts plus the normalized text, and nothing else.

    ``text`` is already normalized. No timestamp, run id or index enters the key: any of those
    would make an unchanged retrospective produce a new finding on the next pass.
    """
    payload = json.dumps(["2a", KIND, step, field, text], ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _clip(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[:limit]


def _finding(key: str, step: str, field: str, text: str, occurrences: int) -> dict[str, Any]:
    """One bounded finding.

    The blurb text is copied as data into the title and description: it is never executed, never
    formatted into a command and never handed to a shell or a store write.
    """
    description = "Retrospective inefficiency on step %s, field %s (%d occurrence(s) in this scan).\n\n%s" % (
        step, field, occurrences, text)
    return {
        "id": key,
        "kind": KIND,
        "step": step,
        "field": field,
        "title": _clip("%s: %s - %s" % (step, field, text), TITLE_MAX),
        "description": _clip(description, BODY_MAX),
        "occurrences": occurrences,
    }


def scan(retros: Iterable[object], watermarks: Mapping[str, object] | None,
         limit: int) -> dict[str, Any]:
    """Aggregate blurb fields into at most ``limit`` findings, idempotent against ``watermarks``.

    ``retros`` is the retrospective payload's dicts, ``watermarks`` is the mapping a previous scan
    returned (empty on the first pass) and ``limit`` caps the findings one pass may return. Only a
    key whose occurrence count exceeds the recorded watermark is a finding, so replaying an
    unchanged payload returns none and leaves the watermarks as they were. A fresh key gets no
    watermark until it is emitted: when ``limit`` truncates a pass, withheld keys keep their prior
    value and re-emit on a later pass with a larger limit, so a small limit cannot silently lose a
    finding (the flood valve must not become a shredder). A limit that is not a positive integer
    is refused, because ``findings == []`` from a degenerate cap is indistinguishable from
    "nothing new". The call is pure: it reads no store and writes none, so the caller owns filing
    and can retry it.
    """
    counts: dict[str, int] = {}
    detail: dict[str, tuple[str, str, str]] = {}
    for retro in retros:
        if not isinstance(retro, dict):
            continue
        step = normalize(retro.get("step")) or "unknown"
        for field in FIELDS:
            text = normalize(retro.get(field))
            if text in PLACEHOLDERS:
                continue
            key = finding_key(step, field, text)
            counts[key] = counts.get(key, 0) + 1
            detail.setdefault(key, (step, field, text))
    prior: dict[str, int] = {}
    for key, value in (watermarks or {}).items():
        if isinstance(value, int) and not isinstance(value, bool):
            prior[str(key)] = value
    # A degenerate cap used to behave like a successful empty scan while still consuming every
    # counted key: the caller could not tell "nothing new" from "everything swallowed". Refuse it.
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        raise ValueError("scan limit must be a positive integer")
    fresh = sorted((key for key, count in counts.items() if count > prior.get(key, 0)),
                   key=lambda key: (detail[key][0], detail[key][1], key))
    emitted = fresh[:limit]
    findings = [_finding(key, *detail[key], counts[key]) for key in emitted]
    # Advance a watermark only for a key this pass actually returned. Marking every counted key
    # suppressed the keys the cap truncated: their next count never again exceeded the recorded
    # value, so those findings were unfilable forever. A withheld fresh key stays out of the map
    # (or keeps its lower prior value), which is what makes a replay with a larger cap emit it.
    next_watermarks: dict[str, int] = {key: prior[key] for key in sorted(prior)}
    for key in emitted:
        next_watermarks[key] = counts[key]
    return {"findings": findings, "next_watermarks": next_watermarks}
