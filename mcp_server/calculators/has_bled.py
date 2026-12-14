"""HAS-BLED major bleeding risk score on anticoagulation.

Pisters R et al. A novel user-friendly score (HAS-BLED) to assess 1-year risk of
major bleeding in patients with atrial fibrillation. Chest 2010;138:1093-100.
One point each: Hypertension (uncontrolled, systolic > 160 mmHg), Abnormal renal
function, Abnormal liver function, Stroke, Bleeding history or predisposition,
Labile INR, Elderly (age > 65), Drugs (antiplatelet or NSAID), alcohol excess. Max 9.
"""

from pydantic import BaseModel, Field


class HasBledInputs(BaseModel):
    age_years: int = Field(ge=18, le=120)
    uncontrolled_hypertension: bool = False
    abnormal_renal_function: bool = False
    abnormal_liver_function: bool = False
    stroke_history: bool = False
    bleeding_history_or_predisposition: bool = False
    labile_inr: bool = False
    antiplatelet_or_nsaid_use: bool = False
    alcohol_excess: bool = False


def has_bled(inputs: HasBledInputs) -> dict[str, object]:
    points = {
        "uncontrolled_hypertension": int(inputs.uncontrolled_hypertension),
        "abnormal_renal_function": int(inputs.abnormal_renal_function),
        "abnormal_liver_function": int(inputs.abnormal_liver_function),
        "stroke_history": int(inputs.stroke_history),
        "bleeding_history_or_predisposition": int(inputs.bleeding_history_or_predisposition),
        "labile_inr": int(inputs.labile_inr),
        "elderly": int(inputs.age_years > 65),
        "antiplatelet_or_nsaid_use": int(inputs.antiplatelet_or_nsaid_use),
        "alcohol_excess": int(inputs.alcohol_excess),
    }
    return {"value": sum(points.values()), "max": 9, "points": points}
