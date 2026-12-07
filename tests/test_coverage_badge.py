"""Exercise the same coverage-to-badge handoff as CI, entirely offline."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_badge_renderer_is_local_and_preserves_existing_report(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    source = Path(__file__).resolve().parents[1] / "scripts" / "update_coverage_badge.py"
    renderer = scripts / source.name
    shutil.copyfile(source, renderer)
    sample = tmp_path / "sample.py"
    sample.write_text("value = 42\n", encoding="utf-8")
    # An enclosing pytest-cov session must neither supply nor receive this data.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COV_CORE_", "COVERAGE_"))}
    env["COVERAGE_FILE"] = str(tmp_path / ".coverage")
    subprocess.run(
        [sys.executable, "-m", "coverage", "run", str(sample)], cwd=tmp_path, env=env, check=True
    )
    report = tmp_path / "coverage.json"
    report.write_bytes(b"existing report")
    command = [sys.executable, str(renderer)]
    preview = subprocess.check_output([*command, "--dry-run"], cwd=tmp_path, env=env)
    badge = tmp_path / "badge.json"
    subprocess.run([*command, "--output", str(badge)], cwd=tmp_path, env=env, check=True)
    assert (
        json.loads(preview)
        == json.loads(badge.read_bytes())
        == {
            "schemaVersion": 1,
            "label": "coverage",
            "message": "100%",
            "color": "brightgreen",
        }
    )
    assert report.read_bytes() == b"existing report"
