"""Subprocess entry point for the scheduled quality processes.

The controller launches this module with python -I for run items:
  --scan                 monthly smell scan -> heatmap snapshot and report
  --review project       monthly project-wide review perspectives -> refactoring issues
  --review daily         all perspectives for the next lowest-quality component -> refactoring issues
It reads SOFA_PROJECT_ROOT and uses the same functions as the on-demand CLI.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Isolated mode (-I) does not prepend the package parent; put this checkout's src/ on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sofa.quality import (QualityError, run_daily_review, run_project_review,  # noqa: E402
                          scan_project)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root = os.environ.get("SOFA_PROJECT_ROOT")
    if not root:
        print("quality_scan.py: SOFA_PROJECT_ROOT is unset", file=sys.stderr)
        return 2
    try:
        if "--scan" in argv:
            def progress(message):
                print(f"quality scan: {message}", flush=True)
            scan_project(Path(root), progress=progress)
            return 0
        if "--review" in argv:
            index = argv.index("--review")
            mode = argv[index + 1] if index + 1 < len(argv) else ""
            if mode == "project":
                summary = run_project_review(Path(root))
            elif mode == "daily":
                summary = run_daily_review(Path(root))
            else:
                print("usage: quality_scan.py --scan | --review project|daily", file=sys.stderr)
                return 2
            if mode == "daily" and summary.get("component"):
                print(f"quality daily review complete: component {summary.get('component')}, "
                      f"{len(summary.get('perspectives') or [])} perspectives, "
                      f"{len(summary.get('filed') or [])} filed, "
                      f"{len(summary.get('reused') or [])} reused")
            else:
                print(f"quality {mode} review complete: {len(summary.get('filed') or [])} filed, "
                      f"{len(summary.get('reused') or [])} reused")
            return 0
        print("usage: quality_scan.py --scan | --review project|daily", file=sys.stderr)
        return 2
    except (QualityError, OSError, ValueError) as exc:
        print(f"quality scan failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
