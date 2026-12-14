"""Build evals/datasets/calculators.jsonl: calculator questions with known answers.

Two kinds of case:
- chart: eGFR (CKD-EPI 2021) from the latest creatinine, and BMI from the latest
  height and weight. Inputs are read from the raw Synthea bundles, not Postgres,
  like the structured Q&A answer key. The agent must find them with fhir_search.
- stated: CHA2DS2-VASc and HAS-BLED with the findings written in the question.
  The synthetic charts can't support these: one patient has atrial fibrillation,
  and HAS-BLED items such as labile INR and alcohol use are not recorded.

Answer keys come from mcp_server.calculators, which are tested separately against
published reference values (tests/test_calculators.py).

Run:  uv run python -m evals.datasets.build_calculators
"""

from __future__ import annotations

import json
import random
from datetime import date
from pathlib import Path
from typing import Any

from evals.datasets.build_structured_qa import RAW_FHIR_DIR, Resource, measurements
from ingestion.fhir import resources_by_type
from mcp_server.calculators import calculate

OUT = Path(__file__).resolve().parent / "calculators.jsonl"
SEED = 20261214
PER_CHART_CALCULATOR = 20
PER_STATED_CALCULATOR = 15

CREATININE = ("2160-0", "38483-4")  # serum/plasma and blood, both mg/dL
WEIGHT, HEIGHT = "29463-7", "8302-2"

EGFR_QUESTION = (
    "What is the patient's eGFR by the CKD-EPI 2021 equation, from the most recent creatinine?"
)
BMI_QUESTION = "Calculate the patient's BMI from the most recent height and weight."


def latest(values: dict[str, list[Any]], codes: tuple[str, ...]) -> Any | None:
    found = [m for code in codes for m in values.get(code, [])]
    return max(found, key=lambda m: (m[0], m[4])) if found else None


def egfr_case(by_type: dict[str, list[Resource]]) -> dict[str, Any] | None:
    patient = by_type["Patient"][0]
    creatinine = latest(measurements(by_type), CREATININE)
    if creatinine is None or creatinine[2] != "mg/dL":
        return None
    inputs = {
        "creatinine_mg_dl": creatinine[1],
        "sex": patient["gender"],
        "birth_date": patient["birthDate"],
        "measured_on": creatinine[3],
    }
    result = calculate("egfr_ckd_epi_2021", inputs)
    return {
        "question": EGFR_QUESTION,
        "calculator": "egfr_ckd_epi_2021",
        "source": "chart",
        "inputs": inputs,
        "answer": {"value": result["value"], "unit": result["unit"]},
        "source_resource_ids": [patient["id"], creatinine[4]],
    }


def bmi_case(by_type: dict[str, list[Resource]]) -> dict[str, Any] | None:
    values = measurements(by_type)
    weight, height = latest(values, (WEIGHT,)), latest(values, (HEIGHT,))
    if weight is None or height is None or (weight[2], height[2]) != ("kg", "cm"):
        return None
    inputs = {"weight_kg": weight[1], "height_cm": height[1]}
    result = calculate("bmi", inputs)
    return {
        "question": BMI_QUESTION,
        "calculator": "bmi",
        "source": "chart",
        "inputs": inputs,
        "answer": {"value": result["value"], "unit": result["unit"]},
        "source_resource_ids": [weight[4], height[4]],
    }


def listed(items: list[str]) -> str:
    return "; ".join(items) if items else "none of the listed findings"


# Each finding is (wording when present, wording when absent). Details that only
# hold when a finding is present (a TTR of 45%, a systolic of 172) stay out of the
# absent wording, or the question would contradict itself.
Findings = dict[str, tuple[str, str]]

CHA_FINDINGS: Findings = {
    "congestive_heart_failure": ("heart failure", "heart failure"),
    "hypertension": ("hypertension", "hypertension"),
    "diabetes": ("diabetes", "diabetes"),
    "stroke_tia_thromboembolism": ("a prior TIA", "a prior TIA"),
    "vascular_disease": ("a prior myocardial infarction", "a prior myocardial infarction"),
}

HAS_BLED_FINDINGS: Findings = {
    "uncontrolled_hypertension": (
        "uncontrolled hypertension (systolic 172 mmHg)",
        "uncontrolled hypertension",
    ),
    "abnormal_renal_function": ("chronic dialysis", "abnormal renal function"),
    "abnormal_liver_function": ("cirrhosis", "abnormal liver function"),
    "stroke_history": ("a prior stroke", "a prior stroke"),
    "bleeding_history_or_predisposition": ("a prior major GI bleed", "a history of major bleeding"),
    "labile_inr": ("labile INRs (time in therapeutic range 45%)", "labile INRs"),
    "antiplatelet_or_nsaid_use": ("daily aspirin", "antiplatelet or NSAID use"),
    "alcohol_excess": ("about 10 drinks a week", "alcohol excess"),
}


def stated_case(
    calculator: str, findings: Findings, rng: random.Random, title: str, context: str
) -> dict[str, Any]:
    age = rng.choice([48, 58, 64, 65, 66, 70, 74, 75, 81, 88])
    sex = rng.choice(["female", "male"])
    present = [key for key in findings if rng.random() < 0.4]
    inputs: dict[str, Any] = {"age_years": age, **dict.fromkeys(present, True)}
    if calculator == "cha2ds2_vasc":
        inputs["sex"] = sex
    absent = [findings[key][1] for key in findings if key not in present]
    person = f"{age}-year-old {'woman' if sex == 'female' else 'man'}"
    question = (
        f"Calculate the {title} score. Patient: {person} {context}. "
        f"Present: {listed([findings[k][0] for k in present])}. Not present: {listed(absent)}. "
        "Use only these findings, not the chart."
    )
    result = calculate(calculator, inputs)
    return {
        "question": question,
        "calculator": calculator,
        "source": "stated",
        "inputs": inputs,
        "answer": {"value": result["value"]},
        "source_resource_ids": [],
    }


def main() -> None:
    rng = random.Random(SEED)
    bundles = [
        resources_by_type(json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(RAW_FHIR_DIR.glob("*.json"))
    ]
    rows: list[tuple[str, dict[str, Any]]] = []
    for build in (egfr_case, bmi_case):
        cases = [(b["Patient"][0]["id"], c) for b in bundles if (c := build(b))]
        rows += rng.sample(cases, min(PER_CHART_CALCULATOR, len(cases)))
    patient_ids = [b["Patient"][0]["id"] for b in bundles]
    stated = (
        ("cha2ds2_vasc", CHA_FINDINGS, "CHA2DS2-VASc", "with atrial fibrillation"),
        ("has_bled", HAS_BLED_FINDINGS, "HAS-BLED", "on warfarin"),
    )
    for calculator, findings, title, context in stated:
        for _ in range(PER_STATED_CALCULATOR):
            case = stated_case(calculator, findings, rng, title, context)
            rows.append((rng.choice(patient_ids), case))
    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        for i, (patient_id, case) in enumerate(rows):
            row = {"id": f"calc-{i:03d}", "patient_id": patient_id, **case}
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    counts: dict[str, int] = {}
    for _, case in rows:
        counts[case["calculator"]] = counts.get(case["calculator"], 0) + 1
    print(f"wrote {len(rows)} cases to {OUT} ({date.today()}): {counts}")


if __name__ == "__main__":
    main()
