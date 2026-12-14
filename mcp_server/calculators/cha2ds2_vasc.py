"""CHA2DS2-VASc stroke risk score in atrial fibrillation.

Lip GYH et al. Refining clinical risk stratification for predicting stroke and
thromboembolism in atrial fibrillation. Chest 2010;137:263-72. Points:
CHF 1, hypertension 1, age >= 75 2, diabetes 1, prior stroke/TIA/thromboembolism 2,
vascular disease (prior MI, PAD, aortic plaque) 1, age 65-74 1, female sex 1. Max 9.
"""

from typing import Literal

from pydantic import BaseModel, Field


class Cha2ds2VascInputs(BaseModel):
    age_years: int = Field(ge=18, le=120)
    sex: Literal["female", "male"]
    congestive_heart_failure: bool = False
    hypertension: bool = False
    diabetes: bool = False
    stroke_tia_thromboembolism: bool = False
    vascular_disease: bool = False


def age_points(age_years: int) -> int:
    if age_years >= 75:
        return 2
    return 1 if age_years >= 65 else 0


def cha2ds2_vasc(inputs: Cha2ds2VascInputs) -> dict[str, object]:
    points = {
        "congestive_heart_failure": int(inputs.congestive_heart_failure),
        "hypertension": int(inputs.hypertension),
        "age": age_points(inputs.age_years),
        "diabetes": int(inputs.diabetes),
        "stroke_tia_thromboembolism": 2 * int(inputs.stroke_tia_thromboembolism),
        "vascular_disease": int(inputs.vascular_disease),
        "female_sex": int(inputs.sex == "female"),
    }
    return {"value": sum(points.values()), "max": 9, "points": points}
