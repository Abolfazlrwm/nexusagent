import pytest

from nexusagent.calculator_tool import (
    MAX_EXPRESSION_LENGTH,
    MAX_NESTING_DEPTH,
    CalculatorTool,
)
from nexusagent.tool import Tool
from nexusagent.tool_executor import ToolExecutionError, ToolExecutor


def test_calculator_tool_is_a_tool():
    tool = CalculatorTool()

    assert isinstance(tool, Tool)


def test_calculator_tool_has_stable_name():
    tool = CalculatorTool()

    assert tool.name == "calculator"


def test_calculator_tool_has_description():
    tool = CalculatorTool()

    assert tool.description == "Performs basic arithmetic operations."


# --- Addition ---


def test_addition():
    tool = CalculatorTool()

    assert tool.execute("2 + 3") == "5"


# --- Subtraction ---


def test_subtraction():
    tool = CalculatorTool()

    assert tool.execute("10 - 4") == "6"


# --- Multiplication ---


def test_multiplication():
    tool = CalculatorTool()

    assert tool.execute("6 * 7") == "42"


# --- Division ---


def test_division_evenly():
    tool = CalculatorTool()

    assert tool.execute("20 / 5") == "4"


def test_division_fractional_result():
    tool = CalculatorTool()

    assert tool.execute("10 / 4") == "2.5"


# --- Decimal operands ---


def test_decimal_operands():
    tool = CalculatorTool()

    assert tool.execute("2.5 + 1.5") == "4"


# --- Negative numbers ---


def test_negative_left_operand():
    tool = CalculatorTool()

    assert tool.execute("-5 + 2") == "-3"


def test_negative_result():
    tool = CalculatorTool()

    assert tool.execute("2 - 10") == "-8"


# --- Whitespace ---


@pytest.mark.parametrize(
    "expression",
    ["2+3", "2 + 3", "  2 + 3", "2   +   3", "2 + 3  "],
)
def test_whitespace_variants_all_produce_five(expression):
    tool = CalculatorTool()

    assert tool.execute(expression) == "5"


# --- Invalid expressions ---


@pytest.mark.parametrize(
    "expression",
    [
        "hello",
        "2",
        "2 **",
        "2 ^ 3",
        "2 + abc",
        "/ 2",
        "2 /",
        "",
        "   +",
        "2 +",
        "+ 2",
        "* 3",
    ],
)
def test_invalid_expressions_are_rejected(expression):
    tool = CalculatorTool()

    with pytest.raises(ValueError):
        tool.execute(expression)


# --- Chains with standard precedence (v1.9.1) ---


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("2+2*3", "8"),
        ("2 + 3 + 4", "9"),
        ("10 - 4 / 2", "8"),
        ("100 / 5 / 2", "10"),
        ("2 * 3 * 4", "24"),
        ("1.5 + 1.5 * 2", "4.5"),
        ("5-3", "2"),
        ("2 * -3", "-6"),
        ("-5 - -3", "-2"),
        ("2+2*3*4+1", "27"),
    ],
)
def test_chains_evaluate_with_standard_precedence(expression, expected):
    tool = CalculatorTool()

    assert tool.execute(expression) == expected


def test_chain_precedence_multiplication_binds_tighter_than_addition():
    tool = CalculatorTool()

    assert tool.execute("2 + 3 * 4") == "14"
    assert tool.execute("2 * 3 + 4") == "10"


# --- Division by zero ---


def test_division_by_zero_fails_cleanly():
    tool = CalculatorTool()

    with pytest.raises(ZeroDivisionError):
        tool.execute("10 / 0")


# --- Security ---


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os')",
        "eval('1+1')",
        "exec('1+1')",
        "os.system('ls')",
        "2 ** 10",
        "2 ~ 3",
        "abs(2) + 3",
        "(2 + 3) ** 2",
    ],
)
def test_dangerous_expressions_are_rejected_not_evaluated(expression):
    tool = CalculatorTool()

    with pytest.raises(ValueError):
        tool.execute(expression)


def test_calculator_tool_source_does_not_use_eval_or_exec():
    import inspect

    source = inspect.getsource(CalculatorTool)

    assert "eval(" not in source
    assert "exec(" not in source


# --- Statelessness ---


def test_two_executions_are_independent():
    tool = CalculatorTool()

    result1 = tool.execute("2 + 3")
    result2 = tool.execute("10 - 4")

    assert result1 == "5"
    assert result2 == "6"


# --- No external side effects ---


