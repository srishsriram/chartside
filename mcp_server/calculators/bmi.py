"""Body mass index: weight (kg) / height (m)^2, one decimal (CDC)."""

from pydantic import BaseModel, Field

from mcp_server.calculators.rounding import round_half_up


class BmiInputs(BaseModel):
    weight_kg: float = Field(gt=0, lt=500)
    height_cm: float = Field(gt=30, lt=300)


def bmi(inputs: BmiInputs) -> dict[str, object]:
    meters = inputs.height_cm / 100
    return {"value": round_half_up(inputs.weight_kg / meters**2, 1), "unit": "kg/m2"}
