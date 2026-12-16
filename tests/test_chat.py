"""The offline chat REPL (ADR 0018): behavior, commands and integration.

``run_chat_repl`` is driven through injected input/output callables, so
every conversation below is deterministic and terminal-free; the CLI
integration test runs the real ``python -m nexusagent chat`` in a
subprocess.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

from nexusagent.agent import Agent
from nexusagent.chat import CHAT_MEMORY_TURNS, PS1, build_chat_runtime, run_chat_repl
from nexusagent.demo_provider import DemoProvider
from nexusagent.memory import InMemoryMemory, SQLiteMemory
from nexusagent.providers import FakeProvider
from nexusagent.runtime import Runtime


class ScriptInput:
    """Scripted stdin: returns lines, raises EOF when exhausted."""

    def __init__(self, lines: list[str]) -> None:
        self.lines = lines
        self.index = 0
        self.prompts: list[str] = []

    def __call__(self, prompt: str = "") -> str:
        self.prompts.append(prompt)
        if self.index >= len(self.lines):
            raise EOFError
        line = self.lines[self.index]
        self.index += 1
        return line


class Capture:
    """Scripted stdout: collects every fragment."""

    def __init__(self) -> None:
        self.chunks: list[str] = []

    def __call__(self, text: str) -> None:
        self.chunks.append(text)

    @property
    def text(self) -> str:
        return "".join(self.chunks)


@pytest.fixture()
def chat_runtime():
    runtime, label = build_chat_runtime()
    return runtime, label


def run_session(lines: list[str], **kwargs: object) -> tuple[Capture, ScriptInput]:
    out = Capture()
    src = ScriptInput(lines)
    run_chat_repl(
        kwargs.pop("runtime"),  # type: ignore[arg-type]
        input_fn=src,  # type: ignore[arg-type]
        output_fn=out,  # type: ignore[arg-type]
        **kwargs,
    )
    return out, src


# -- building the chat runtime ---------------------------------------------


def test_default_chat_runtime_is_the_offline_demo_brain(chat_runtime):
    runtime, label = chat_runtime

    assert isinstance(runtime.agent.provider, DemoProvider)
    assert "offline demo brain" in label
    assert "no API keys" in label


def test_default_chat_memory_is_bounded():
    runtime, _ = build_chat_runtime()
    memory = runtime.memory
    assert isinstance(memory, InMemoryMemory)

    from nexusagent.memory import ConversationTurn

    for i in range(CHAT_MEMORY_TURNS + 5):
        memory.append(ConversationTurn(role="user", text=f"m{i}"))

    assert len(memory.history()) == CHAT_MEMORY_TURNS


def test_provider_flag_builds_the_real_provider_from_env(monkeypatch):
    monkeypatch.setenv("NEXUS_PROVIDER", "openai")
    monkeypatch.setenv("NEXUS_API_KEY", "sk-test")
    monkeypatch.setenv("NEXUS_MODEL", "gpt-test")
    runtime, label = build_chat_runtime("openai")

    assert type(runtime.agent.provider).__name__ == "OpenAIProvider"
    assert "openai provider" in label
    assert isinstance(runtime.memory, InMemoryMemory)


def test_provider_flag_chat_remembers_across_turns(monkeypatch):
    monkeypatch.setenv("NEXUS_PROVIDER", "fake")
    runtime, _ = build_chat_runtime("fake")
    out, _ = run_session(["my name is Sara", "what is my name?", "/exit"], runtime=runtime)

    assert "Sara" in out.text
    memory = runtime.memory
    assert memory is not None
    assert len(memory.history()) == 4  # two completed exchanges


def test_unknown_provider_flag_is_rejected_before_any_network_call():
    with pytest.raises(ValueError, match="Unsupported provider"):
        build_chat_runtime("azure")


# -- banner and the REPL loop ------------------------------------------------


def test_banner_names_the_version_and_the_brain(chat_runtime):
    runtime, label = chat_runtime
    out, _ = run_session(["/exit"], runtime=runtime, label=label)

    assert "offline demo brain" in out.text
    assert "/exit quits" in out.text


def test_math_runs_the_real_tool_loop(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["what is 144 / 12?", "/exit"], runtime=runtime)

    assert "144 / 12 equals 12." in out.text


def test_name_memory_works_across_turns(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["my name is Sara", "what is my name?", "/exit"], runtime=runtime)

    assert "Nice to meet you, Sara!" in out.text
    assert "Your name is Sara" in out.text


def test_streamed_output_still_contains_the_full_answer(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["what is 144 / 12?", "/exit"], runtime=runtime)

    assert "144 / 12 equals 12." in out.text


def test_no_stream_prints_the_whole_answer(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["what is 144 / 12?", "/exit"], runtime=runtime, stream=False)

    assert "144 / 12 equals 12." in out.text


def test_unknown_question_gets_the_fallback(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["explain jazz fusion", "/exit"], runtime=runtime)

    assert "DemoProvider" in out.text


def test_empty_lines_are_ignored_without_provider_calls(chat_runtime):
    runtime, _ = chat_runtime
    calls_before = runtime.agent.provider.calls
    out, src = run_session(["", "   ", "/exit"], runtime=runtime)

    assert runtime.agent.provider.calls == calls_before
    assert len(src.prompts) == 3
    assert "goodbye" in out.text


# -- the commands ------------------------------------------------------------


def test_help_lists_the_commands(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["/help", "/exit"], runtime=runtime)

    assert "/reset" in out.text
    assert "/tools" in out.text
    assert "/exit" in out.text


def test_reset_clears_the_conversation_memory(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(
        ["my name is Sara", "/reset", "what is my name?", "/exit"], runtime=runtime
    )

    assert "memory cleared" in out.text
    assert "don't know" in out.text


def test_reset_without_memory_reports_nothing_to_reset():
    runtime = Runtime(Agent(FakeProvider()))
    out, _ = run_session(["/reset", "/exit"], runtime=runtime)

    assert "nothing to reset" in out.text


def test_tools_lists_the_registered_tools(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["/tools", "/exit"], runtime=runtime)

    assert "calculator" in out.text
    assert "echo" in out.text


def test_exit_quits_without_reading_further_lines(chat_runtime):
    runtime, _ = chat_runtime
    out, src = run_session(["/exit", "SHOULD-NOT-BE-READ"], runtime=runtime)

    assert src.index == 1
    assert "goodbye" in out.text


def test_quit_is_an_alias_of_exit(chat_runtime):
    runtime, _ = chat_runtime
    out, src = run_session(["/quit"], runtime=runtime)

    assert src.index == 1
    assert "goodbye" in out.text


def test_eof_ends_the_session_gracefully(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session([], runtime=runtime)

    assert "goodbye" in out.text


def test_keyboard_interrupt_ends_the_session_gracefully(chat_runtime):
    runtime, _ = chat_runtime

    def interrupting_input(prompt: str = "") -> str:
        raise KeyboardInterrupt

    out = Capture()
    run_chat_repl(runtime, input_fn=interrupting_input, output_fn=out)

    assert "goodbye" in out.text


def test_prompt_is_passed_to_the_input_function(chat_runtime):
    runtime, _ = chat_runtime
    _, src = run_session(["/exit"], runtime=runtime)

    assert src.prompts == [PS1]


# -- CLI integration (the real entrypoint) ------------------------------------


def run_cli_chat(stdin_text: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "nexusagent", "chat", *args],
        input=stdin_text,
        capture_output=True,
        text=True,
        check=False,
        env={
            **{key: value for key, value in os.environ.items() if not key.startswith("NEXUS_")},
            "NEXUS_RETRIES": "0",
        },
    )


def test_cli_chat_help_and_exit_round_trip():
    result = run_cli_chat("/help\n/exit\n")

    assert result.returncode == 0
    assert "/reset" in result.stdout
    assert "goodbye" in result.stdout


def test_cli_chat_no_stream_answers_math():
    result = run_cli_chat("what is 144 / 12?\n/exit\n", "--no-stream")

    assert result.returncode == 0
    assert "144 / 12 equals 12." in result.stdout


def test_cli_chat_unknown_provider_fails_with_a_clear_error():
    result = run_cli_chat("/exit\n", "--provider", "azure")

    assert result.returncode == 1
    assert "Unsupported provider" in result.stderr


# -- /history, unknown commands, cancelling an answer ----------------------


def test_help_lists_history(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["/help", "/exit"], runtime=runtime)

    assert "/history" in out.text


def test_history_shows_the_remembered_turns_oldest_first(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["my name is Sara", "/history", "/exit"], runtime=runtime)

    history = out.text.split("Nice to meet you, Sara!", 1)[1]
    assert "user: my name is Sara\nassistant: Nice to meet you, Sara!" in history


def test_history_on_a_fresh_session_says_nothing_is_remembered(chat_runtime):
    runtime, _ = chat_runtime
    out, _ = run_session(["/history", "/exit"], runtime=runtime)

    assert "nothing remembered yet" in out.text


def test_history_without_memory_reports_it():
    runtime = Runtime(Agent(FakeProvider()))
    out, _ = run_session(["/history", "/exit"], runtime=runtime)

    assert "no memory is configured" in out.text


@pytest.mark.parametrize("typo", ["/hepl", "/exti", "/clear"])
def test_unknown_commands_are_reported_not_sent_to_the_model(chat_runtime, typo):
    runtime, _ = chat_runtime
    provider = runtime.agent.provider
    assert isinstance(provider, DemoProvider)

    out, _ = run_session([typo, "/exit"], runtime=runtime)

    assert f"unknown command {typo!r}" in out.text
    assert provider.calls == 0
    assert len(runtime.memory) == 0  # type: ignore[arg-type]


def test_slash_text_with_spaces_is_still_a_prompt(chat_runtime):
    runtime, _ = chat_runtime
    provider = runtime.agent.provider

    out, _ = run_session(["/ 2 + 3", "/exit"], runtime=runtime)

    assert "unknown command" not in out.text
    assert provider.calls >= 1  # type: ignore[attr-defined]


def test_ctrl_c_during_an_answer_cancels_only_that_answer():
    class SlowProvider(FakeProvider):
        def __init__(self) -> None:
            self.interrupt_next = True

        def generate(self, prompt: str) -> str:
            if self.interrupt_next:
                self.interrupt_next = False
                raise KeyboardInterrupt
            return super().generate(prompt)

    memory = InMemoryMemory()
    runtime = Runtime(Agent(SlowProvider(), memory=memory))

    out, src = run_session(["first question", "second question", "/exit"], runtime=runtime)

    assert "interrupted — answer cancelled" in out.text
    assert "fake response:" in out.text  # the session continued and answered
    assert src.index == 3
    assert [t.text for t in memory.history()] == [
        "second question",
        "fake response: second question",
    ]
    assert "goodbye" in out.text


# -- persistent chat memory (--memory FILE) --------------------------------


def test_memory_path_builds_a_persistent_sqlite_memory(tmp_path):
    runtime, _ = build_chat_runtime(memory_path=tmp_path / "chat.db")

    assert isinstance(runtime.memory, SQLiteMemory)


def test_a_persistent_chat_resumes_in_a_new_runtime(tmp_path):
    db = tmp_path / "chat.db"

    first, _ = build_chat_runtime(memory_path=db)
    out1, _ = run_session(["my name is Sara", "/exit"], runtime=first)
    first.memory.close()  # type: ignore[union-attr]

    second, _ = build_chat_runtime(memory_path=db)
    out2, _ = run_session(["what is my name?", "/exit"], runtime=second)

    assert f"saved in {db}" in out1.text
    assert "Resuming 2 remembered turns" in out2.text
    assert "Your name is Sara" in out2.text


def test_persistent_memory_respects_the_chat_bound(tmp_path):
    runtime, _ = build_chat_runtime(memory_path=tmp_path / "chat.db")
    lines = [f"question {i}" for i in range(CHAT_MEMORY_TURNS)] + ["/exit"]

    run_session(lines, runtime=runtime)

    assert len(runtime.memory) == CHAT_MEMORY_TURNS  # type: ignore[arg-type]


def test_cli_chat_memory_flag_persists_across_processes(tmp_path):
    db = tmp_path / "nested" / "chat.db"

    first = run_cli_chat("my name is Sara\n/exit\n", "--no-stream", "--memory", str(db))
    second = run_cli_chat("what is my name?\n/exit\n", "--no-stream", "--memory", str(db))

    assert first.returncode == 0, first.stderr
    assert second.returncode == 0, second.stderr
    assert "Your name is Sara" in second.stdout
    assert "Resuming 2 remembered turns" in second.stdout


def test_cli_chat_memory_flag_rejects_a_non_database_file_cleanly(tmp_path):
    bogus = tmp_path / "notes.txt"
    bogus.write_text("definitely not sqlite " * 64, encoding="utf-8")

    result = run_cli_chat("/exit\n", "--memory", str(bogus))

    assert result.returncode == 1
    assert "cannot open memory file" in result.stderr
    assert "Traceback" not in result.stderr


def test_main_chat_with_memory_closes_the_database_on_exit(tmp_path, monkeypatch, capsys):
    import io
    import sys

    from nexusagent.main import main

    db = tmp_path / "chat.db"
    closed: list[str] = []
    original_close = SQLiteMemory.close

    def tracking_close(self: SQLiteMemory) -> None:
        closed.append(self.path)
        original_close(self)

    monkeypatch.setattr(SQLiteMemory, "close", tracking_close)
    monkeypatch.setattr(sys, "argv", ["nexusagent", "chat", "--no-stream", "--memory", str(db)])
    monkeypatch.setattr(sys, "stdin", io.StringIO("/exit\n"))

    main()

    assert closed and closed[0] == str(db)
    assert "saved in" in capsys.readouterr().out


def test_main_chat_with_unreadable_memory_exits_cleanly(tmp_path, monkeypatch, capsys):
    import sys

    from nexusagent.main import main

    bogus = tmp_path / "notes.txt"
    bogus.write_bytes(b"definitely not sqlite " * 64)
    monkeypatch.setattr(sys, "argv", ["nexusagent", "chat", "--memory", str(bogus)])

    with pytest.raises(SystemExit) as exc_info:
        main()

    assert exc_info.value.code == 1
    assert "cannot open memory file" in capsys.readouterr().err


def test_offline_persian_chat_streams_resumes_and_resets(tmp_path):
    path = tmp_path / "persian.db"
    first, _ = build_chat_runtime(memory_path=path)
    assert isinstance(first.memory, SQLiteMemory)
    with first.memory:
        out, _ = run_session(["اسم من نازنین است", "۲ \u00d7 (۳ + ۴)", "/exit"], runtime=first)
        assert "نازنین" in out.text and "equals 14." in out.text

    second, _ = build_chat_runtime(memory_path=path)
    assert isinstance(second.memory, SQLiteMemory)
    with second.memory:
        resumed, _ = run_session(["اسم من چیه؟", "/reset", "اسم من چیه؟", "/exit"], runtime=second)
        assert "نازنین" in resumed.text and "نمی‌دانم" in resumed.text
        assert "نازنین" not in str(second.memory.history())