def test_calculator_tool_does_not_perform_network_access(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("CalculatorTool must not perform network access")

    monkeypatch.setattr("socket.socket.connect", fail_if_called)

    tool = CalculatorTool()
    tool.execute("2 + 3")


def test_calculator_tool_does_not_access_filesystem(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("CalculatorTool must not access the filesystem")

    monkeypatch.setattr("builtins.open", fail_if_called)

    tool = CalculatorTool()
    tool.execute("2 + 3")


def test_calculator_tool_works_without_any_nexus_environment_variables(monkeypatch):
    import os

    for key in list(os.environ):
        if key.startswith("NEXUS_"):
            monkeypatch.delenv(key, raising=False)

    tool = CalculatorTool()

    assert tool.execute("2 + 3") == "5"


# --- ToolExecutor compatibility ---


def test_calculator_tool_invalid_expression_is_wrapped_by_tool_executor():
    executor = ToolExecutor()
    tool = CalculatorTool()

    with pytest.raises(ToolExecutionError) as exc_info:
        executor.execute(tool, "hello")

    assert isinstance(exc_info.value.__cause__, ValueError)


def test_calculator_tool_division_by_zero_is_wrapped_by_tool_executor():
    executor = ToolExecutor()
    tool = CalculatorTool()

    with pytest.raises(ToolExecutionError) as exc_info:
        executor.execute(tool, "10 / 0")

    assert isinstance(exc_info.value.__cause__, ZeroDivisionError)


def test_calculator_tool_valid_expression_via_tool_executor():
    executor = ToolExecutor()
    tool = CalculatorTool()

    result = executor.execute(tool, "2 + 3")

    assert result == "5"


# --- Parentheses (grouping) ---


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("(2 + 3)", "5"),
        ("(2 + 3) * 4", "20"),
        ("2 * (3 + 4)", "14"),
        ("((1 + 2) * (3 + 4)) / 7", "3"),
        ("2 * (3 + (4 - 1))", "12"),
        ("-(2 + 3) * 2", "-10"),
        ("-(-(-2)) * 1", "-2"),
        ("10 / (4 - 2)", "5"),
        ("( 1.5 + 0.5 ) * 2", "4"),
    ],
)
def test_parentheses_group_sub_expressions(expression, expected):
    assert CalculatorTool().execute(expression) == expected


@pytest.mark.parametrize("expression", ["(1 + 2", "1 + 2)", ")1 + 2(", "()", "2 * ()", "(2)(3)"])
def test_unbalanced_or_empty_parentheses_are_rejected(expression):
    with pytest.raises(ValueError, match="Invalid expression"):
        CalculatorTool().execute(expression)


def test_division_by_zero_inside_parentheses_fails_cleanly():
    with pytest.raises(ZeroDivisionError):
        CalculatorTool().execute("1 / (2 - 2)")


# --- Resource bounds (untrusted, model-produced input) ---


def test_nesting_up_to_the_limit_is_accepted():
    expression = "(" * MAX_NESTING_DEPTH + "1 + 1" + ")" * MAX_NESTING_DEPTH

    assert CalculatorTool().execute(expression) == "2"


def test_nesting_beyond_the_limit_is_rejected_before_parsing():
    depth = MAX_NESTING_DEPTH + 1
    expression = "(" * depth + "1 + 1" + ")" * depth

    with pytest.raises(ValueError, match="nested too deeply"):
        CalculatorTool().execute(expression)


def test_deep_nesting_attack_never_raises_recursion_error():
    expression = "(" * 5000 + "1 + 1" + ")" * 5000

    with pytest.raises(ValueError):
        CalculatorTool().execute(expression)


def test_long_runs_of_unary_signs_are_folded_without_recursion():
    # Regression: the recursive unary parser raised RecursionError here.
    assert CalculatorTool().execute("-" * 5000 + "1 + 1") == "2"
    assert CalculatorTool().execute("-" * 5001 + "1 + 1") == "0"


def test_expression_at_the_length_limit_is_accepted():
    pairs = (MAX_EXPRESSION_LENGTH - 1) // 2
    expression = "1" + "+1" * pairs
    assert len(expression) == MAX_EXPRESSION_LENGTH - (MAX_EXPRESSION_LENGTH - 1) % 2

    assert CalculatorTool().execute(expression) == str(pairs + 1)


def test_expression_beyond_the_length_limit_is_rejected():
    expression = "1" + " + 1" * MAX_EXPRESSION_LENGTH

    with pytest.raises(ValueError, match="too long"):
        CalculatorTool().execute(expression)


def test_bound_violations_surface_as_tool_execution_errors_through_the_executor():
    expression = "(" * (MAX_NESTING_DEPTH + 1) + "1+1" + ")" * (MAX_NESTING_DEPTH + 1)

    with pytest.raises(ToolExecutionError, match="ValueError: Expression is nested too deeply"):
        ToolExecutor().execute(CalculatorTool(), expression)
