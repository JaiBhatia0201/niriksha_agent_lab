import pytest
from src.contracts.section import CompiledFormulaSpec, WorkedExampleTest
from src.tools.math_sandbox import MathEvalError, compile_and_eval_formula, run_worked_example, validate_formula_ast
from src.tools.quote_verifier import verify_quote_on_pages


def test_page35_cadre_fraction_caps_zero_guard_and_zero_division():
    expr = "0 if (AF1 == 0 and AF2 == 0) else min(25.0, ((AF1 / RF1) + ((AF2 / RF2) * 0.6) + ((AF3 / RF3) * 0.4)) * 12.5)"
    assert set(validate_formula_ast(expr)) == {"AF1", "AF2", "AF3", "RF1", "RF2", "RF3"}

    spec = CompiledFormulaSpec(target_symbol="cadre_marks", expression=expr)
    case2 = run_worked_example(
        spec,
        WorkedExampleTest(
            label="Page 35 Case 2",
            inputs={"AF1": 1, "RF1": 1, "AF2": 4, "RF2": 2, "AF3": 8, "RF3": 9},
            expected_output=25.0,
        ),
    )
    assert case2.passed is True
    assert case2.computed_output == 25.0
    assert compile_and_eval_formula(expr, {"AF1": 0, "RF1": 1, "AF2": 0, "RF2": 2, "AF3": 8, "RF3": 9}) == 0

    with pytest.raises(MathEvalError, match="division by zero"):
        compile_and_eval_formula("AF1 / RF1", {"AF1": 2, "RF1": 0})


def test_page26_placement_floor_override():
    expr = "((X + Y + Z) / max(FS, N + N2)) * 100.0"
    assert round(compile_and_eval_formula(expr, {"X": 80, "Y": 10, "Z": 2, "FS": 110, "N": 120, "N2": 10}), 2) == 70.77


def test_quote_verifier_normalizes_hyphen_wraps_and_rejects_invented_thresholds():
    pages = {3: "Institute should apply for Tier 1 only when fully academically auto-\nnomous."}
    assert verify_quote_on_pages(
        "apply for Tier 1 only when fully academically autonomous", pages
    ) == (True, 3)
    assert verify_quote_on_pages("At least 20% faculty must hold a Ph.D.", pages) == (False, None)
