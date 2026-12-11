"""Identifier generation.

Ids are the adapter's concern; Sofa treats them as opaque strings and never parses them.
The git-plain-files adapter uses a readable prefix and an unguessable, branch/URL-safe
suffix, so ids cannot be predicted or enumerated.
"""

import base64
import secrets


def new_id(prefix="sofa"):
    token = base64.b32encode(secrets.token_bytes(10)).decode("ascii").rstrip("=").lower()
    return f"{prefix}-{token}"
