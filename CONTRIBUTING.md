# Contributing to NexusAgent

Thanks for considering a contribution! This project follows a few simple
rules that keep it healthy. Please read this before opening a pull request.

## How to contribute

1. **Open an issue first** for anything bigger than a typo — describe the
   problem or the feature so we can agree on the approach before code is written.
2. **Fork the repo** and create a topic branch from `main`:
   `git checkout -b feat/my-change`
3. **Make your change** with focused commits (one logical change per commit),
   using [Conventional Commits](https://www.conventionalcommits.org/):
   `feat:`, `fix:`, `docs:`, `chore:`, `ci:`, `test:`, `refactor:`.
4. **Add or update tests** for anything you change. A fix without a test
   that reproduces the bug will likely be asked for one.
5. **Run the checks below locally** and make sure they pass.
6. **Open a pull request** with a short description: what changed, why,
   and how you tested it. CI must be green before merge.

## Project setup & checks

NexusAgent is a small, **zero-runtime-dependency** Python package:

```bash
pip install -e ".[dev]"
python scripts/check.py   # ruff check + ruff format --check + mypy --strict + pytest
```

Individual checks:

```bash
ruff check .                  # lint, including scripts and examples
ruff format --check .         # formatting
mypy                          # strict type check (src/ only)
pytest -q                     # tests with a coverage report
```

The test suite enforces a **coverage floor of 97%** (configured in
`pyproject.toml`). CI tests Python 3.10–3.14 on Linux and 3.13 on Windows,
checks lint and types, and installs the built wheel in a clean environment.

To preview the coverage badge after a local test run, use
`python scripts/update_coverage_badge.py --dry-run`. Rendering the badge
never pushes to Git. Only after the main-branch checks pass does a separate
CI job copy the badge to `gh-pages` and push without force. If the site
changed concurrently, rerun the failed publishing job rather than replacing
its history.

Optional: install the [pre-commit](https://pre-commit.com/) hooks to run the
same checks automatically on every commit:

```bash
pre-commit install
```

## Ground rules

- Keep the public behavior stable unless the issue explicitly calls for a change.
  **Breaking changes to the public API require an ADR** (see below) and explicit
  agreement in the issue/PR.
- Match the existing code style; don't mix reformatting with functional changes.
- The core is kept small on purpose — if your idea needs a big new subsystem,
  open an issue first so we can discuss whether it belongs here.
- New runtime dependencies are effectively frozen: the core is stdlib-only by
  design (see `docs/adr/`). Dev dependencies are fine with justification.
- Keep docs and the README in sync with reality: limitations are documented,
  not hidden.
- **Docs snippets are a contract.** Every ` ```python ` block in README.md and
  `docs/` must run offline, in order, exactly as printed. A fragment that
  only shows a shape or assumes surrounding context starts with
  `# illustrative:` on its first line. The snippet test
  (`tests/test_docs_snippets.py`) executes all of it in CI — a snippet that
  no longer runs fails the build like any other broken code.

## Architecture decision records

Significant decisions (public API shape, new abstractions, protocol formats,
packaging/publishing policy) get a short ADR under `docs/adr/` following the
existing numbering. If your PR changes something a newcomer would later ask
"why is it this way?", it probably deserves one.

## Releases & versioning

Releases follow [SemVer](https://semver.org/): **MAJOR** for breaking
public-API changes, **MINOR** for features, **PATCH** for fixes and
packaging/metadata work. The train is mostly mechanical — `publish.yml` does
the publishing, you do the numbering:

1. **Land the content** on `main` (CI green, notes accumulated under the
   changelog's `[Unreleased]` heading).
2. **Prepare the release commit**: bump `__version__` in
   `src/nexusagent/__init__.py` (the single source of truth —
   `pyproject.toml` reads it, never duplicate), move the `[Unreleased]` notes
   into a dated `## [X.Y.Z]` section, add the compare link at the bottom of
   the changelog, and commit as
   `chore(release): bump version to X.Y.Z`.
3. **Tag and push**: `git tag vX.Y.Z && git push origin main vX.Y.Z`. The
   tag push triggers `Publish to PyPI`, which builds sdist + wheel, runs
   `twine check`, and uploads via Trusted Publishing (OIDC — no tokens live
   in the repo). The same workflow then regenerates the pdoc API reference
   onto `gh-pages` (`/api/`), so the published reference always matches the
   wheel, and the GitHub release is created from the same changelog notes.
4. **Bump the demo mirrors in the same train.** The in-browser demo pins the
   exact version (`micropip.install("nexusagent-runtime==X.Y.Z")`) in both
   the `gh-pages` branch (GitHub Pages) and the Vercel deployment. A wheel
   that PyPI serves but the demo cannot load yet reads as a broken release
   to anyone clicking the badge — so the pin bump is part of the release,
   not an afterthought.
5. **Verify**: `pip index versions nexusagent-runtime` (or the PyPI project
   page) shows the new version, and the demos report the new version in
   their boot status line.

Policy background: ADR 0003 (packaging & publishing), ADR 0010 (1.0 API
stability and the versioning policy).

## Reporting bugs

Use the bug report issue template and include reproduction steps, the
expected behavior, and your environment. The more reproducible the report,
the faster the fix.

## Security issues

Please do **not** open public issues for security problems — see
[SECURITY.md](SECURITY.md) for the private reporting path.
