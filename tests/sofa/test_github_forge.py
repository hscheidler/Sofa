"""GitHub forge support: REST base, auth headers, PR lookup, creation, and merge."""

import unittest
from unittest import mock

from sofa import forge
from sofa.implement import Worker
from sofa.promote import Promoter


GITHUB_REMOTE = {"host": "github.com", "owner": "hscheidler", "repo": "Sofa"}
GITHUB_API = "https://api.github.com/repos/hscheidler/Sofa"


class GitHubForgeHelpersTests(unittest.TestCase):
    def test_api_base_and_headers_follow_github_contract(self):
        self.assertEqual(forge.api_base(GITHUB_REMOTE), GITHUB_API)
        headers = forge.headers(GITHUB_REMOTE, "tok")
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertEqual(headers["Accept"], "application/vnd.github+json")
        self.assertEqual(headers["X-GitHub-Api-Version"], "2022-11-28")
        codeberg = {"host": "codeberg.org", "owner": "o", "repo": "r"}
        self.assertEqual(forge.api_base(codeberg), "https://codeberg.org/api/v1/repos/o/r")
        self.assertEqual(forge.headers(codeberg, "tok")["Authorization"], "token tok")

    def test_close_and_reopen_use_github_patch_with_bearer_auth(self):
        calls = []

        def fake(url, headers, body, timeout, **kwargs):
            calls.append((url, headers, body, kwargs.get("method")))
            return {}, 200

        with mock.patch.object(forge, "local_json", side_effect=fake):
            forge.close(GITHUB_API, "tok", 7, "parked")
            forge.reopen(GITHUB_API, "tok", 7)
        state = [c for c in calls if c[0].endswith("/pulls/7")]
        self.assertEqual([c[2] for c in state], [{"state": "closed"}, {"state": "open"}])
        self.assertTrue(all(c[1]["Authorization"] == "Bearer tok" for c in calls))
        self.assertTrue(all(c[3] == "PATCH" for c in state))

    def test_merge_request_uses_github_put_endpoint(self):
        method, path, payload = forge.merge_request(GITHUB_REMOTE, 9)
        self.assertEqual((method, path), ("PUT", "/pulls/9/merge"))
        self.assertEqual(payload, {"merge_method": "merge"})
        self.assertEqual(forge.pull_list_path(GITHUB_REMOTE, "open"),
                         "/pulls?state=open&per_page=100")
        self.assertIn(409, forge.merge_not_mergeable_codes(GITHUB_REMOTE))


class GitHubWorkerTests(unittest.TestCase):
    def test_find_pull_request_uses_github_pagination_and_bearer_header(self):
        worker = Worker.__new__(Worker)
        worker.remote = lambda: GITHUB_REMOTE
        worker.forge_token = lambda: "tok"
        seen = []

        def fake(url, headers, body, timeout):
            seen.append((url, headers))
            return ([{"number": 12, "head": {"ref": "sofa/task-x"}}]
                    if "page=1" in url else []), {}

        with mock.patch("sofa.implement.local_json", side_effect=fake):
            found = worker.find_pull_request("sofa/task-x")
        self.assertEqual(found["number"], 12)
        self.assertIn("per_page=100", seen[0][0])
        self.assertNotIn("limit=50", seen[0][0])
        self.assertEqual(seen[0][1]["Authorization"], "Bearer tok")

    def test_push_and_open_creates_github_pull_request_with_bearer_auth(self):
        worker = Worker.__new__(Worker)
        worker.op = {}
        worker.publish_branch = lambda *args, **kwargs: None
        worker.remote = lambda: GITHUB_REMOTE
        worker.forge_token = lambda: "tok"
        worker.review_body = lambda task, m: "body"
        calls = []

        def fake(url, headers, body, timeout):
            calls.append((url, headers, body))
            return {"number": 22, "html_url": "https://github.com/hscheidler/Sofa/pull/22"}, {}

        m = {"impl": {"branch": "sofa/task-1", "base": "a" * 40}}
        with mock.patch("sofa.implement.local_json", side_effect=fake):
            info = worker.push_and_open({"id": "sofa-1", "title": "Fix it"}, m, "tree", "b" * 40)
        self.assertEqual((info["opened"], info["number"]), (True, 22))
        self.assertEqual(calls[0][0], GITHUB_API + "/pulls")
        self.assertEqual(calls[0][1]["Authorization"], "Bearer tok")
        self.assertEqual(calls[0][2]["head"], "sofa/task-1")


