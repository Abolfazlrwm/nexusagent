"""The offline chat REPL (ADR 0018).

``nexusagent chat`` turns the runtime into a terminal conversation: a
read-eval-print loop over the real :class:`~nexusagent.runtime.Runtime`
with the bounded tool loop, conversation memory (ADR 0012) and streaming
(ADR 0009):

    pip install nexusagent-runtime
    nexusagent chat

The default brain is the shipped :class:`~nexusagent.demo_provider.DemoProvider`
(ADR 0016/0017): deterministic, no API keys, no network — math runs the
calculator tool, your name is remembered across turns, and a small fact
sheet answers chess, color and science questions. ``--provider
openai|anthropic|gemini|http|fake`` swaps in a real provider configured
from the same ``NEXUS_*`` environment the one-shot ``nexusagent`` command
reads.

:func:`run_chat_repl` takes the input and output callables, so tests can
drive whole conversations without a terminal.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import replace
from typing import Protocol

import nexusagent
from nexusagent.agent import Agent
from nexusagent.config import Settings
from nexusagent.demo_provider import DemoProvider
from nexusagent.memory import InMemoryMemory, Memory, SQLiteMemory
from nexusagent.runtime import Runtime, create_runtime
from nexusagent.tool_executor import ToolExecutor
from nexusagent.tool_factory import create_tool_registry

__all__ = ["CHAT_MEMORY_TURNS", "PS1", "build_chat_runtime", "run_chat_repl"]

CHAT_MEMORY_TURNS = 16
PS1 = "you> "

_HELP_TEXT = (
    "Commands:\n"
    "  /help     show this help\n"
    "  /history  show the remembered conversation\n"
    "  /reset    clear the conversation memory\n"
    "  /tools    list the registered tools\n"
    "  /exit     leave the chat (also: /quit, Ctrl+D)\n"
    "Ctrl+C while an answer is running cancels that answer; at the prompt it quits."
)

_COMMANDS = frozenset({"/help", "/history", "/reset", "/tools", "/exit", "/quit"})

_GOODBYE = "goodbye — the chat restarts fresh whenever you run `nexusagent chat`."
_INTERRUPTED = "(interrupted — answer cancelled; nothing was remembered)"

_DEMO_LABEL = "the offline demo brain — deterministic, no API keys, no network"


class _OutputFn(Protocol):
    """Anything print-like: takes a string fragment, returns nothing."""

    def __call__(self, text: str) -> None: ...


def _print_output(text: str) -> None:
    print(text, end="", flush=True)


def _chat_memory(memory_path: str | os.PathLike[str] | None) -> Memory:
    if memory_path is None:
        return InMemoryMemory(max_turns=CHAT_MEMORY_TURNS)
    return SQLiteMemory(memory_path, max_turns=CHAT_MEMORY_TURNS)


def build_chat_runtime(
    provider: str | None = None,
    *,
    memory_path: str | os.PathLike[str] | None = None,
) -> tuple[Runtime, str]:
    """Build the chat :class:`Runtime` and a human label for the banner.

    With no ``provider`` the shipped offline demo brain answers — the
    same brain the browser demo uses. With ``--provider NAME`` the
    runtime is built from the ``NEXUS_*`` environment exactly like the
    one-shot command; configuration problems raise ``ValueError`` or
    :class:`~nexusagent.provider.ProviderConfigurationError` before any
    network call. Both paths get a bounded conversation memory so
    follow-up prompts see earlier turns: process-local by default, or a
    :class:`~nexusagent.memory.SQLiteMemory` at ``memory_path`` so the
    conversation survives restarts (``nexusagent chat --memory FILE``).
    The caller owns a persistent memory and should close it when done.
    """
    if provider is None:
        agent = Agent(
            DemoProvider(),
            tool_registry=create_tool_registry(),
            tool_executor=ToolExecutor(),
            memory=_chat_memory(memory_path),
        )
        runtime = Runtime(
            agent,
            tool_registry=agent.tool_registry,
            tool_executor=agent.tool_executor,
        )
        return runtime, _DEMO_LABEL

    settings = replace(Settings.from_env(), provider=provider)
    settings.validate()
    runtime = create_runtime(
        settings,
        tool_registry=create_tool_registry(),
        tool_executor=ToolExecutor(),
        memory=_chat_memory(memory_path),
    )
    return runtime, f"the {provider} provider — configured from the NEXUS_* environment"


def run_chat_repl(
    runtime: Runtime,
    *,
    label: str = _DEMO_LABEL,
    input_fn: Callable[[str], str] = input,
    output_fn: _OutputFn = _print_output,
    ps1: str = PS1,
    stream: bool = True,
) -> None:
    """Read prompts, run them through ``runtime``, print answers.

    Each answer streams word by word through ``on_delta`` (ADR 0009)
    unless ``stream`` is off. ``/help``, ``/history``, ``/reset``,
    ``/tools``, ``/exit`` and ``/quit`` are handled locally, and any other
    single ``/word`` is reported as an unknown command instead of being
    sent to the model. EOF and ``KeyboardInterrupt`` at the prompt end the
    session gracefully; ``KeyboardInterrupt`` while an answer is running
    cancels only that answer (a failed run records nothing in memory) and
    returns to the prompt. The whole conversation lives in the runtime's
    shared memory, so follow-up questions see earlier turns.
    """
    memory = runtime.memory
    persisted_at = memory.path if isinstance(memory, SQLiteMemory) else None
    goodbye = (
        _GOODBYE
        if persisted_at is None
        else f"goodbye — the conversation is saved in {persisted_at}; reopen it with --memory."
    )

    output_fn(f"NexusAgent {nexusagent.__version__} chat — {label}\n")
    if persisted_at is not None and memory is not None and len(memory):
        output_fn(f"Resuming {len(memory)} remembered turns from {persisted_at}.\n")
    output_fn("Type a prompt and press Enter. /help shows commands, /exit quits.\n\n")

    streamed = False

    def _print_delta(delta: str) -> None:
        nonlocal streamed
        streamed = True
        output_fn(delta)

    while True:
        try:
            line = input_fn(ps1).strip()
        except (EOFError, KeyboardInterrupt):
            output_fn(f"\n{goodbye}\n")
            return

        if not line:
            continue

        if line in ("/exit", "/quit"):
            output_fn(f"{goodbye}\n")
            return

        if line == "/help":
            output_fn(f"{_HELP_TEXT}\n\n")
            continue

        if line == "/reset":
            memory = runtime.memory
            if memory is None:
                output_fn("no memory is configured in this session — nothing to reset\n\n")
            else:
                memory.clear()
                output_fn("memory cleared — the conversation starts fresh\n\n")
            continue

        if line == "/history":
            _print_history(runtime.memory, output_fn)
            continue

        if line == "/tools":
            for tool in runtime.list_tools():
                output_fn(f"{tool.name} — {tool.description}\n")
            output_fn("\n")
            continue

        if line.startswith("/") and " " not in line and line not in _COMMANDS:
            output_fn(f"unknown command {line!r} — /help lists the commands\n\n")
            continue

        streamed = False
        try:
            result = runtime.run(line, on_delta=_print_delta if stream else None)
        except KeyboardInterrupt:
            output_fn(f"\n{_INTERRUPTED}\n\n")
            continue
        if streamed:
            output_fn("\n")
        if not result.success:
            output_fn(f"error: {result.output}\n")
        elif not streamed:
            output_fn(f"{result.output}\n")
        output_fn("\n")


def _print_history(memory: Memory | None, output_fn: _OutputFn) -> None:
    """Print the remembered turns, oldest first, one ``role: text`` per line."""
    if memory is None:
        output_fn("no memory is configured in this session\n\n")
        return

    turns = memory.history()
    if not turns:
        output_fn("nothing remembered yet\n\n")
        return

    for turn in turns:
        output_fn(f"{turn.role}: {turn.text}\n")
    output_fn("\n")
