# Benchmarks

Reproducible micro-benchmarks for the NexusAgent core: the framework's own
overhead between "prompt in" and "answer out". The runner lives at
[`benchmarks/bench.py`](../benchmarks/bench.py), uses only the standard
library plus the installed package, and needs **no network and no API keys**.

## What is measured (and what is not)

These numbers measure the *framework* — the bounded tool loop, the provider
abstraction, memory backends, prompt composition and streaming plumbing —
driven by the deterministic offline `DemoProvider` (ADR 0016).

They deliberately do **not** measure LLM latency. A real provider call
dominates any real workload by orders of magnitude; what these numbers
establish is that the framework itself adds effectively nothing to it.

## How to reproduce

```bash
git clone https://github.com/Abolfazlrwm/nexusagent && cd nexusagent
pip install -e .
python benchmarks/bench.py          # full iteration counts (~30 s)
python benchmarks/bench.py --quick  # smoke-scale counts (~5 s)
```

The output is the Markdown table below (machine-dependent absolute values).

## Results

Measured 2026-11-29 on the maintainer's CI-class Linux container
(`python 3.12.16 · Linux 5.10 x86_64`), defaults iteration counts:

| scenario | iterations | p50 | p95 | mean |
| --- | --- | --- | --- | --- |
| cold `import nexusagent` | 3 (median) | 165.5 ms | — | — |
| text answer (knowledge sheet) | 500 | 0.17 ms | 0.19 ms | 0.18 ms |
| tool loop (calculator, 2 provider calls) | 400 | 0.01 ms | 0.02 ms | 0.02 ms |
| streaming (`on_delta`, ~30 deltas) | 400 | 0.03 ms | 0.03 ms | 0.03 ms |
| `InMemoryMemory` record | 10,000 | 9.3 ms total | — | — |
| `InMemoryMemory.history()` | 10,000 turns | 0.0 ms total | — | — |
| `SQLiteMemory` record+query (tmp file) | 2,000 | 65.5 ms total | — | — |
| `compose_prompt` (4 turns) | 200 | 0.001 ms | — | — |
| `compose_prompt` (32 turns) | 200 | 0.005 ms | — | — |
| `compose_prompt` (128 turns) | 200 | 0.019 ms | — | — |

## Reading the numbers

- **The tool loop is cheaper than a plain-text answer, and that is real.**
  A math prompt matches the arithmetic regex *before* the knowledge sheet is
  consulted, so `DemoProvider` returns a `ToolCallRequest` immediately and
  skips the sheet's ~125 keyword-boundary regex searches; the loop then pays
  one tool execution and one formatting call. The knowledge-sheet answer is
  the more expensive path because it scores all 25 entries — and it is still
  only ~0.2 ms.
- **Streaming overhead is a rounding error.** Splitting an answer into
  ~30 word-level deltas through the `on_delta` callback adds ~0.03 ms —
  SSE transport, not the callback, will cost real integrations anything.
- **Memory scales linearly and stays trivial.** Recording 10,000 turns takes
  9.3 ms (~1 µs per turn); the composed-prompt builder grows linearly from
  0.001 ms at 4 turns to 0.019 ms at 128 turns, so composing history into
  every prompt (ADR 0012/0014) is never a bottleneck.
- **SQLite costs ~33 µs per turn** for record+query round trips against a
  real file — persistence without measurable pressure.
- **Cold import is ~165 ms**, the largest single number, and it is Python
  interpreter startup plus module parsing, not runtime work.

## Limitations

- Absolute values are container-specific; compare *shapes* across machines,
  not milliseconds. `bench.py` prints the environment it ran on.
- All scenarios are single-threaded and deterministic; they do not model
  concurrent agent runs (the async layer is contract-tested separately).
- Nothing here is wired into CI as a performance gate — flaky per-machine
  numbers have no place deciding merges. The benchmarks exist so *you* can
  run them on hardware you care about.
