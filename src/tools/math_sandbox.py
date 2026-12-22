"""Deterministic formula compiler and worked-example runner powered by simpleeval."""
from __future__ import annotations

import ast
from typing import Any

from simpleeval import InvalidExpression, NameNotDefined, SimpleEval

from src.contracts.section import CompiledFormulaSpec, WorkedExampleTest


class MathEvalError(ValueError):
    """Raised when a formula is unsafe, syntactically invalid, or fails evaluation."""


def _safe_avg(*args: Any) -> float:
    values = list(args[0]) if len(args) == 1 and isinstance(args[0], (list, tuple)) else list(args)
    if not values:
        raise MathEvalError("avg() received empty input")
    return float(sum(values)) / len(values)


SAFE_FUNCTIONS = {
    "min": min,
    "max": max,
    "round": round,
    "abs": abs,
    "sum": sum,
    "avg": _safe_avg,
}

_DISALLOWED_NODES = (
    ast.Attribute,
    ast.Subscript,
    ast.Lambda,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
    ast.GeneratorExp,
)


def validate_formula_ast(expression: str) -> list[str]:
    """Validate expression syntax and safety; return sorted variable names referenced."""
    expr = (expression or "").strip()
    if not expr:
        raise MathEvalError("Formula expression is empty")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as exc:
        raise MathEvalError(f"Syntax error in formula '{expr}': {exc.msg}") from exc

    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, _DISALLOWED_NODES):
            raise MathEvalError(f"Disallowed construct in formula: {type(node).__name__}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in SAFE_FUNCTIONS:
                fn_name = getattr(node.func, "id", type(node.func).__name__)
                raise MathEvalError(f"Disallowed function call '{fn_name}' in formula")
        elif isinstance(node, ast.Name) and node.id not in SAFE_FUNCTIONS:
            names.add(node.id)
    return sorted(names)


def compile_and_eval_formula(expression: str, variables: dict[str, float | int | bool]) -> float | bool:
    """Safely evaluate an expression against concrete numeric/boolean variables."""
    validate_formula_ast(expression)
    evaluator = SimpleEval(functions=SAFE_FUNCTIONS, names=dict(variables))
    try:
        result = evaluator.eval(expression)
    except ZeroDivisionError as exc:
        raise MathEvalError(f"division by zero while evaluating '{expression}' with {variables}") from exc
    except NameNotDefined as exc:
        raise MathEvalError(f"Undefined variable in formula '{expression}': {exc.name}") from exc
    except (InvalidExpression, TypeError, ValueError) as exc:
        raise MathEvalError(f"Failed to evaluate '{expression}': {exc}") from exc
    if isinstance(result, bool):
        return result
    if isinstance(result, (int, float)):
        return float(result)
    raise MathEvalError(f"Formula returned unsupported type: {type(result).__name__}")


def run_worked_example(
    formula: CompiledFormulaSpec,
    example: WorkedExampleTest,
    tolerance: float = 0.05,
) -> WorkedExampleTest:
    """Execute a worked example printed in the PDF against the extracted formula."""
    try:
        computed = compile_and_eval_formula(formula.expression, example.inputs)
    except MathEvalError:
        return example.model_copy(update={"computed_output": None, "passed": False})
    if isinstance(example.expected_output, bool):
        passed = bool(computed) == example.expected_output
    else:
        passed = abs(float(computed) - float(example.expected_output)) <= tolerance
    return example.model_copy(update={"computed_output": computed, "passed": passed})
