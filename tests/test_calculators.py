"""Calculators against published reference values.

Sources:
- eGFR: CKD-EPI 2021 (Inker et al., NEJM 2021), with constants and the four
  sex- and creatinine-specific forms as published by NIDDK ("eGFR Equations for
  Adults", Table 1). No source we could reach publishes worked input/output
  pairs, so the expected values below come from NIDDK's piecewise forms,
  written out separately from the implementation's min/max form.
- BMI: CDC BMI FAQ, "an adult who is 5 feet 8 inches tall and weighs 200
  pounds has a BMI of 30.4."
- CHA2DS2-VASc: point table in Lip et al., Chest 2010.
- HAS-BLED: point table in Pisters et al., Chest 2010.
"""

from datetime import date

import pytest
from pydantic import ValidationError

from mcp_server.calculators import calculate
from mcp_server.calculators.egfr import age_in_years, ckd_epi_2021


def niddk_table1(scr: float, age: int, sex: str) -> float:
    """NIDDK Table 1: the CKD-EPI 2021 equation split by sex and creatinine."""
    if sex == "female":
        exponent = -0.241 if scr <= 0.7 else -1.200
        return 142 * (scr / 0.7) ** exponent * 0.9938**age * 1.012
    exponent = -0.302 if scr <= 0.9 else -1.200
    return 142 * (scr / 0.9) ** exponent * 0.9938**age


EGFR_CASES = [
    # (creatinine mg/dL, age, sex, expected rounded eGFR)
    (0.5, 40, "female", 122),  # female, Scr <= 0.7
    (0.7, 50, "female", 105),  # female, at kappa
    (2.5, 72, "female", 20),  # female, Scr > 0.7
    (0.6, 35, "male", 129),  # male, Scr <= 0.9
    (0.9, 50, "male", 104),  # male, at kappa
    (1.0, 60, "male", 86),  # male, Scr > 0.9
    (1.8, 80, "male", 38),
    (4.0, 55, "male", 17),
]


@pytest.mark.parametrize(("scr", "age", "sex", "expected"), EGFR_CASES)
def test_egfr_matches_niddk_piecewise_forms(scr: float, age: int, sex: str, expected: int) -> None:
    typed_sex = "female" if sex == "female" else "male"
    reference = niddk_table1(scr, age, sex)
    assert ckd_epi_2021(scr, typed_sex, age) == pytest.approx(reference, rel=1e-12)
    result = calculate(
        "egfr_ckd_epi_2021",
        {
            "creatinine_mg_dl": scr,
            "sex": sex,
            "birth_date": date(2000 - age, 1, 1),
            "measured_on": date(2000, 6, 1),
        },
    )
    assert result["value"] == expected
    assert result["age_years"] == age


def test_age_counts_whole_years_before_birthday() -> None:
    assert age_in_years(date(1960, 6, 15), date(2020, 6, 14)) == 59
    assert age_in_years(date(1960, 6, 15), date(2020, 6, 15)) == 60


def test_egfr_rejects_children_and_bad_creatinine() -> None:
    child = {"creatinine_mg_dl": 0.5, "sex": "male"}
    with pytest.raises(ValueError, match="adults"):
        calculate(
            "egfr_ckd_epi_2021",
            {**child, "birth_date": "2015-01-01", "measured_on": "2026-01-01"},
        )
    with pytest.raises(ValidationError):
        calculate(
            "egfr_ckd_epi_2021",
            {
                "creatinine_mg_dl": 0,
                "sex": "male",
                "birth_date": "1950-01-01",
                "measured_on": "2026-01-01",
            },
        )


def test_bmi_cdc_example() -> None:
    # 5 ft 8 in = 172.72 cm, 200 lb = 90.718474 kg (exact conversion factors)
    result = calculate("bmi", {"weight_kg": 200 * 0.45359237, "height_cm": 68 * 2.54})
    assert result["value"] == 30.4


CHA2DS2_VASC_CASES = [
    # (inputs, expected) - each item alone, then combinations and the maximum
    ({"age_years": 50, "sex": "male"}, 0),
    ({"age_years": 50, "sex": "female"}, 1),
    ({"age_years": 50, "sex": "male", "congestive_heart_failure": True}, 1),
    ({"age_years": 50, "sex": "male", "hypertension": True}, 1),
    ({"age_years": 65, "sex": "male"}, 1),
    ({"age_years": 74, "sex": "male"}, 1),
    ({"age_years": 75, "sex": "male"}, 2),
    ({"age_years": 50, "sex": "male", "diabetes": True}, 1),
    ({"age_years": 50, "sex": "male", "stroke_tia_thromboembolism": True}, 2),
    ({"age_years": 50, "sex": "male", "vascular_disease": True}, 1),
    ({"age_years": 72, "sex": "female", "hypertension": True, "diabetes": True}, 4),
    (
        {
            "age_years": 80,
            "sex": "female",
            "congestive_heart_failure": True,
            "hypertension": True,
            "diabetes": True,
            "stroke_tia_thromboembolism": True,
            "vascular_disease": True,
        },
        9,
    ),
]


@pytest.mark.parametrize(("inputs", "expected"), CHA2DS2_VASC_CASES)
def test_cha2ds2_vasc_point_table(inputs: dict[str, object], expected: int) -> None:
    assert calculate("cha2ds2_vasc", inputs)["value"] == expected


HAS_BLED_ITEMS = [
    "uncontrolled_hypertension",
    "abnormal_renal_function",
    "abnormal_liver_function",
    "stroke_history",
    "bleeding_history_or_predisposition",
    "labile_inr",
    "antiplatelet_or_nsaid_use",
    "alcohol_excess",
]


@pytest.mark.parametrize("item", HAS_BLED_ITEMS)
def test_has_bled_each_item_scores_one(item: str) -> None:
    assert calculate("has_bled", {"age_years": 50, item: True})["value"] == 1


def test_has_bled_elderly_is_over_65() -> None:
    assert calculate("has_bled", {"age_years": 65})["value"] == 0
    assert calculate("has_bled", {"age_years": 66})["value"] == 1


def test_has_bled_maximum_is_nine() -> None:
    inputs: dict[str, object] = {"age_years": 70, **dict.fromkeys(HAS_BLED_ITEMS, True)}
    assert calculate("has_bled", inputs)["value"] == 9


def test_unknown_calculator_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown calculator"):
        calculate("framingham", {})


def test_inputs_wrapped_in_schema_keyword_are_unwrapped() -> None:
    wrapped = {"additionalProperties": {"weight_kg": 80, "height_cm": 175}}
    assert calculate("bmi", wrapped)["value"] == 26.1
