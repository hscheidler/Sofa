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
        self.calls.append({"url": url, "body": body, "method": kwargs.get("method")})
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
        before = len(capture.calls)
        for bad_number in (0, -1, 7.5, "7", None):
            with self.assertRaises(ValueError):
                with install(forge, capture):
                    forge.close(API, TOKEN, bad_number, "r")
        self.assertEqual(len(capture.calls), before,
                         "a refused number must never reach the forge")
        boundary = Capture()
        with install(forge, boundary):
            forge.close(API, TOKEN, 1, "ok")
        self.assertTrue(boundary.calls, "a valid PR number must reach the forge")


class Refusal(Exception):
    """The transport's failure signal, as the gateway raises it."""


class Flaky(Capture):
    """A capture that records the attempt, then refuses URLs matching fail_when."""

    def __init__(self, fail_when):
        super().__init__()
        self.fail_when = fail_when

    def __call__(self, url, headers=None, body=None, *args, **kwargs):
        self.calls.append({"url": url, "body": body})
        if self.fail_when(url):
            raise Refusal("forge refused the request: " + url)
        return {}, 200


class StatusRefusal(Capture):
    """A transport that answers a non-2xx status instead of raising.

    The gateway's contract is to raise, but that contract is not this leaf's to
    enforce: a transport that returns the refusal must still make close and
    reopen report failure, or the merge step records a park the forge rejected.
    """

    def __init__(self, fail_when):
        super().__init__()
        self.fail_when = fail_when

    def __call__(self, url, headers=None, body=None, *args, **kwargs):
        self.calls.append({"url": url, "body": body})
        return {}, 403 if self.fail_when(url) else 200


class FailurePropagationGuard(unittest.TestCase):
    """c16: a forge refusal or failure must surface to the caller, never silently
    succeed (finding 513bc9f70a84). The gateway raises on refusal, so close and
    reopen propagate; the reason comment is posted only after the state change
    succeeded, so a failed comment leaves the PR closed without a reason."""

    def test_c16_refused_state_change_propagates_and_blocks_the_comment(self):
        forge = module()
        refused = Flaky(lambda url: "/pulls/" in url)
        with install(forge, refused):
            with self.assertRaises(Refusal):
                forge.close(API, TOKEN, 7, "park it")
        self.assertEqual([c for c in refused.calls if c["url"] == API + "/pulls/7"],
                         [{"url": API + "/pulls/7", "body": {"state": "closed"}}],
                         "the refused state change must have been attempted once")
        self.assertEqual(refused.comments(), [],
                         "no reason comment may follow a refused state change")
        reopen_refused = Flaky(lambda url: "/pulls/" in url)
        with install(forge, reopen_refused):
            with self.assertRaises(Refusal):
                forge.reopen(API, TOKEN, 7)
        self.assertEqual([c for c in reopen_refused.calls if c["url"] == API + "/pulls/7"],
                         [{"url": API + "/pulls/7", "body": {"state": "open"}}])

    def test_c16_failed_reason_post_leaves_the_state_change_done(self):
        forge = module()
        flaky = Flaky(lambda url: "/comments" in url)
        with install(forge, flaky):
            with self.assertRaises(Refusal):
                forge.close(API, TOKEN, 7, "park it")
        state = [c for c in flaky.calls if c["url"] == API + "/pulls/7"]
        self.assertEqual(state, [{"url": API + "/pulls/7", "body": {"state": "closed"}}],
                         "the state change must be applied and first")
        expected_comment = "Sofa closed this pull request without merging. Reason: park it"
        self.assertEqual([c for c in flaky.calls if "/comments" in c["url"]],
                         [{"url": API + "/issues/7/comments", "body": {"body": expected_comment}}],
                         "the failed reason post must have been attempted once")

    def test_c16_refusal_answered_as_status_is_not_reported_as_success(self):
        """c16, second seam shape: the refusal arrives as a status, not a raise.

        src/sofa/gateway.py was not readable here, so the raise cannot be the
        only thing that surfaces a refusal. This pins the returned-status check
        in _send: deleting it turns the park into a silent success.
        """
        forge = module()
        answered = StatusRefusal(lambda url: "/pulls/" in url)
        with install(forge, answered):
            with self.assertRaises(RuntimeError):
                forge.close(API, TOKEN, 7, "park it")
        self.assertEqual([c["url"] for c in answered.calls], [API + "/pulls/7"],
                         "a refused state change must be attempted once, then stop")
        self.assertEqual(answered.comments(), [],
                         "no reason comment may follow a refused state change")
        reopen_answered = StatusRefusal(lambda url: "/pulls/" in url)
        with install(forge, reopen_answered):
            with self.assertRaises(RuntimeError):
                forge.reopen(API, TOKEN, 7)
        self.assertEqual([c["url"] for c in reopen_answered.calls], [API + "/pulls/7"],
                         "a refused reopen must not look replayed")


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
        self.assertEqual(state[0]["method"], "PATCH")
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


class EmptyReasonGuard(unittest.TestCase):
    """c14: an empty or whitespace-only reason must not post a dangling
    "Reason: " suffix; the park comment stays a complete sentence (finding
    24938f45af02)."""

    def test_c14_empty_reason_posts_a_complete_sentence(self):
        forge = module()
        capture = Capture()
        with install(forge, capture):
            forge.close(API, TOKEN, 7)
            forge.close(API, TOKEN, 8, "  \n\t ")
        self.assertEqual(capture.comments(),
                         ["Sofa closed this pull request without merging."] * 2,
                         "an empty reason must omit the Reason clause")
        for comment in capture.comments():
            self.assertFalse(comment.rstrip().endswith(":"),
                             "a park comment must not end with a dangling colon")


class ReasonRenderingGuard(unittest.TestCase):
    """c14: the reason's own markdown link and HTML syntax must reach the forge
    escaped, so the rendered comment cannot carry a forged link (findings
    7d3c0e5f2a9b and f3d9e9ecc5cc)."""

    def test_c14_reason_markup_is_escaped_not_rendered(self):
        forge = module()
        capture = Capture()
        with install(forge, capture):
            forge.close(API, TOKEN, 7, "see [x](https://evil.example) <b>now</b>")
        comment = capture.comments()[0]
        self.assertIn("\\[x\\](https://evil.example)", comment,
                      "link brackets must be escaped, the visible text kept")
        self.assertIn("\\<b\\>", comment, "HTML tags must be escaped")
        self.assertNotIn("[x](", comment,
                         "unescaped link syntax must never reach the forge")
        self.assertNotIn("<b>", comment, "unescaped HTML must never reach the forge")
