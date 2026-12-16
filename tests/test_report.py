"""The README's tables are the ones its result files produce."""

from evals.report import README, matrix, rendered


def test_readme_tables_match_the_results() -> None:
    current = README.read_text(encoding="utf-8")
    assert rendered(current, matrix()) == current, "run: uv run python -m evals.report --write"
