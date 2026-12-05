# Concepts

The five nouns of NexusAgent and how they fit together.

## Provider

A `Provider` is the model backend: it receives the conversation state and
produces either text or a tool request.

```python
# illustrative: the Provider ABC shape — see the source for the full contract
class Provider(ABC):
    @abstractmethod
    def generate(self, prompt: str) -> str: ...

    def generate_response(
        self,
        prompt: str,
        *,
        tools: Sequence[ToolSpec] = (),
        tool_results: Sequence[ToolResult] = (),
    ) -> ProviderResponse: ...
```

- `generate()` is the minimal contract — a text answer.
- `generate_response()` is optional to override and may return a
  `TextResponse` or a `ToolCallRequest`. The default implementation wraps
  `generate()`, so **text-only providers need no changes**.
- `stream_response()` (ADR 0009) is optional to override: it yields zero or
  more `StreamTextDelta` fragments as text arrives, then the final
  `ProviderResponse`. The default delegates to `generate_response()` and
  yields the complete answer as one event — providers that cannot stream
  need no changes.
- Built-ins: `FakeProvider` (echoes, offline), `ScriptedProvider` (replays a
  fixed script — great for demos/tests), `HttpProvider` (speaks
  [the wire protocol](protocol.md)).

## Tool

A `Tool` is a small, named capability the agent can execute:

```python
# illustrative: the Tool ABC shape
class Tool(ABC):
    def __init__(self, name: str, description: str) -> None: ...
    @abstractmethod
    def execute(self, input_data: str) -> str: ...
```

Tools take and return plain strings — deliberately primitive, so any model
backend can call them without an argument-marshalling schema. Validation
errors (bad types, empty names) are raised at construction/registration
time, not deep inside a run.

## ToolRegistry & ToolExecutor

- `ToolRegistry` maps names to tools; duplicate registration and unknown
  lookups are explicit errors.
- `ToolExecutor` runs a tool and wraps any failure in `ToolExecutionError`
  (the original error class is preserved in the message, and as `__cause__`).

Together they are the **extension point** for custom tools — see
[the guide](guides/custom-tool.md).

## Agent

The `Agent` owns the run loop:

1. Validate input (must be a non-empty string).
2. Ask the provider for a response, advertising available tools.
3. If the provider requests a tool: run it, collect a `ToolResult`, repeat —
   bounded by `max_iterations` (default 10).
4. Otherwise return an `AgentResult(output, success)`.

`Agent` never calls tools the provider did not ask for, never runs more
iterations than allowed, and never crashes the run on a provider or tool
error — it returns a failed `AgentResult` (or a `ToolResult(is_error=True)`
that the provider can recover from).

With `run(input, on_delta=...)` the loop streams: every text fragment the
provider emits arrives at the callback as it is generated (including text
before a tool request), while the `AgentResult` still carries only the
final answer — see [ADR 0009](adr/0009-streaming-responses.md).

## Runtime

The `Runtime` is the facade most code should hold: `run()`, `execute_tool()`,
`list_tools()`. Construct it via:

- `create_application_runtime(settings=None)` — full setup with the three
  built-in tools; the recommended entry point.
- `create_async_application_runtime(settings=None)` — the async twin: the
  same built-in tools through `AsyncToolExecutor`, under the event loop
  (ADR 0019).
- `create_runtime(settings, tool_registry=None, tool_executor=None,
  memory=None)` — lower-level; tools are attached only if you pass a
  registry/executor; pass `memory=` to enable conversation memory.

## Memory

By default runs are independent — the provider never sees earlier runs.
Pass a `Memory` to opt in (ADR 0012):

```python
from nexusagent import InMemoryMemory, create_runtime

runtime = create_runtime(memory=InMemoryMemory())
runtime.run("My name is Sara")
runtime.run("What is my name?")  # prompt carries the prior exchange
```

