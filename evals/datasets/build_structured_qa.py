"""Build evals/datasets/structured_qa.jsonl: ~300 questions with FHIR ground truth.

Ground truth is read from the raw Synthea bundles, not from Postgres, so a bug in
the flattening code can't leak into the answer key. Three questions per patient:
always one latest-lab question, plus two from the other templates. Scoring needs
the model and arrives in M3.

Run:  uv run python -m evals.datasets.build_structured_qa
"""

from __future__ import annotations

import json
import random
from datetime import datetime
from pathlib import Path
from typing import Any

from ingestion.fhir import first_coding, medication_concept, resources_by_type

ROOT = Path(__file__).resolve().parents[2]
RAW_FHIR_DIR = ROOT / "data" / "raw" / "fhir"
OUT = Path(__file__).resolve().parent / "structured_qa.jsonl"

SEED = 20261213
NOT_IN_CHART = "not in chart"

# Question wording -> LOINC codes (blood and serum variants count as the same lab).
LABS: dict[str, tuple[str, ...]] = {
    "hemoglobin A1c": ("4548-4",),
    "creatinine": ("2160-0", "38483-4"),
    "eGFR": ("33914-3",),
    "LDL cholesterol": ("18262-6",),
    "BMI": ("39156-5",),
    "systolic blood pressure": ("8480-6",),
    "diastolic blood pressure": ("8462-4",),
    "body weight": ("29463-7",),
    "potassium": ("2823-3", "6298-4"),
}
OTHER_TEMPLATES = ["active_meds", "problem_list", "last_encounter", "not_in_chart"]
OTHER_WEIGHTS = [3, 3, 2, 1]

Resource = dict[str, Any]
Measurement = tuple[datetime, float, str, str, str]  # time, value, unit, local date, resource id


def when(value: str) -> datetime:
    return datetime.fromisoformat(value)


def measurements(by_type: dict[str, list[Resource]]) -> dict[str, list[Measurement]]:
    """Numeric observation values by LOINC code, including components (blood pressure)."""
    out: dict[str, list[Measurement]] = {}
    for obs in by_type["Observation"]:
        effective = obs.get("effectiveDateTime")
        if not effective:
            continue
        parts = obs.get("component") or [obs]
        for part in parts:
            quantity = part.get("valueQuantity")
            if not quantity:
                continue
            code = first_coding(part.get("code")).get("code", "")
            out.setdefault(code, []).append(
                (
                    when(effective),
                    float(quantity["value"]),
                    quantity.get("unit", ""),
                    effective[:10],
                    obs["id"],
                )
            )
    return out


def latest_lab(name: str, values: dict[str, list[Measurement]]) -> dict[str, Any] | None:
    found = [m for code in LABS[name] for m in values.get(code, [])]
    if not found:
        return None
    latest = max(found, key=lambda m: (m[0], m[4]))
    taken_at, value, unit, date, resource_id = latest
    # Blood and serum results can share a timestamp; either is a right answer.
    ties = sorted({round(m[1], 2) for m in found if m[0] == taken_at} - {round(value, 2)})
    answer: dict[str, Any] = {"value": round(value, 2), "unit": unit, "date": date}
    if ties:
        answer["alternatives"] = ties
    return {
        "question": f"What is the patient's most recent {name}?",
        "answer": answer,
        "answer_type": "numeric",
        "source_resource_ids": [resource_id],
        "template": "latest_lab",
    }


def not_in_chart(values: dict[str, list[Measurement]], rng: random.Random) -> dict[str, Any] | None:
    missing = [name for name, codes in LABS.items() if not any(values.get(c) for c in codes)]
    if not missing:
        return None
    return {
        "question": f"What is the patient's most recent {rng.choice(missing)}?",
        "answer": NOT_IN_CHART,
        "answer_type": "absent",
        "source_resource_ids": [],
        "template": "not_in_chart",
    }


def active_meds(by_type: dict[str, list[Resource]]) -> dict[str, Any]:
    medications = {m["id"]: m for m in by_type["Medication"]}
    active = [r for r in by_type["MedicationRequest"] if r.get("status") == "active"]
    names = sorted({medication_concept(r, medications).get("display", "") for r in active})
    return {
        "question": "What medications is the patient currently taking?",
        "answer": names,
        "answer_type": "set",
        "source_resource_ids": sorted(r["id"] for r in active),
        "template": "active_meds",
    }


