"""The README's tables and the model page's numbers are the ones the result files produce."""

from evals.report import MODEL_CARDS, README, matrix, rendered, rendered_cards


def test_readme_tables_match_the_results() -> None:
    current = README.read_text(encoding="utf-8")
    assert rendered(current, matrix()) == current, "run: uv run python -m evals.report --write"


def test_model_cards_match_the_results() -> None:
    current = MODEL_CARDS.read_text(encoding="utf-8")
    expected = rendered_cards(current, matrix())
    assert expected == current, "run: uv run python -m evals.report --write"
