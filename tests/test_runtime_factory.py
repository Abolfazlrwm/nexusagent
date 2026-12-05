from nexusagent.config import Settings
from nexusagent.runtime import Runtime
from nexusagent.runtime_factory import create_tool_runtime
from nexusagent.tool_executor import ToolExecutor
from nexusagent.tool_registry import ToolRegistry


def test_create_tool_runtime_returns_a_runtime():
    runtime = create_tool_runtime()

    assert isinstance(runtime, Runtime)


def test_create_tool_runtime_delegates_to_create_runtime(monkeypatch):
    import nexusagent.runtime_factory as runtime_factory_module

    calls = []
    sentinel_runtime = object()

    def spy_create_runtime(settings, tool_registry=None, tool_executor=None):
        calls.append((settings, tool_registry, tool_executor))
        return sentinel_runtime

    monkeypatch.setattr(runtime_factory_module, "create_runtime", spy_create_runtime)

    settings = Settings(provider="fake")
    result = create_tool_runtime(settings)

    assert len(calls) == 1
    passed_settings, passed_registry, passed_executor = calls[0]
    assert passed_settings is settings
    assert isinstance(passed_registry, ToolRegistry)
    assert isinstance(passed_executor, ToolExecutor)
    assert result is sentinel_runtime


def test_create_tool_runtime_configures_expected_tool_names():
    runtime = create_tool_runtime()

    names = [tool.name for tool in runtime.list_tools()]

    assert names == ["echo", "uppercase", "calculator"]


def test_create_tool_runtime_configures_expected_descriptions():
    runtime = create_tool_runtime()

    tools = {tool.name: tool.description for tool in runtime.list_tools()}

    assert tools == {
        "echo": "Returns its input unchanged.",
        "uppercase": "Converts input to uppercase.",
        "calculator": "Performs basic arithmetic operations.",
    }


def test_create_tool_runtime_can_execute_echo():
    runtime = create_tool_runtime()

    result = runtime.execute_tool("echo", "hello world")

    assert result == "hello world"


def test_create_tool_runtime_can_execute_uppercase():
    runtime = create_tool_runtime()

    result = runtime.execute_tool("uppercase", "hello world")

    assert result == "HELLO WORLD"


def test_create_tool_runtime_can_execute_calculator():
    runtime = create_tool_runtime()

    result = runtime.execute_tool("calculator", "2 + 3")

    assert result == "5"


def test_create_tool_runtime_list_tools_preserves_registration_order():
    runtime = create_tool_runtime()

    tools = runtime.list_tools()

    assert [tool.name for tool in tools] == ["echo", "uppercase", "calculator"]


def test_create_tool_runtime_agent_and_runtime_share_same_tool_registry():
    runtime = create_tool_runtime()

    assert runtime.tool_registry is runtime.agent.tool_registry


def test_create_tool_runtime_agent_and_runtime_share_same_tool_executor():
    runtime = create_tool_runtime()

    assert runtime.tool_executor is runtime.agent.tool_executor


def test_create_tool_runtime_two_calls_produce_independent_runtimes():
    runtime1 = create_tool_runtime()
    runtime2 = create_tool_runtime()

    assert runtime1 is not runtime2


def test_create_tool_runtime_two_calls_do_not_share_tool_registry():
    runtime1 = create_tool_runtime()
    runtime2 = create_tool_runtime()

    assert runtime1.tool_registry is not runtime2.tool_registry


def test_create_tool_runtime_two_calls_do_not_share_tool_executor():
    runtime1 = create_tool_runtime()
    runtime2 = create_tool_runtime()

    assert runtime1.tool_executor is not runtime2.tool_executor


def test_create_tool_runtime_two_calls_do_not_share_tool_instances():
    runtime1 = create_tool_runtime()
    runtime2 = create_tool_runtime()

    assert runtime1.tool_registry.get("echo") is not runtime2.tool_registry.get("echo")


def test_create_tool_runtime_mutating_one_runtimes_registry_does_not_affect_another():
    runtime1 = create_tool_runtime()
    runtime2 = create_tool_runtime()

    runtime1.tool_registry.unregister("echo")

    assert [tool.name for tool in runtime1.list_tools()] == ["uppercase", "calculator"]
    assert [tool.name for tool in runtime2.list_tools()] == ["echo", "uppercase", "calculator"]


def test_create_tool_runtime_does_not_execute_any_tool(monkeypatch):
    from nexusagent.calculator_tool import CalculatorTool
    from nexusagent.echo_tool import EchoTool
    from nexusagent.uppercase_tool import UppercaseTool

    def fail_if_called(self, input_data):
        raise AssertionError("create_tool_runtime() must not execute any tool")

    monkeypatch.setattr(EchoTool, "execute", fail_if_called)
    monkeypatch.setattr(UppercaseTool, "execute", fail_if_called)
    monkeypatch.setattr(CalculatorTool, "execute", fail_if_called)

    create_tool_runtime()


