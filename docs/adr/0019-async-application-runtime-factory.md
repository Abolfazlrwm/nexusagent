# ADR 0019 — The async application runtime factory

- Status: accepted
- Date: 2026-12-05
- Relates to: 0006 (async execution model), 0010 (stability)

## Context

The sync quickstart wires the built-in tools for you:
`create_application_runtime()` — through `create_tool_runtime()` — composes
`create_tool_registry()` and a `ToolExecutor`, so
`runtime.execute_tool("calculator", "2 + 3")` and the autonomous loop work
with zero configuration. The async layer (ADR 0006) mirrored the classes
(`AsyncAgent`, `AsyncRuntime`, `AsyncToolExecutor`) but not the convenience
factory: the only async entry point was bare `create_async_runtime()`,
which wires no registry. The async quickstart therefore could not call
`execute_tool()` at all — it raised `AsyncAgent requires a ToolRegistry to
execute tools` — and anyone who followed the sync quickstart into the async
guide hit exactly that wall.

The asymmetry was found by the docs-snippet contract test
(`tests/test_docs_snippets.py`), which executes every runnable docs snippet
in CI: documentation that lies now fails the build.

## Decision

Add `create_async_application_runtime(settings=None)` as the async twin of
`create_application_runtime()`: it composes `create_tool_registry()` and
`AsyncToolExecutor()` and returns an `AsyncRuntime`. It joins the pinned
public root surface (ADR 0010: deliberate addition — the root surface grows
41 → 42 names). `create_async_runtime()` keeps its bare semantics, so
explicit composition stays available for users who bring their own tools.

## Consequences

- The sync and async quickstarts have tool-for-tool parity: same three
  built-in tools, same offline-by-default settings path, executed under the
  event loop.
- The async guide's main example runs truthfully — no illustrative marker
  needed.
- No existing call site changes behavior: `create_async_runtime()` and the
  underlying classes are untouched.
