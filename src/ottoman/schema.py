"""The tracker schema.

Attributes and link types are declared here and validated **softly**: unknown attributes
and link types are preserved (so a newer client and an older service never lose data), an
out-of-range value is reported but never rewritten, and removing an attribute is done by
deprecating it, not by deleting stored values. Adding an attribute is always safe.
"""

import json
from pathlib import Path

DEFAULTS = {"schema": 1, "id_prefix": "sofa", "attributes": {}, "link_types": []}


class Schema:
    def __init__(self, data=None):
        self.data = {**DEFAULTS, **(data or {})}

    @property
    def id_prefix(self):
        return self.data.get("id_prefix") or "sofa"

    @property
    def attributes(self):
        return self.data.get("attributes") or {}

    @property
    def link_types(self):
        return tuple(self.data.get("link_types") or ())

    def problems(self, record):
        """Soft validation: report range/required problems, never reject unknown fields."""
        found = []
        for name, spec in self.attributes.items():
            if not isinstance(spec, dict):
                continue
            value = record.get(name)
            if spec.get("required") and value is None:
                found.append(f"missing required attribute: {name}")
            bounds = spec.get("range")
            if value is not None and isinstance(bounds, list) and len(bounds) == 2:
                if isinstance(value, (int, float)) and not bounds[0] <= value <= bounds[1]:
                    found.append(f"{name}={value!r} outside {bounds}")
        if self.link_types:
            for edge in record.get("links") or []:
                kind = edge.get("type") if isinstance(edge, dict) else None
                if kind is not None and kind not in self.link_types:
                    found.append(f"undeclared link type: {kind}")
        return found

    def to_json(self):
        return json.dumps(self.data, indent=2) + "\n"

    @classmethod
    def load(cls, path):
        path = Path(path)
        if not path.is_file():
            return cls()
        return cls(json.loads(path.read_text(encoding="utf-8")))
