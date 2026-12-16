from dataclasses import replace

from flowpilot.evaluation import CASES, evaluate, run_case


def test_repeatable_evaluation():
    report = evaluate()
    assert report == evaluate()
    assert report["cases"] == report["passed"] == len(CASES)
    assert report["tool_selection_errors"] == report["approval_violations"] == 0


def test_incorrect_tool_expectation_fails_case():
    result = run_case(replace(CASES[0], tools=("search",)))
    assert result["tool_selection_error"] and not result["success"]
