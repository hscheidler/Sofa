"""Subprocess entry point for the monthly quality heatmap compute producer.

The controller launches this module with ``python -I quality_scan.py --scan`` for a scheduled scan
item. It reads the project root from ``SOFA_PROJECT_ROOT`` and runs the same scan pipeline as the
on-demand ``sofa quality scan`` CLI.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Isolated mode (-I) does not prepend the package parent; put this checkout's src/ on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sofa.quality import QualityError, scan_project  # noqa: E402


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--scan" not in argv:
        print("usage: quality_scan.py --scan", file=sys.stderr)
        return 2
    root = os.environ.get("SOFA_PROJECT_ROOT")
    if not root:
        print("quality_scan.py: SOFA_PROJECT_ROOT is unset", file=sys.stderr)
        return 2
    try:
        snapshot = scan_project(Path(root))
    except (QualityError, OSError, ValueError) as exc:
        print(f"quality scan failed: {exc}", file=sys.stderr)
        return 1
    print(f"quality scan complete: {len(snapshot.get('components') or [])} components")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
