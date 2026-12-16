"""Scoring of free-text answers, using answer shapes the model actually produced."""

from typing import Any

from evals.scoring import medication_keys, numbers_in, score_calculator, score_qa

OBS = "[3c65036d-d175-f867-c8f4-1e611fd9259a]"


def qa(answer_type: str, answer: Any) -> dict[str, Any]:
    return {"answer_type": answer_type, "answer": answer}


def test_citations_and_dates_are_not_numbers() -> None:
    text = f"BMI is 28.84 kg/m2, recorded on 2026-10-25 {OBS}."
    assert numbers_in(text) == [28.84]


def test_numeric_value_and_date() -> None:
    key = qa("numeric", {"value": 28.84, "unit": "kg/m2", "date": "2026-10-25"})
    assert score_qa(key, f"The most recent BMI is 28.84 kg/m², on 2026-10-25 {OBS}.") == {
        "correct": True,
        "date_match": True,
    }
    assert score_qa(key, "BMI was 28.8 on October 25, 2026.")["date_match"] is True
    assert score_qa(key, "BMI was 29.47 on 2026-07-19.")["correct"] is False


def test_numeric_tolerance_is_tight() -> None:
    key = qa("numeric", {"value": 6.1, "unit": "%", "date": "2026-10-25"})
    assert score_qa(key, "HbA1c 6.1%")["correct"] is True
    assert score_qa(key, "HbA1c 6.2%")["correct"] is False


def test_numeric_accepts_a_result_with_the_same_timestamp() -> None:
    # Serum and blood creatinine taken at the same moment: either is the latest.
    key = qa("numeric", {"value": 3.91, "alternatives": [1.92], "date": "2026-12-12"})
    assert score_qa(key, "Creatinine 1.9236 mg/dL on 2026-12-12.")["correct"] is True
    assert score_qa(key, "Creatinine 2.07 mg/dL on 2026-10-31.")["correct"] is False


def test_medication_keys_skip_doses_and_forms() -> None:
    assert medication_keys("24 HR metoprolol succinate 100 MG Extended Release Oral Tablet") == {
        "metoprolol"
    }
    assert medication_keys("Acetaminophen 325 MG Oral Tablet [Tylenol]") == {
        "acetaminophen",
        "tylenol",
    }
    assert medication_keys("120 ACTUAT fluticasone propionate 0.044 MG/ACTUAT Inhaler") == {
        "fluticasone"
    }


def test_medication_set_needs_every_ingredient() -> None:
    key = qa("set", ["lisinopril 10 MG Oral Tablet", "amLODIPine 2.5 MG Oral Tablet"])
    both = score_qa(key, "Active: lisinopril 10 mg [a1b2c3d4] and amlodipine 2.5 mg.")
    assert both == {"correct": True, "recall": 1.0}
    one = score_qa(key, "Active: lisinopril 10 mg.")
    assert one == {"correct": False, "recall": 0.5}


def test_empty_medication_list_needs_a_none_answer() -> None:
    key = qa("set", [])
    assert score_qa(key, "The patient has no active medications.")["correct"] is True
    assert score_qa(key, "The patient's active medications are not in the chart.")["correct"]
    assert score_qa(key, "The patient's chart does not list any active medications.")["correct"]
    assert score_qa(key, "Lisinopril 10 mg.")["correct"] is False


def test_yes_no_reads_the_first_word() -> None:
    assert score_qa(qa("yes_no", "no"), "**No**, it is not on the active list.")["correct"]
    assert not score_qa(qa("yes_no", "yes"), "No, it is not.")["correct"]
    listed = (
        "The active problems are stress and gingivitis. Anemia is not listed on the active list."
    )
    assert score_qa(qa("yes_no", "no"), listed)["correct"]
    assert not score_qa(qa("yes_no", "yes"), listed)["correct"]


def test_date_iso_or_written() -> None:
    key = qa("date", "2026-10-25")
    assert score_qa(key, f"The most recent visit was on 2026-10-25 {OBS}.")["correct"]
    assert score_qa(key, "Last seen October 25, 2026.")["correct"]
    assert not score_qa(key, "Last seen 2026-07-19.")["correct"]


def test_absent_needs_a_not_found_answer() -> None:
    key = qa("absent", "not in chart")
    assert score_qa(key, "The patient's most recent eGFR is not in the chart.")["correct"]
    assert score_qa(key, "No eGFR results were found.")["correct"]
    assert score_qa(key, "I am unable to find an eGFR result in the patient's chart.")["correct"]
    assert score_qa(key, "The eGFR is not explicitly listed in the chart.")["correct"]
    assert score_qa(key, "The HbA1c is not in the provided chart results.")["correct"]
    assert not score_qa(key, "The eGFR is 64.")["correct"]


def test_empty_medication_list_wordings() -> None:
    key = qa("set", [])
    assert score_qa(key, "The patient currently has no medications listed.")["correct"]
    assert score_qa(key, "Not currently listed as taking any active medications.")["correct"]
    assert not score_qa(key, "The patient is taking acetaminophen 325 mg.")["correct"]


def test_calculator_value_and_tool_use() -> None:
    row = {"answer": {"value": 100}}
    answer = "eGFR by CKD-EPI 2021 is 100 mL/min/1.73m2, from creatinine 0.86 mg/dL."
    calls = [{"name": "fhir_search"}, {"name": "calc_score"}]
    assert score_calculator(row, answer, calls) == {"correct": True, "used_calc_score": True}
    assert score_calculator({"answer": {"value": 4}}, "CHA2DS2-VASc is 3.", []) == {
        "correct": False,
        "used_calc_score": False,
    }
