"""Reproducible micro-benchmarks for the NexusAgent core.

Measures the framework's own overhead — the cost of the layers between
"prompt in" and "answer out" — using the shipped offline DemoProvider, so
no network and no API keys are involved. These are absolute numbers for
this machine; the stable part across machines is the *shape* of the
results (tool-loop overhead vs plain text, memory scaling, streaming
overhead), which is what the numbers are for.

Run:
    python benchmarks/bench.py            # default iteration counts
    python benchmarks/bench.py --quick    # smoke-scale counts

Every scenario is deterministic: the same binary on the same machine
produces the same work per iteration. Results print as a Markdown table
and are documented in docs/BENCHMARKS.md.
"""

from __future__ import annotations

import argparse
import platform
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from nexusagent import (  # noqa: E402
    Agent,
    DemoProvider,
    InMemoryMemory,
    SQLiteMemory,
    ToolExecutor,
)
from nexusagent.memory import ConversationTurn, compose_prompt  # noqa: E402
from nexusagent.tool_factory import create_tool_registry  # noqa: E402


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, round(fraction * (len(ordered) - 1)))
    return ordered[index]


def bench_import(runs: int = 3) -> float:
    """Cold interpreter -> `import nexusagent` seconds (median of `runs`)."""
    samples: list[float] = []
    for _ in range(runs):
        start = time.perf_counter()
        subprocess.run(
            [sys.executable, "-c", "import sys; sys.path.insert(0, 'src'); import nexusagent"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
        )
        samples.append(time.perf_counter() - start)
    return statistics.median(samples)


def bench_text_answer(iterations: int) -> list[float]:
    """agent.run on a knowledge-sheet prompt: no tool call, one provider call."""
    agent = Agent(
        DemoProvider(), tool_registry=create_tool_registry(), tool_executor=ToolExecutor()
    )
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        agent.run("how fast is sound?")
        samples.append((time.perf_counter() - start) * 1000)
    return samples


def bench_tool_loop(iterations: int) -> list[float]:
    """agent.run through the real calculator tool loop (two provider calls)."""
    agent = Agent(
        DemoProvider(), tool_registry=create_tool_registry(), tool_executor=ToolExecutor()
    )
    samples: list[float] = []
    for _ in range(iterations):
        start = time.perf_counter()
        result = agent.run("What is 2+2*3?")
        assert "equals" in result.output
        samples.append((time.perf_counter() - start) * 1000)
    return samples


def bench_streaming(iterations: int) -> list[float]:
    """agent.run with on_delta: word-by-word streaming through the callback."""
    agent = Agent(
        DemoProvider(), tool_registry=create_tool_registry(), tool_executor=ToolExecutor()
    )
    samples: list[float] = []
    for _ in range(iterations):
        deltas = 0

        def on_delta(_delta: object) -> None:
            nonlocal deltas
            deltas += 1

        start = time.perf_counter()
        agent.run("what color is the sky?", on_delta=on_delta)
        samples.append((time.perf_counter() - start) * 1000)
    return samples


def bench_memory(iterations: int) -> tuple[float, float]:
    """InMemoryMemory: record + history retrieval, milliseconds total."""
    memory = InMemoryMemory(max_turns=iterations + 1)
    start = time.perf_counter()
    for i in range(iterations):
        memory.append(ConversationTurn(role="user", text=f"message {i}"))
    record_ms = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    history = memory.history()
    assert len(history) == iterations
    history_ms = (time.perf_counter() - start) * 1000
    return record_ms, history_ms


def bench_sqlite_memory(iterations: int) -> float:
    """SQLiteMemory: record + query against a temp file, total milliseconds."""
    with tempfile.TemporaryDirectory() as tmp:
        memory = SQLiteMemory(str(Path(tmp) / "bench.db"), max_turns=iterations + 1)
        start = time.perf_counter()
        for i in range(iterations):
            memory.append(ConversationTurn(role="user", text=f"message {i}"))
        history = memory.history()
        assert len(history) == iterations
        memory.close()
        return (time.perf_counter() - start) * 1000


def bench_compose_prompt(turns: int) -> float:
    """compose_prompt over a history of `turns` turns (ADR 0012/0014 cost)."""
    history = [
        ConversationTurn(role="user" if i % 2 == 0 else "assistant", text=f"turn {i}")
        for i in range(turns)
    ]
    samples: list[float] = []
    for _ in range(200):
        start = time.perf_counter()
        compose_prompt("current prompt", history)
        samples.append((time.perf_counter() - start) * 1000)
    return statistics.median(samples)


def bench_sqlite_pragma() -> int:
    """Sanity check: SQLite really is queryable SQL (proves the bench runs)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "probe.db"
        con = sqlite3.connect(path)
        con.execute("CREATE TABLE t (v TEXT)")
        con.execute("INSERT INTO t VALUES ('ok')")
        row = con.execute("SELECT v FROM t").fetchone()
        con.close()
        return 0 if row and row[0] == "ok" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--quick", action="store_true", help="smoke-scale iteration counts")
    args = parser.parse_args()

    n_loop = 120 if args.quick else 400
    n_text = 150 if args.quick else 500
    n_mem = 2_000 if args.quick else 10_000
    n_sql = 400 if args.quick else 2_000

    if bench_sqlite_pragma() != 0:
        print("sqlite probe failed")
        return 1

    print("| scenario | iterations | p50 | p95 | mean |")
    print("| --- | --- | --- | --- | --- |")

    import_ms = bench_import()
    print(f"| cold `import nexusagent` | 3 (median) | {import_ms * 1000:.1f} ms | — | — |")

    text = bench_text_answer(n_text)
    print(
        f"| text answer (knowledge sheet) | {n_text} | {_percentile(text, 0.5):.2f} ms"
        f" | {_percentile(text, 0.95):.2f} ms | {statistics.mean(text):.2f} ms |"
    )

    loop = bench_tool_loop(n_loop)
    print(
        f"| tool loop (calculator, 2 provider calls) | {n_loop} | {_percentile(loop, 0.5):.2f} ms"
        f" | {_percentile(loop, 0.95):.2f} ms | {statistics.mean(loop):.2f} ms |"
    )

    stream = bench_streaming(n_loop)
    print(
        f"| streaming (on_delta, ~30 deltas) | {n_loop} | {_percentile(stream, 0.5):.2f} ms"
        f" | {_percentile(stream, 0.95):.2f} ms | {statistics.mean(stream):.2f} ms |"
    )

    record_ms, history_ms = bench_memory(n_mem)
    print(f"| InMemoryMemory record | {n_mem} | {record_ms:.1f} ms total | — | — |")
    print(f"| InMemoryMemory history() | {n_mem} turns | {history_ms:.1f} ms total | — | — |")

    sql_ms = bench_sqlite_memory(n_sql)
    print(f"| SQLiteMemory record+query (tmp file) | {n_sql} | {sql_ms:.1f} ms total | — | — |")

    for turns in (4, 32, 128):
        compose = bench_compose_prompt(turns)
        print(f"| compose_prompt ({turns} turns) | 200 | {compose:.3f} ms | — | — |")

    print()
    print(f"python {platform.python_version()} · {platform.system()} {platform.release()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
