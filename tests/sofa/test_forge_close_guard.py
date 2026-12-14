"""Contract guards for the forge close/reopen leaf module (criteria c14 and c16).

Written from the documented contract before src/sofa/forge.py exists. Each
guard fails while the module is missing, fails for the named wrong change,
and stays green only for an implementation that keeps the promise.
"""

import unittest
from contextlib import ExitStack
from unittest import mock

API = "https://forge.example/api/v1/repos/octo/hook"
TOKEN = "tok-123"


class Capture:
    """Recording stand-in for the gateway's local_json transport."""

    def __init__(self):
        self.calls = []

    def __call__(self, url, headers=None, body=None, *args, **kwargs):
        self.calls.append({"url": url, "body": body})
        return {}, 200

    def comments(self):
        return [c["body"]["body"] for c in self.calls
                if isinstance(c["body"], dict)
                and isinstance(c["body"].get("body"), str)]


def module():
    """The implemented leaf module, or a failure naming the missing file."""
    try:
        from sofa import forge
    except ImportError as exc:
        raise AssertionError(
            "src/sofa/forge.py is missing: the close/reopen leaf is not implemented"
        ) from exc
    return forge


def install(forge, capture):
    """Patch the transport seam: the name the module bound, else gateway's."""
    stack = ExitStack()
    if hasattr(forge, "local_json"):
        stack.enter_context(mock.patch.object(forge, "local_json", capture))
    import sofa.gateway as gateway
    stack.enter_context(mock.patch.object(gateway, "local_json", capture))
    return stack


class CloseContractSourceGuard(unittest.TestCase):
    """c14: the untrusted reason is clamped to 500, whitespace-collapsed and
    posted through a fixed template with no host or URL interpolation, and the
    PR number is validated to be an int above zero."""

    def test_c14_close_reason_contract_pins(self):
        forge = module()
        capture = Capture()
        with install(forge, capture):
            forge.close(API, TOKEN, 7, "A" * 600)
            forge.close(API, TOKEN, 7, "B" * 600)
            forge.close(API, TOKEN, 7, "x\n\ty  z\r\nw" * 130)
        self.assertTrue(all(c["url"].startswith(API) for c in capture.calls),
                        "no request may leave the configured api base")
        comments = capture.comments()
        self.assertEqual(len(comments), 3, "close must post the reason as a comment")
        self.assertNotIn("A" * 501, comments[0], "reason is not clamped to 500")
        self.assertNotIn("B" * 501, comments[1], "reason is not clamped to 500")
        for bad in ("\n", "\t", "\r", "  "):
            self.assertNotIn(bad, comments[2], "reason is not whitespace-collapsed")
        skeleton_a = comments[0].replace("A" * 500, "#").replace("A", "#")
        skeleton_b = comments[1].replace("B" * 500, "#").replace("B", "#")
        self.assertEqual(skeleton_a, skeleton_b, "one fixed template only")
        self.assertNotIn("http", skeleton_a, "the fixed template must not add a URL")
        self.assertNotIn("://", skeleton_a, "the fixed template must not add a host")
        for bad_number in (0, -1, 7.5, "7", None):
            with self.assertRaises(Exception):
                forge.close(API, TOKEN, bad_number, "r")
        boundary = Capture()
        with install(forge, boundary):
            forge.close(API, TOKEN, 1, "ok")
        self.assertTrue(boundary.calls, "a valid PR number must reach the forge")


class CloseWireContractGuard(unittest.TestCase):
    """c16: close and reopen send the decided state to /pulls/{n} on the
    configured api base, and no request goes to the merge endpoint."""

    def test_c16_close_and_reopen_send_state_to_pulls_endpoint(self):
        forge = module()
        capture = Capture()
        with install(forge, capture):
            forge.close(API, TOKEN, 7, "close it")
        state = [c for c in capture.calls
                 if isinstance(c["body"], dict) and "state" in c["body"]]
        self.assertEqual(len(state), 1, "close must send exactly one state change")
        self.assertEqual(state[0]["url"], API + "/pulls/7")
        self.assertEqual(state[0]["body"]["state"], "closed")
        self.assertFalse(any("/merge" in c["url"] for c in capture.calls))
        again = Capture()
        with install(forge, again):
            forge.reopen(API, TOKEN, 7)
        sent = [c for c in again.calls
                if isinstance(c["body"], dict) and c["body"].get("state") == "open"
                and c["url"] == API + "/pulls/7"]
        self.assertEqual(len(sent), 1, "reopen must PATCH /pulls/7 with state open")
        self.assertTrue(all(c["url"].startswith(API) for c in again.calls))
        self.assertFalse(any("/merge" in c["url"] for c in again.calls))
