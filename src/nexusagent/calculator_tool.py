"""The built-in calculator tool.

Evaluates arithmetic expressions with the usual operator precedence
(``*``/``/`` bind tighter than ``+``/``-``, all left-associative) and
parenthesized sub-expressions over a safe hand-written tokenizer and
parser — no ``eval``, no ``exec``, only standard-library helpers
(:mod:`re` for the number pattern, :mod:`math` for the finiteness check).
Full chains (``2 + 3 * 4``) and grouping (``(2 + 3) * 4``) are accepted,
so the demo brain can route natural arithmetic straight through the tool
loop.

Untrusted input is bounded: expressions longer than
:data:`MAX_EXPRESSION_LENGTH` characters or nested deeper than
:data:`MAX_NESTING_DEPTH` parentheses are rejected with a ``ValueError``
before they can exhaust the interpreter stack, and runs of unary signs
are folded iteratively rather than recursively.
"""

from __future__ import annotations

import math
import re

from nexusagent.tool import Tool

MAX_EXPRESSION_LENGTH = 10_000
"""Longest accepted expression, in characters (whitespace included)."""

MAX_NESTING_DEPTH = 50
"""Deepest accepted parenthesis nesting."""

_NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")
_OPERATORS = frozenset("+-*/")
_PARENTHESES = frozenset("()")

_INVALID_MESSAGE = (
    "Invalid expression: expected numbers joined by + - * / with optional "
    "parentheses (e.g. (2 + 3) * 4)"
)
_TOO_LONG_MESSAGE = f"Expression is too long: the limit is {MAX_EXPRESSION_LENGTH} characters"
_TOO_DEEP_MESSAGE = f"Expression is nested too deeply: the limit is {MAX_NESTING_DEPTH} levels"


def _tokenize(text: str) -> list[str]:
    """Split the input into number, operator and parenthesis tokens, left to right."""
    tokens: list[str] = []
    position = 0
    length = len(text)
    while position < length:
        char = text[position]
        if char.isspace():
            position += 1
            continue
        if char in _OPERATORS or char in _PARENTHESES:
            tokens.append(char)
            position += 1
            continue
        match = _NUMBER_PATTERN.match(text, position)
        if match:
            tokens.append(match.group(0))
            position = match.end()
            continue
        raise ValueError(_INVALID_MESSAGE)
    return tokens


def _check_nesting(tokens: list[str]) -> None:
    """Reject unbalanced or over-deep parentheses before parsing starts."""
    depth = 0
    for token in tokens:
        if token == "(":
            depth += 1
            if depth > MAX_NESTING_DEPTH:
                raise ValueError(_TOO_DEEP_MESSAGE)
        elif token == ")":
            depth -= 1
            if depth < 0:
                raise ValueError(_INVALID_MESSAGE)
    if depth != 0:
        raise ValueError(_INVALID_MESSAGE)


def _apply(operator: str, left: float, right: float) -> float:
    if operator == "+":
        return left + right
    if operator == "-":
        return left - right
    if operator == "*":
        return left * right
    if right == 0:
        raise ZeroDivisionError("Division by zero")
    return left / right


def _evaluate(tokens: list[str]) -> float:
    """Precedence-climbing evaluation over the token list.

    Grammar: ``expr := term (('+'|'-') term)*``, ``term := unary
    (('*'|'/') unary)*``, ``unary := ('-'|'+')* primary``, ``primary :=
    number | '(' expr ')'``. Unary signs are folded in a loop, so only
    parentheses add recursion depth, and :func:`_check_nesting` has already
    bounded that. Every malformed shape raises ``ValueError`` with the same
    safe message.
    """
    total = len(tokens)

    def parse_expr(pos: int) -> tuple[float, int]:
        value, pos = parse_term(pos)
        while pos < total and tokens[pos] in ("+", "-"):
            operator = tokens[pos]
            right, pos = parse_term(pos + 1)
            value = _apply(operator, value, right)
        return value, pos

    def parse_term(pos: int) -> tuple[float, int]:
        value, pos = parse_unary(pos)
        while pos < total and tokens[pos] in ("*", "/"):
            operator = tokens[pos]
            right, pos = parse_unary(pos + 1)
            value = _apply(operator, value, right)
        return value, pos

    def parse_unary(pos: int) -> tuple[float, int]:
        negative = False
        while pos < total and tokens[pos] in ("+", "-"):
            if tokens[pos] == "-":
                negative = not negative
            pos += 1
        value, pos = parse_primary(pos)
        return (-value if negative else value), pos

    def parse_primary(pos: int) -> tuple[float, int]:
        if pos >= total:
            raise ValueError(_INVALID_MESSAGE)
        token = tokens[pos]
        if token == "(":
            value, pos = parse_expr(pos + 1)
            if pos >= total or tokens[pos] != ")":
                raise ValueError(_INVALID_MESSAGE)
            return value, pos + 1
        try:
            return float(token), pos + 1
        except ValueError as exc:
            raise ValueError(_INVALID_MESSAGE) from exc

    value, pos = parse_expr(0)
    if pos != total:
        raise ValueError(_INVALID_MESSAGE)
    return value


class CalculatorTool(Tool):
    def __init__(self) -> None:
        super().__init__(name="calculator", description="Performs basic arithmetic operations.")

    def execute(self, input_data: str) -> str:
        if not input_data.strip():
            raise ValueError(_INVALID_MESSAGE)
        if len(input_data) > MAX_EXPRESSION_LENGTH:
            raise ValueError(_TOO_LONG_MESSAGE)
        tokens = _tokenize(input_data)
        if len(tokens) < 3:
            # A lone number (or an operator without operands) is not an expression.
            raise ValueError(_INVALID_MESSAGE)
        _check_nesting(tokens)
        result = _evaluate(tokens)
        if not math.isfinite(result):
            raise ValueError(_INVALID_MESSAGE)
        return _format_result(result)


def _format_result(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    return str(value)
