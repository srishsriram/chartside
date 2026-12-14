import pytest

from retrieval.search import keyword_tsquery, rrf_fuse


def test_keyword_query_drops_common_terms_and_ors_the_rest() -> None:
    common = frozenset({"patient", "seen"})
    query = keyword_tsquery(["patient", "seen", "bronchiti", "acut", "acut"], common)
    assert query == "'acut' | 'bronchiti'"


def test_keyword_query_is_none_when_every_term_is_common() -> None:
    assert keyword_tsquery(["patient"], frozenset({"patient"})) is None


def test_keyword_query_escapes_quotes() -> None:
    assert keyword_tsquery(["o'neil"], frozenset()) == "'o''neil'"


def test_document_in_both_rankings_wins() -> None:
    fused = rrf_fuse([["a", "b", "c"], ["c", "d"]], k=60)
    assert fused[0][0] == "c"
    assert fused[0][1] == pytest.approx(1 / 63 + 1 / 61)


def test_ties_break_by_id() -> None:
    fused = rrf_fuse([["b"], ["a"]], k=60)
    assert [doc for doc, _ in fused] == ["a", "b"]


def test_empty_rankings() -> None:
    assert rrf_fuse([[], []]) == []
