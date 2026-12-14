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
    assert check_citations(f"BMI 28.84 [{OBS}]", {OBS}, 1).verified is True


def test_invented_id_is_unverified() -> None:
    check = check_citations(f"BMI 28.84 [{OBS}]", {CHUNK}, 1)
    assert (check.verified, check.invalid) == (False, [OBS])


def test_uncited_answer_after_citable_results_is_unverified() -> None:
    assert check_citations("BMI is 28.84.", {OBS}, 1).verified is False


def test_answer_without_citable_results_needs_no_citation() -> None:
    assert check_citations("Not in the chart.", set(), 1).verified is True


def test_answer_without_any_tool_call_is_unverified() -> None:
    # Seen live: "I have searched the record and found..." with no tool call.
    check = check_citations("Prediabetes is not on the problem list [problem_list].", set(), 0)
    assert (check.verified, check.reason) == (False, "no tool was called in this turn")
