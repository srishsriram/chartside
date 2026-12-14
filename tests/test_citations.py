"""Citation parsing and the verified rule."""

from agent.citations import check_citations, cited_ids

OBS = "3c65036d-d175-f867-c8f4-1e611fd9259a"
CHUNK = "100f764d-bf12-9539-5926-bb518bf462b7:0"
GUIDE = "guideline:uspstf-hypertension-screening:2"


def test_finds_ids_in_single_and_grouped_brackets() -> None:
    answer = f"BMI 28.84 [{OBS}]. Seen for cough [{CHUNK}, {GUIDE}]. Again [{OBS}]."
    assert cited_ids(answer) == [OBS, CHUNK, GUIDE]


def test_ignores_brackets_that_are_not_ids() -> None:
    assert cited_ids("Grade [A] screening [see notes] [123]") == []


def test_tolerates_id_prefix_and_upper_case() -> None:
    assert cited_ids(f"value [id: {OBS.upper()}]") == [OBS]


def test_verified_when_every_citation_was_returned() -> None:
    assert check_citations(f"BMI 28.84 [{OBS}]", {OBS}).verified is True


def test_invented_id_is_unverified() -> None:
    check = check_citations(f"BMI 28.84 [{OBS}]", {CHUNK})
    assert (check.verified, check.invalid) == (False, [OBS])


def test_uncited_answer_after_citable_results_is_unverified() -> None:
    assert check_citations("BMI is 28.84.", {OBS}).verified is False


def test_answer_without_citable_results_needs_no_citation() -> None:
    assert check_citations("Not in the chart.", set()).verified is True