class GitHubPromoterTests(unittest.TestCase):
    def test_promoter_api_base_follows_the_remote_forge(self):
        p = Promoter.__new__(Promoter)
        self.assertEqual(p.api(GITHUB_REMOTE), GITHUB_API)
        codeberg = {"host": "codeberg.org", "owner": "o", "repo": "r"}
        self.assertEqual(p.api(codeberg), "https://codeberg.org/api/v1/repos/o/r")

    def test_pull_request_state_uses_github_api_and_bearer_auth(self):
        p = Promoter.__new__(Promoter)
        p.remote = lambda: GITHUB_REMOTE
        p.forge_token = lambda: "tok"
        calls = []

        def fake(url, headers, body, timeout):
            calls.append((url, headers))
            return {"state": "open"}, {}

        with mock.patch("sofa.promote.local_json", side_effect=fake):
            self.assertEqual(p.pull_request_state(12), {"state": "open"})
        self.assertEqual(calls[0][0], GITHUB_API + "/pulls/12")
        self.assertEqual(calls[0][1]["Authorization"], "Bearer tok")

    def test_merge_pull_request_uses_github_put(self):
        p = Promoter.__new__(Promoter)
        p.remote = lambda: GITHUB_REMOTE
        p.forge_token = lambda: "tok"
        p.log = lambda *a, **k: None
        calls = []

        def fake(url, headers, body, timeout, **kwargs):
            calls.append((url, headers, body, kwargs.get("method")))
            return {"message": "merged"}, {}

        with mock.patch("sofa.promote.local_json", side_effect=fake):
            self.assertTrue(p.merge_pull_request({"id": "sofa-1"}, 12))
        self.assertEqual(calls[0][0], GITHUB_API + "/pulls/12/merge")
        self.assertEqual(calls[0][1]["Authorization"], "Bearer tok")
        self.assertEqual(calls[0][2], {"merge_method": "merge"})
        self.assertEqual(calls[0][3], "PUT")


class GitHubControllerSyncTests(unittest.TestCase):
    def test_sync_uses_github_list_endpoint_and_reads_merged_at(self):
        import tempfile
        from pathlib import Path
        from sofa import controller
        from sofa.storage import Store

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".git").mkdir()
            store = Store(root)
            created = store.create(
                title="fixture", description="fixture", issue_type="chore", labels=["sofa:q-pull-request"],
                metadata={"sofa": {"impl": {"pull_request": {"number": 5, "state": "open"}}}})
            state = root / "state"
            state.mkdir()
            (state / "operator.json").write_text("{}")
            c = controller.Controller.__new__(controller.Controller)
            c.repo = root
            c.pr_sync_at = 0
            calls = []

            def fake_json(url, headers, body, timeout):
                calls.append(url)
                return [{"number": 5, "state": "closed",
                         "merged_at": "2026-12-27T00:00:00Z"}], {}

            with mock.patch("sofa.project_config.state_dir", return_value=state), \
                    mock.patch.object(forge, "remote", return_value=GITHUB_REMOTE), \
                    mock.patch.object(forge, "forge_token", return_value="tok"), \
                    mock.patch("sofa.gateway.local_json", fake_json), \
                    mock.patch.object(controller, "activity"):
                c.maybe_sync_pull_request_states(store)
            pr = store.issue(created["id"])["metadata"]["sofa"]["impl"]["pull_request"]
            self.assertEqual(pr["state"], "merged")
            self.assertEqual(calls, [GITHUB_API + "/pulls?state=all&per_page=100&page=1"])


if __name__ == "__main__":
    unittest.main()
