# Architecture

NexusAgent is a small, layered runtime. Each layer may only depend on the
layers below it — and this rule is **enforced by tests**
(`tests/test_architecture.py` parses the source with `ast` and fails on any
upward import), not by convention.

```mermaid
flowchart TB
    subgraph L4["Application / CLI layer"]
        MAIN["main.py (CLI)"]
        APP["application.py"]
        RF["runtime_factory.py"]
        TF["tool_factory.py"]
    end
    subgraph L3["Runtime layer"]
        RT["runtime.py"]
        ART["async_runtime.py"]
    end
    subgraph L2["Agent layer"]
        AG["agent.py"]
        AAG["async_agent.py"]
        ORC["orchestration.py (AgentTeam, ADR 0015)"]
        TE["tool_executor.py"]
        ATE["async_tool_executor.py"]
        TRG["tool_registry.py"]
    end
    subgraph L1["Provider & Tool primitives"]
        PR["provider.py (ABCs, responses, stream types, errors)"]
        APV["async_provider.py (thread bridge)"]
        PV["providers.py (fake, scripted)"]
        HP["http_provider.py (transport: post_json + post_sse + generic wire)"]
        OP["openai_provider.py"]
        ANP["anthropic_provider.py"]
        GNP["gemini_provider.py"]
        TL["tool.py (Tool / AsyncTool ABCs)"]
        MEM["memory.py (ConversationTurn / Memory / InMemoryMemory / SQLiteMemory)"]
        CT["*_tool.py (built-ins)"]
        CF["config.py (Settings)"]
        LG["logging.py"]
    end
    MAIN --> APP --> RF --> RT
    RF --> TF
    RT --> AG
    AG --> TE
    AG --> TRG
    AG --> PR
    TE --> TL
    TRG --> TL
    PV --> PR
    HP --> PR
    OP --> HP
    ANP --> HP
    GNP --> HP
    CT --> TL
    ART --> AAG
    AAG --> ATE
    AAG --> TRG
    AAG --> PR
    ATE --> TL
    ART --> APV
    APV --> PR
```

## Module map

| Module | Responsibility |
| --- | --- |
| `provider.py` | `Provider` ABC (`generate`, `generate_response`, `stream_response`), response types (`TextResponse`, `ToolCallRequest`, `StreamTextDelta`), `ToolSpec`/`ToolResult`, error hierarchy |
| `providers.py` | `FakeProvider` (deterministic, offline) and `ScriptedProvider` (replays a fixed response script) |
| `http_provider.py` | Vendor-neutral HTTP backend speaking the wire format in [`protocol.md`](protocol.md); also hosts the shared `post_json()` and `post_sse()` transports (ADR 0009) with the shared retry/backoff policy for transient failures (ADR 0011) |
| `openai_provider.py` | OpenAI-compatible Chat Completions adapter (OpenAI, Ollama, LM Studio, vLLM, ...) — rehydrates the stateless loop into `messages` (ADR 0005); streams `chat.completion.chunk` SSE deltas (ADR 0009) |
| `anthropic_provider.py` | Anthropic-compatible Messages adapter (Anthropic, gateways, ...) — rehydrates the stateless loop into `tool_use`/`tool_result` blocks (ADR 0007); streams typed SSE events (ADR 0009) |
| `gemini_provider.py` | Gemini adapter (`generateContent` wire format; Gemini and gateways) — rehydrates the stateless loop into `functionCall`/`functionResponse` parts (ADR 0008); streams `:streamGenerateContent?alt=sse` (ADR 0009) |
| `tool.py` | `Tool` ABC (`execute(input) -> str`) and `AsyncTool` ABC (`aexecute`, ADR 0006) |
| `tool_registry.py` | Name → tool mapping; duplicate registration is an error |
| `tool_executor.py` | Runs a tool, wraps failures in `ToolExecutionError` (original class preserved in the message) |
| `agent.py` | Validates input, runs the provider, executes the **bounded tool loop**; composes remembered turns into each run's prompt and records completed exchanges when memory is configured (ADR 0012) |
| `orchestration.py` | Minimal multi-agent orchestration (ADR 0015): `AgentTeam` routes each prompt to one named member `Agent`; `TeamResult` records who answered; `create_provider_router()` builds a router from any `Provider` |
| `async_provider.py` | `SyncProviderAdapter`: runs any sync provider's blocking calls in worker threads under the event loop (ADR 0006) |
| `async_tool_executor.py` | `AsyncToolExecutor`: awaits `AsyncTool` natively, runs sync tools in a worker thread |
| `async_agent.py` | `AsyncAgent`: awaited mirror of the bounded tool loop (ADR 0006); same memory contract as the sync agent (ADR 0012) |
| `async_runtime.py` | `AsyncRuntime` facade + `create_async_runtime()` (ADR 0006) |
| `runtime.py` | Facade over `Agent` (`run`, `execute_tool`, `list_tools`, `memory`) + `create_runtime` |
| `memory.py` | Conversation memory (ADR 0012): `ConversationTurn`, the `Memory` storage ABC, `compose_prompt()`; built-ins `InMemoryMemory` (bounded process-local FIFO) and `SQLiteMemory` (persistent local SQLite file, ADR 0013) |
| `config.py` | `Settings` from `NEXUS_*` env vars; local validation, no network |
| `factory.py` | `create_provider(name, config)` |
| `tool_factory.py` / `runtime_factory.py` / `application.py` | Composition: built-in tools → `Runtime` / `AsyncRuntime` → `create_application_runtime()` / `create_async_application_runtime()` (ADR 0019) |
| `main.py` / `__main__.py` | CLI (`nexusagent ...`, `python -m nexusagent ...`) |
| `logging.py` | `nexusagent`-namespaced logging helpers |