def test_create_tool_runtime_does_not_perform_network_access(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("create_tool_runtime() must not perform network access")

    monkeypatch.setattr("socket.socket.connect", fail_if_called)

    create_tool_runtime()


def test_create_tool_runtime_does_not_access_filesystem(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("create_tool_runtime() must not access the filesystem")

    monkeypatch.setattr("builtins.open", fail_if_called)

    create_tool_runtime()


def test_create_tool_runtime_does_not_leak_api_key(monkeypatch, capsys):
    monkeypatch.setenv("NEXUS_API_KEY", "super-secret-value")

    runtime = create_tool_runtime()
    runtime.execute_tool("echo", "hello")

    captured = capsys.readouterr()
    assert "super-secret-value" not in captured.out
    assert "super-secret-value" not in captured.err
    assert "super-secret-value" not in repr(runtime.agent.provider.config)


def test_create_tool_runtime_propagates_settings():
    from nexusagent.config import Settings

    settings = Settings(provider="fake")
    runtime = create_tool_runtime(settings)

    result = runtime.run("hello")

    assert result.success is True
    assert result.output == "fake response: hello"


# --- create_async_application_runtime (ADR 0019): the async twin -------------


def test_create_async_application_runtime_returns_an_async_runtime():
    from nexusagent.application import create_async_application_runtime
    from nexusagent.async_runtime import AsyncRuntime

    runtime = create_async_application_runtime()

    assert isinstance(runtime, AsyncRuntime)


def test_create_async_application_runtime_configures_expected_tool_names():
    from nexusagent.application import create_async_application_runtime

    runtime = create_async_application_runtime()

    assert [tool.name for tool in runtime.list_tools()] == ["echo", "uppercase", "calculator"]


def test_create_async_application_runtime_wires_an_async_tool_executor():
    from nexusagent.application import create_async_application_runtime
    from nexusagent.async_tool_executor import AsyncToolExecutor

    runtime = create_async_application_runtime()

    assert isinstance(runtime.tool_executor, AsyncToolExecutor)
    assert runtime.tool_executor is runtime.agent.tool_executor


def test_create_async_application_runtime_agent_and_runtime_share_same_tool_registry():
    from nexusagent.application import create_async_application_runtime

    runtime = create_async_application_runtime()

    assert runtime.tool_registry is runtime.agent.tool_registry


def test_create_async_application_runtime_can_execute_calculator():
    import asyncio

    from nexusagent.application import create_async_application_runtime

    runtime = create_async_application_runtime()

    assert asyncio.run(runtime.execute_tool("calculator", "2 + 3")) == "5"


def test_create_async_application_runtime_can_execute_echo():
    import asyncio

    from nexusagent.application import create_async_application_runtime

    runtime = create_async_application_runtime()

    assert asyncio.run(runtime.execute_tool("echo", "hello world")) == "hello world"


def test_create_async_application_runtime_can_run_offline():
    import asyncio

    from nexusagent.application import create_async_application_runtime

    runtime = create_async_application_runtime()

    result = asyncio.run(runtime.run("hello"))

    assert result.success is True
    assert result.output == "fake response: hello"


def test_create_async_application_runtime_two_calls_do_not_share_tool_registry():
    from nexusagent.application import create_async_application_runtime

    runtime1 = create_async_application_runtime()
    runtime2 = create_async_application_runtime()

    assert runtime1.tool_registry is not runtime2.tool_registry


def test_create_async_application_runtime_does_not_execute_any_tool(monkeypatch):
    from nexusagent.calculator_tool import CalculatorTool
    from nexusagent.echo_tool import EchoTool
    from nexusagent.uppercase_tool import UppercaseTool

    def fail_if_called(self, input_data):
        raise AssertionError("create_async_application_runtime() must not execute any tool")

    monkeypatch.setattr(EchoTool, "execute", fail_if_called)
    monkeypatch.setattr(UppercaseTool, "execute", fail_if_called)
    monkeypatch.setattr(CalculatorTool, "execute", fail_if_called)

    from nexusagent.application import create_async_application_runtime

    create_async_application_runtime()


def test_create_async_application_runtime_does_not_perform_network_access(monkeypatch):
    from nexusagent.application import create_async_application_runtime

    def fail_if_called(*args, **kwargs):
        raise AssertionError("create_async_application_runtime() must not perform network access")

    monkeypatch.setattr("socket.socket.connect", fail_if_called)

    create_async_application_runtime()
