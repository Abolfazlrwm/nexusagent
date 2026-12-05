"""Docs snippets are a contract: every ```python block in README.md and
docs/ must run offline, in order, exactly as printed — unless its first
non-empty line starts with `# illustrative`, which marks a fragment that
only shows a shape or assumes surrounding context (an ABC sketch, a
top-level await inside a narrative, a continuation of prose).

Consecutive runnable blocks in one file share a namespace and execute as
a single script, because guides build on their earlier blocks. The tests
chdir to a tmp dir so snippet side effects (SQLite demo files) never land
in the repository tree. Everything runs against the offline `fake` /
`DemoProvider` / `ScriptedProvider` stack — no network, no API keys.

If CI fails here, the docs lie. Fix the snippet, not the test.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

DOCS_FILES = [
    REPO_ROOT / "README.md",
    *sorted((REPO_ROOT / "docs").rglob("*.md")),
]

FENCE = re.compile(r"```python\n(.*?)```", re.S)


def _runnable_units(text: str) -> list[str]:
    """Merge consecutive un-marked blocks into executable units."""
    units: list[str] = []
    current: list[str] = []
    for block in FENCE.findall(text):
        if block.lstrip().startswith("# illustrative"):
            if current:
                units.append("\n\n".join(current))
                current = []
            continue
        current.append(block.strip())
    if current:
        units.append("\n\n".join(current))
    return units


def _cases() -> list[tuple[str, int, str]]:
    cases: list[tuple[str, int, str]] = []
    for path in DOCS_FILES:
        for index, unit in enumerate(_runnable_units(path.read_text(encoding="utf-8"))):
            cases.append((str(path.relative_to(REPO_ROOT)), index, unit))
    return cases


def test_docs_files_found() -> None:
    """Guard against the glob silently matching nothing."""
    assert len(DOCS_FILES) >= 5
    units = sum(len(_runnable_units(p.read_text(encoding="utf-8"))) for p in DOCS_FILES)
    assert units >= 7, f"expected at least 7 runnable docs units, found {units}"


@pytest.mark.parametrize(
    ("relpath", "unit_index", "script"),
    _cases(),
    ids=[f"{rel}#u{i}" for rel, i, _ in _cases()],
)
def test_docs_snippet_runs(
    relpath: str,
    unit_index: int,
    script: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    namespace: dict[str, object] = {"__name__": "__docs__"}
    exec(compile(script, f"<{relpath} unit {unit_index}>", "exec"), namespace)
