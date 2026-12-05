"""The application-level runtime factory used by the CLI and quickstarts."""

from __future__ import annotations

from nexusagent.async_runtime import AsyncRuntime, create_async_runtime
from nexusagent.async_tool_executor import AsyncToolExecutor
from nexusagent.config import Settings
from nexusagent.runtime import Runtime
from nexusagent.runtime_factory import create_tool_runtime
from nexusagent.tool_factory import create_tool_registry

__all__ = [
    "AsyncRuntime",
    "Runtime",
    "create_application_runtime",
    "create_async_application_runtime",
]


def create_application_runtime(settings: Settings | None = None) -> Runtime:
    return create_tool_runtime(settings)


def create_async_application_runtime(settings: Settings | None = None) -> AsyncRuntime:
    """The async twin of :func:`create_application_runtime` (ADR 0019).

    Same built-in tools, same offline-by-default settings path; tool calls
    execute through :class:`nexusagent.async_tool_executor.AsyncToolExecutor`
    under the event loop.
    """
    return create_async_runtime(
        settings,
        tool_registry=create_tool_registry(),
        tool_executor=AsyncToolExecutor(),
    )
