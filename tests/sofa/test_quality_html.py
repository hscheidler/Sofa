"""HTML presentation of quality heatmap snapshots and their previous-scan changes."""

import json
import tempfile
import unittest
from pathlib import Path

from sofa.quality_html import main as html_main
from sofa.quality_html import render_html, write_html


def snapshot(*, generated="2026-01-01T00:00:00Z", revision="a" * 40, components=None,
             observations=None, errors=None, scoring=None):
    return {
        "schema": 1,
        "scoring": scoring or {"version": 1, "family_weights": {"implementation": 1.0}},
        "revision": revision,
        "generated_at": generated,
        "component_map": {"origin": "memory", "components": len(components or [])},
        "components": components or [],
        "observations": observations or [],
        "scan": {"errors": errors or [], "skills": {}, "slices": []},
    }


def component(cid, score, rank, *, status="scored", coverage=1.0, paths=None, test_paths=None,
              implementation=10.0):
    return {
        "id": cid,
        "name": cid.title() + (" <script>alert(1)</script>" if cid == "evil" else ""),
        "kind": "module",
        "paths": paths or [f"src/{cid}/**"],
        "test_paths": test_paths or [],
        "size_lines": 120,
        "status": status,
        "score": score,
        "rank": rank,
        "coverage": coverage,
        "families": {
            "implementation": {
                "status": "complete", "relative_score": score, "raw_density": implementation,
                "observations": 3, "files_inspected": 2, "files_total": 2,
                "lines_inspected": 100, "lines_total": 100, "weighted_observations": 2.5,
            },
            "test-reliability": {
                "status": "not_applicable", "relative_score": None, "raw_density": None,
                "observations": 0, "files_inspected": 0, "files_total": 0,
                "lines_inspected": 0, "lines_total": 0, "weighted_observations": 0,
            },
        },
    }


class RenderHtmlTests(unittest.TestCase):
    def test_baseline_renders_self_contained_heatmap_and_escapes_content(self):
        current = snapshot(components=[component("alpha", 72.5, 1), component("evil", 30.0, 2)])
        rendered = render_html(current)
        self.assertTrue(rendered.startswith("<!doctype html>"))
        self.assertIn("Code quality heatmap", rendered)
        self.assertIn("Baseline heatmap", rendered)
        self.assertIn("Baseline scan", rendered)
        self.assertIn("alpha", rendered)
        self.assertIn("Implementation", rendered)
        self.assertIn("72.5", rendered)
        self.assertNotIn("<script>alert(1)</script>", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)
        self.assertIn("not applicable", rendered)
        self.assertIn("self-contained report", rendered)
        self.assertNotIn("http://", rendered)

    def test_changes_since_previous_show_score_rank_status_family_and_presence_deltas(self):
        previous = snapshot(
            generated="2026-01-01T00:00:00Z",
            revision="a" * 40,
            components=[
                component("alpha", 50.0, 2, status="provisional", implementation=20.0),
                component("removed", 40.0, 3),
            ],
        )
        current = snapshot(
            generated="2026-02-01T00:00:00Z",
            revision="b" * 40,
            components=[
                component("alpha", 70.0, 1, status="scored", implementation=10.0),
                component("beta", 20.0, 2, coverage=0.5),
            ],
        )
        rendered = render_html(current, previous)
        self.assertIn("Changes since previous", rendered)
        self.assertIn("+20.00", rendered)
        self.assertIn("delta-good", rendered)
        self.assertIn("delta-bad", rendered)
        self.assertIn("provisional", rendered)
        self.assertIn("New", rendered)
        self.assertIn("Removed", rendered)
        self.assertIn("<code>beta</code>", rendered)
        self.assertIn("<code>removed</code>", rendered)
        self.assertIn("Raw-density changes", rendered)
        self.assertIn("-10.00", rendered)
        self.assertIn("a" * 40, rendered)
        self.assertIn("b" * 40, rendered)
        self.assertNotIn("Baseline heatmap", rendered)

    def test_incompatible_scoring_keeps_presence_changes_but_warns_about_numeric_deltas(self):
        previous = snapshot(scoring={"version": 1, "family_weights": {"implementation": 2.0}},
                            components=[component("old", 50.0, 1)])
        current = snapshot(scoring={"version": 2, "family_weights": {"implementation": 1.0}},
                           components=[component("new", 60.0, 1)])
        rendered = render_html(current, previous)
        self.assertIn("Scoring basis changed", rendered)
        self.assertIn("<code>new</code>", rendered)
        self.assertIn("<code>old</code>", rendered)
        self.assertIn("not comparable", rendered)

    def test_history_trends_and_observations_are_summarized(self):
        first = snapshot(generated="2026-01-01T00:00:00Z", revision="a" * 40,
                         components=[component("alpha", 40.0, 1)])
        second = snapshot(generated="2026-02-01T00:00:00Z", revision="b" * 40,
                          components=[component("alpha", 60.0, 1)])
        current = snapshot(
            generated="2026-03-01T00:00:00Z", revision="c" * 40,
            components=[component("alpha", 80.0, 1)],
            observations=[
                {"family": "implementation", "category": "long-function", "confidence": "high"},
                {"family": "implementation", "category": "long-function", "confidence": "medium"},
                {"family": "architecture", "category": "scattered functionality", "confidence": "low"},
            ],
            errors=[{"component": "alpha", "family": "implementation", "error": "slice failed"}],
        )
        rendered = render_html(current, second, [first, second])
        self.assertIn("<svg", rendered)
        self.assertIn("long-function", rendered)
        self.assertIn("scattered functionality", rendered)
        self.assertIn("slice failed", rendered)
        self.assertIn("3 total observations", rendered)


class WriteHtmlTests(unittest.TestCase):
    def test_writes_report_beside_latest_and_selects_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            qdir = repo / ".sofa" / "quality"
            (qdir / "heatmaps").mkdir(parents=True)
            old = snapshot(generated="2026-01-01T00:00:00Z", revision="a" * 40,
                           components=[component("alpha", 40.0, 2)])
            new = snapshot(generated="2026-02-01T00:00:00Z", revision="b" * 40,
                           components=[component("alpha", 60.0, 1)])
            (qdir / "heatmaps" / "20260101T000000Z-aaaaaaaa.json").write_text(json.dumps(old), encoding="utf-8")
            (qdir / "heatmaps" / "20260201T000000Z-bbbbbbbb.json").write_text(json.dumps(new), encoding="utf-8")
            (qdir / "latest.json").write_text(json.dumps(new), encoding="utf-8")
            output = write_html(repo)
            self.assertEqual(output, qdir / "report.html")
            rendered = output.read_text(encoding="utf-8")
            self.assertIn("+20.00", rendered)
            self.assertIn("Changes since previous", rendered)

    def test_cli_accepts_a_snapshot_file_and_output_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = snapshot(components=[component("alpha", 55.0, 1)])
            source = root / "snapshot.json"
            source.write_text(json.dumps(current), encoding="utf-8")
            output = root / "out" / "heatmap.html"
            self.assertEqual(html_main([str(source), "-o", str(output)]), 0)
            self.assertTrue(output.is_file())
            self.assertIn("alpha", output.read_text(encoding="utf-8"))

    def test_missing_snapshot_is_a_clean_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(html_main([tmp]), 1)


if __name__ == "__main__":
    unittest.main()
