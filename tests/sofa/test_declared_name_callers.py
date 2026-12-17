"""Guards for the shared declared-name resolution at its four caller sites (dc-5).

The four callers file_issue, dashboard_context, the report command and
file_followup share project.declared_profile, which refuses a template
declaring neither `profile` nor `planner` naming `profile`; the callers
add no fallback of their own.
These cases pin the caller-visible contract for templates that declare `profile` or
`planner`: the name comes from the template's declared key (profile first, planner
fallback), and the bindings read through it -- the recorded source paths and the
views' project -- come from the profile loaded under that name, never from a
hardcoded fallback.
"""

import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

from sofa.project import dashboard_context, file_issue
from sofa.promote import Promoter
from sofa.storage import Store

OP = dict(model="deepseek/deepseek-v4.1-flash-1017", verifier_model="z-ai/glm-5.3-flash",
          output=16384, input_usd_per_token=2e-8, output_usd_per_token=2e-7,
          verifier_input_usd_per_token=4e-8, verifier_output_usd_per_token=7.8e-8,
          owner="vscode", timeout=900)


def profile_loader(expected, profile):
    """A load_profile double that answers only the name the template declared."""
    def load(*args, **kwargs):
        name = kwargs.get("name")
        if name != expected:
            raise AssertionError("expected load_profile(name=%r), got %r" % (expected, name))
        return (profile, ())
    return load


class CaptureStore:
    """Minimal store double for file_followup: empty list, create captured."""

    def __init__(self):
        self.created = []

    def list(self, *args, **kwargs):
        return []

    def create(self, **kw):
        self.created.append(kw)
        return {"id": "sofa-new", "title": kw["title"]}

    def link(self, *args, **kwargs):
        pass


class FileIssueDeclaredNameTests(unittest.TestCase):
    def file(self, template, loader):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".sofa").mkdir()
            store = Store(repo)

            @contextmanager
            def fake_serving(_repo, _env):
                yield store

            with mock.patch("sofa.project_config.load_workflow", return_value=(None, template, None)), \
                    mock.patch("sofa.profile.load_profile", side_effect=loader), \
                    mock.patch("sofa.project.command", return_value="deadbeef"), \
                    mock.patch("sofa.project.serving", fake_serving):
                made = file_issue(repo, {}, "Title", "Body text")

            return made, store.issue(made["id"])

    def test_file_issue_loads_the_profile_named_by_the_declared_key(self):
        loader = profile_loader("sofa", {"source": {"path": "src/sofa/sofa-bindings"}})
        made, saved = self.file({"profile": "sofa"}, loader)
        self.assertEqual(made["source"], "src/sofa/sofa-bindings")
        self.assertEqual(made["revision"], "deadbeef")
        self.assertEqual(saved["metadata"]["sofa"]["source"]["path"], "src/sofa/sofa-bindings")

    def test_file_issue_prefers_the_profile_key_over_the_planner_key(self):
        loader = profile_loader("sofa", {"source": {"path": "src/sofa/sofa-bindings"}})
        _made, saved = self.file({"profile": "sofa", "planner": "chufu"}, loader)
        self.assertEqual(saved["metadata"]["sofa"]["source"]["path"], "src/sofa/sofa-bindings")


class FileFollowupDeclaredNameTests(unittest.TestCase):
    def test_file_followup_loads_the_profile_named_by_the_declared_key(self):
        loader = profile_loader("chufu", {"source": {"path": "src/sofa/chufu-bindings"}})
        store = CaptureStore()
        w = Promoter(".", ".", store, None, OP, {}, {}, {}, "stamp", "x", None)
        task = {"id": "sofa-1", "title": "T"}
        m = {"impl": {"base": "b" * 40, "pull_request": {"number": 7}}}
        follow = {"attribution": "pre-existing-unrelated", "location": "src/sofa/x.py",
                  "scenario": "s", "expected": "e", "observed": "o",
                  "fix": "Repair the cited file", "severity": "minor"}
        with mock.patch("sofa.project_config.load_workflow", return_value=({}, {"planner": "chufu"}, {})), \
                mock.patch("sofa.profile.load_profile", side_effect=loader):
            got = w.file_followup(task, m, "sig", follow)
        created = next(c for c in store.created if c["external_ref"] == "sofa:review-finding:sig")
        self.assertEqual(got["id"], "sofa-new")
        self.assertEqual(created["metadata"]["sofa"]["source"]["path"], "src/sofa/chufu-bindings")
        self.assertEqual(created["metadata"]["sofa"]["source"]["revision"], "b" * 40)


class DashboardProjectLookupTests(unittest.TestCase):
    def test_dashboard_view_reads_the_project_of_the_loaded_profile(self):
        loader = profile_loader("chufu", {"project": {"name": "Chufu"}})
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "chufu"}, None)), \
                    mock.patch("sofa.profile.load_profile", side_effect=loader):
                project, _ledger, _state = dashboard_context(Path(tmp))
        self.assertEqual(project, {"name": "Chufu"})


class ReportProjectLookupTests(unittest.TestCase):
    def test_report_command_reads_the_project_of_the_loaded_profile(self):
        from sofa import project as project_module

        loader = profile_loader("chufu", {"project": {"name": "Chufu"}})
        captured = {}

        def fake_build(store, ledger, state, project):
            captured["project"] = project
            return {}

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch("sofa.project.project_root", return_value=Path(tmp)), \
                    mock.patch("sofa.project_config.load_workflow", return_value=(None, {"profile": "chufu"}, None)), \
                    mock.patch("sofa.profile.load_profile", side_effect=loader), \
                    mock.patch("sofa.project.serving"), \
                    mock.patch("sofa.report.build", side_effect=fake_build), \
                    mock.patch("sofa.report.render", return_value="report"), \
                    mock.patch("sys.argv", ["sofa", "report"]):
                self.assertEqual(project_module.main(), 0)
        self.assertEqual(captured["project"], {"name": "Chufu"})


if __name__ == "__main__":
    unittest.main()