def disorder_name(condition: Resource) -> str | None:
    display = first_coding(condition.get("code")).get("display", "")
    return display.removesuffix(" (disorder)") if display.endswith("(disorder)") else None


def overlaps(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return a in b or b in a


def unrelated(choice: str, never: list[str], ever: set[str]) -> str:
    """`choice`, or the next disorder after it that doesn't overlap one the patient
    had ('sinusitis' vs 'chronic sinusitis'). No extra random draw, so the cases
    after this one stay the same."""
    start = never.index(choice)
    for name in never[start:] + never[:start]:
        if not any(overlaps(name, had) for had in ever):
            return name
    return choice


def problem_list(
    by_type: dict[str, list[Resource]], all_disorders: list[str], rng: random.Random
) -> dict[str, Any] | None:
    """Yes/no: is a disorder on the active problem list? 'No' only for disorders the
    patient never had, so a resolved condition never makes an ambiguous question."""
    ever = {name for c in by_type["Condition"] if (name := disorder_name(c))}
    active = {
        name: c["id"]
        for c in by_type["Condition"]
        if (name := disorder_name(c))
        and first_coding(c.get("clinicalStatus")).get("code") == "active"
    }
    never = [d for d in all_disorders if d not in ever]
    if active and (rng.random() < 0.5 or not never):
        name = rng.choice(sorted(active))
        answer, sources = "yes", [active[name]]
    elif never:
        name, answer, sources = unrelated(rng.choice(never), never, ever), "no", []
    else:
        return None
    return {
        "question": f"Is {name.lower()} on the patient's active problem list?",
        "answer": answer,
        "answer_type": "yes_no",
        "source_resource_ids": sources,
        "template": "problem_list",
    }


def last_encounter(by_type: dict[str, list[Resource]]) -> dict[str, Any] | None:
    encounters = [e for e in by_type["Encounter"] if e.get("period", {}).get("start")]
    if not encounters:
        return None
    latest = max(encounters, key=lambda e: when(e["period"]["start"]))
    return {
        "question": "When was the patient's most recent visit?",
        "answer": latest["period"]["start"][:10],
        "answer_type": "date",
        "source_resource_ids": [latest["id"]],
        "template": "last_encounter",
    }


def questions_for_patient(
    by_type: dict[str, list[Resource]], all_disorders: list[str], rng: random.Random
) -> list[dict[str, Any]]:
    values = measurements(by_type)
    present = [name for name in LABS if latest_lab(name, values)]
    rows: list[dict[str, Any]] = []
    if present:
        rows.append(latest_lab(rng.choice(present), values))  # type: ignore[arg-type]
    builders = {
        "active_meds": lambda: active_meds(by_type),
        "problem_list": lambda: problem_list(by_type, all_disorders, rng),
        "last_encounter": lambda: last_encounter(by_type),
        "not_in_chart": lambda: not_in_chart(values, rng),
    }
    remaining = list(OTHER_TEMPLATES)
    weights = list(OTHER_WEIGHTS)
    while len(rows) < 3 and remaining:
        template = rng.choices(remaining, weights=weights)[0]
        idx = remaining.index(template)
        remaining.pop(idx)
        weights.pop(idx)
        row = builders[template]()
        if row:
            rows.append(row)
    return rows


def main() -> None:
    rng = random.Random(SEED)
    bundles = [
        resources_by_type(json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(RAW_FHIR_DIR.glob("*.json"))
    ]
    all_disorders = sorted(
        {name for b in bundles for c in b["Condition"] if (name := disorder_name(c))}
    )
    rows: list[dict[str, Any]] = []
    for by_type in bundles:
        patient_id = by_type["Patient"][0]["id"]
        for row in questions_for_patient(by_type, all_disorders, rng):
            rows.append({"id": f"qa-{len(rows):03d}", "patient_id": patient_id, **row})
    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    templates: dict[str, int] = {}
    for row in rows:
        templates[row["template"]] = templates.get(row["template"], 0) + 1
    print(f"wrote {len(rows)} questions to {OUT}")
    print(f"templates: {dict(sorted(templates.items()))}")


if __name__ == "__main__":
    main()