## The tool loop

`Agent.run()` implements the loop (see
[ADR 0002](adr/0002-tool-call-wire-format-and-agent-loop.md)):

1. Advertise available tools to the Provider as `ToolSpec`s.
2. Ask the Provider via `generate_response(prompt, tools, tool_results)`.
3. `TextResponse` → done; return `AgentResult(output, success=True)`.
4. `ToolCallRequest` → execute through registry+executor.
   Failures become error `ToolResult`s (never crash the run).
5. Feed `ToolResult`s back and repeat, bounded by `max_iterations`
   (default 10). Exceeding it returns a failed `AgentResult`.

`AsyncAgent.run()` implements the same loop, awaited, over the
`AsyncProvider` contract — see [ADR 0006](adr/0006-async-execution-model.md).

## Streaming (ADR 0009)

With `Agent.run(input, on_delta=...)` the loop consumes
`Provider.stream_response()` instead of `generate_response()`: the provider
yields zero or more `StreamTextDelta` fragments as text arrives, then the
usual final `ProviderResponse` the loop consumes. `on_delta` fires with
every fragment (including text emitted before a tool request);
`AgentResult.output` still carries only the final answer. The default
`stream_response()` on both ABCs delegates to `generate_response()` and
yields the single complete event, so providers that cannot stream need no
changes and callers that pass no callback see no behavior change. The SSE
parsing lives in the shared `post_sse()` transport next to `post_json()`;
each adapter maps its own wire's delta events onto the contract.

## Design rules

- **Zero runtime dependencies.** Everything above is the standard library
  (`urllib`, `json`, `logging`, `argparse`, `dataclasses`, `asyncio`). See
  [ADR 0003](adr/0003-packaging-and-publishing.md) for the packaging policy.
- **Sync-first with an additive async layer**
  ([ADR 0001](adr/0001-sync-first-core.md),
  [ADR 0006](adr/0006-async-execution-model.md)); no hidden I/O —
  construction, validation and package import never touch the network (also
  enforced by tests that fail if a socket is opened).
- **Immutable data.** Results, configs, specs are frozen dataclasses.
  `Settings`/`ProviderConfig` reprs mask `api_key`.
- **Explicit errors.** Typed exception hierarchy (`ProviderError` →
  `Configuration`/`Request`/`Response`; `ToolExecutionError`); the CLI turns
  them into clean one-line messages.
- **Public API is the package root, and it is stable (ADR 0010).** Since
  1.0, exactly what `nexusagent/__init__.py` exports in `__all__` (42
  names at the time of writing) is the versioned public surface, pinned by
  `tests/test_public_api.py`; SemVer governs it — nothing is renamed,
  moved or removed within major version 1. Vendor wire adapters, the
  built-in demo tools and the internal factories stay off the root and
  may change without notice (the `Tool`/`Provider` ABCs are the
  documented extension points for custom tools and backends).