Each **successful** run records one `(user, input)` and one
`(assistant, output)` turn — failed runs record nothing, and a run's tool
traffic stays inside the run. On the next run the remembered turns are
composed into the prompt as a transcript (`compose_prompt()`); with an
empty history the prompt is the input byte-for-byte, so configuring
memory never changes a first run.

The built-in `InMemoryMemory` is a bounded process-local FIFO
(`max_turns=100`, oldest evicted first, `clear()` to forget). For history
that outlives the process, `SQLiteMemory(path, max_turns=...)` persists
turns to a local SQLite database file — same FIFO semantics, every
mutation committed immediately, `close()` or a `with` block releases the
connection, and reopening the file resumes the same history (ADR 0013).
Implement the three-method `Memory` ABC (`append`, `history`, `clear`) for a custom
backend. `runtime.memory` exposes the configured instance (`None` when
absent). The provider contract is untouched — memory works with every
provider, sync and async alike.

## Async execution

The async layer (ADR 0006) mirrors every sync contract — nothing is
re-invented, everything is awaited:

- `AsyncAgent` / `AsyncRuntime` / `create_async_application_runtime()`:
  the same bounded tool loop with the same `AgentResult` and error
  semantics, run from a live event loop — with the three built-in tools
  wired, like the sync quickstart (ADR 0019).
- `SyncProviderAdapter`: wraps any sync provider (including `openai`,
  `anthropic`, `gemini` and `http`) so it drives `AsyncAgent`; blocking calls
  run in worker threads via `asyncio.to_thread`, so the loop never stalls.
- `AsyncTool` + `AsyncToolExecutor`: awaited tools; plain sync tools keep
  working alongside them in the same registry.
- Streaming works on both loops: `AsyncAgent.run(..., on_delta=...)`
  consumes the async `stream_response()` contract, and
  `SyncProviderAdapter` bridges a streaming sync provider into the event
  loop one event at a time (worker threads, no new dependencies).

Importing `nexusagent` never starts an event loop; concurrency happens only
inside code you write (`asyncio.run`, web-framework handlers, ...). See the
[async guide](guides/async.md).

## Settings

`Settings` is a frozen dataclass built from `NEXUS_*` environment variables
(`Settings.from_env()`) or constructed directly. `validate()` checks the
combination locally — wrong combinations fail fast, before any network call.
`api_key` never appears in logs or reprs. `retries` (default 2,
`NEXUS_RETRIES`) bounds how often transient HTTP failures — connection
errors, timeouts, 429/5xx — are retried with exponential backoff before
they surface as `ProviderRequestError` (ADR 0011).

## Error taxonomy

| Exception | Raised when |
| --- | --- |
| `ProviderConfigurationError` | endpoint missing, bad timeout, unknown provider name, negative retries |
| `ProviderRequestError` | the HTTP call itself failed (status, connection, timeout) after retries were exhausted (ADR 0011) |
| `ProviderResponseError` | the response was not valid protocol JSON |
| `ToolExecutionError` | a tool's `execute()` raised |
| `ValueError` / `TypeError` | invalid settings/inputs, validated early |

## Public API surface

Since 1.0 the stable public API is exactly what the package root exports:
`nexusagent.__all__` — the Agent/Runtime layers, the factories
(`create_runtime`, `create_async_runtime`, `create_application_runtime`,
`create_async_application_runtime`, `create_provider`), `Settings`, the full
Provider contract and its typed
errors, the Tool layer (`Tool`, `AsyncTool`, `ToolRegistry`,
`ToolExecutor`, `AsyncToolExecutor`), the offline testing providers
(`FakeProvider`, `ScriptedProvider`), `SyncProviderAdapter` and the
conversation-memory classes (`ConversationTurn`, `Memory`,
`InMemoryMemory`, `SQLiteMemory`). Semantic versioning governs it: within major version 1
nothing there is renamed, moved or removed. Vendor wire adapters, the
built-in demo tools and the internal factories stay off the root and are
reached via `create_provider()` / `Settings` / a registry; deep submodule
imports keep working but are not guaranteed. See
[ADR 0010](adr/0010-1.0-api-stability-and-versioning-policy.md).
