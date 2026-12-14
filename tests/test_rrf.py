import pytest

from retrieval.search import rrf_fuse


def test_document_in_both_rankings_wins() -> None:
    fused = rrf_fuse([["a", "b", "c"], ["c", "d"]], k=60)
    assert fused[0][0] == "c"
    assert fused[0][1] == pytest.approx(1 / 63 + 1 / 61)


def test_ties_break_by_id() -> None:
    fused = rrf_fuse([["b"], ["a"]], k=60)
    assert [doc for doc, _ in fused] == ["a", "b"]


def test_empty_rankings() -> None:
    assert rrf_fuse([[], []]) == []
