"""eGFR, CKD-EPI 2021 creatinine equation (race-free).

Inker LA et al. New creatinine- and cystatin C-based equations to estimate GFR
without race. N Engl J Med 2021;385:1737-49. Constants as published by NIDDK:

    eGFR = 142 x min(Scr/k, 1)^a x max(Scr/k, 1)^-1.200 x 0.9938^age x 1.012 [female]
    k = 0.7 (female) / 0.9 (male); a = -0.241 (female) / -0.302 (male)
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from mcp_server.calculators.rounding import round_half_up

Sex = Literal["female", "male"]


class EgfrInputs(BaseModel):
    creatinine_mg_dl: float = Field(gt=0, lt=30, description="serum creatinine in mg/dL")
    sex: Sex
    birth_date: date
    measured_on: date = Field(description="date of the creatinine result")


def age_in_years(birth_date: date, on: date) -> int:
    had_birthday = (on.month, on.day) >= (birth_date.month, birth_date.day)
    return on.year - birth_date.year - (0 if had_birthday else 1)


def ckd_epi_2021(creatinine_mg_dl: float, sex: Sex, age_years: int) -> float:
    kappa, alpha = (0.7, -0.241) if sex == "female" else (0.9, -0.302)
    ratio = creatinine_mg_dl / kappa
    value = 142 * min(ratio, 1) ** alpha * max(ratio, 1) ** -1.200 * 0.9938**age_years
    return value * 1.012 if sex == "female" else value


def egfr(inputs: EgfrInputs) -> dict[str, object]:
    age = age_in_years(inputs.birth_date, inputs.measured_on)
    if age < 18:
        raise ValueError("CKD-EPI 2021 is defined for adults (age 18 or older)")
    value = ckd_epi_2021(inputs.creatinine_mg_dl, inputs.sex, age)
    return {"value": int(round_half_up(value)), "unit": "mL/min/1.73m2", "age_years": age}
