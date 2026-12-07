"""Render a shields.io coverage badge from the repository's .coverage file.

Print JSON by default (or with --dry-run); --output FILE writes it to disk.
This renderer has no Git or network access. CI publishes its output separately.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def coverage_percent() -> float:
    """Request JSON on stdout; do not overwrite a developer's coverage.json."""
    report = subprocess.run(
        [sys.executable, "-m", "coverage", "json", "-o", "-"],
        cwd=REPO_ROOT,
        check=True,
        stdout=subprocess.PIPE,
    )
    return float(json.loads(report.stdout)["totals"]["percent_covered"])


def badge_json(percent: float) -> dict:
    """Return the shields.io endpoint payload for a coverage percentage."""
    if percent >= 95:
        color = "brightgreen"
    elif percent >= 90:
        color = "green"
    elif percent >= 75:
        color = "orange"
    else:
        color = "red"

    return {
        "schemaVersion": 1,
        "label": "coverage",
        "message": f"{percent:.0f}%",
        "color": color,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, metavar="FILE", help="write badge JSON to FILE")
    group.add_argument("--dry-run", action="store_true", help="only print JSON (default)")
    args = parser.parse_args()

    payload = json.dumps(badge_json(coverage_percent()))
    if args.output is None:
        print(payload)
    else:
        args.output.write_text(payload + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
