"""Flatten Synthea FHIR R4 bundles into rows for the tables in db/migrations/001.

Pure functions only: a bundle dict goes in, rows come out. The loader in assets.py
writes them to Postgres.
"""

from __future__ import annotations

import base64
import re
from collections import defaultdict
from typing import Any

Resource = dict[str, Any]
Row = tuple[Any, ...]

TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "patients": ("id", "birth_date", "gender", "deceased_at"),
    "encounters": (
        "id", "patient_id", "status", "class_code", "type_code", "type_display",
        "reason_code", "reason_display", "start_at", "end_at",
    ),
    "conditions": (
        "id", "patient_id", "encounter_id", "code", "code_system", "display",
        "clinical_status", "onset_at", "abated_at",
    ),
    "observations": (
        "id", "component_idx", "patient_id", "encounter_id", "category", "code",
        "code_system", "display", "value_num", "value_text", "unit", "effective_at",
    ),
    "medication_requests": (
        "id", "patient_id", "encounter_id", "status", "code", "display", "authored_at",
    ),
    "document_references": (
        "id", "patient_id", "encounter_id", "type_display", "note_date", "text",
    ),
}


def ref_id(reference: str | None) -> str | None:
    """'urn:uuid:abc' or 'Patient/abc' -> 'abc'."""
    if not reference:
        return None
    return reference.replace("urn:uuid:", "").rsplit("/", 1)[-1]


def first_coding(concept: Resource | None) -> Resource:
    if not concept:
        return {}
    codings: list[Resource] = concept.get("coding") or [{}]
    return codings[0]


def resources_by_type(bundle: Resource) -> dict[str, list[Resource]]:
    out: dict[str, list[Resource]] = defaultdict(list)
    for entry in bundle.get("entry", []):
        resource: Resource = entry["resource"]
        out[resource["resourceType"]].append(resource)
    return out


def patient_row(r: Resource) -> Row:
    return (r["id"], r.get("birthDate"), r.get("gender"), r.get("deceasedDateTime"))


def encounter_row(r: Resource) -> Row:
    type_coding = first_coding((r.get("type") or [None])[0])
    reason_coding = first_coding((r.get("reasonCode") or [None])[0])
    period = r.get("period", {})
    return (
        r["id"], ref_id(r["subject"]["reference"]), r.get("status"),
        r.get("class", {}).get("code"), type_coding.get("code"), type_coding.get("display"),
        reason_coding.get("code"), reason_coding.get("display"),
        period.get("start"), period.get("end"),
    )


def condition_row(r: Resource) -> Row:
    coding = first_coding(r.get("code"))
    return (
        r["id"], ref_id(r["subject"]["reference"]), ref_id(r.get("encounter", {}).get("reference")),
        coding.get("code"), coding.get("system"), coding.get("display"),
        first_coding(r.get("clinicalStatus")).get("code"),
        r.get("onsetDateTime"), r.get("abatementDateTime"),
    )


def observation_value(r: Resource) -> tuple[float | None, str | None, str | None]:
    """(numeric value, text value, unit) from valueQuantity, valueCodeableConcept or valueString."""
    if "valueQuantity" in r:
        q = r["valueQuantity"]
        return float(q["value"]), None, q.get("unit")
    if "valueCodeableConcept" in r:
        return None, first_coding(r["valueCodeableConcept"]).get("display"), None
    if "valueString" in r:
        return None, r["valueString"], None
    return None, None, None


def observation_rows(r: Resource) -> list[Row]:
    """One row for a plain observation, one per component otherwise (e.g. blood pressure)."""
    patient_id = ref_id(r["subject"]["reference"])
    encounter_id = ref_id(r.get("encounter", {}).get("reference"))
    category = first_coding((r.get("category") or [None])[0]).get("code")
    effective = r.get("effectiveDateTime")
    components: list[Resource] = r.get("component", [])
    parts: list[tuple[int, Resource]] = list(enumerate(components)) if components else [(-1, r)]
    rows: list[Row] = []
    for idx, part in parts:
        coding = first_coding(part.get("code"))
        value_num, value_text, unit = observation_value(part)
        rows.append((
            r["id"], idx, patient_id, encounter_id, category, coding.get("code"),
            coding.get("system"), coding.get("display"), value_num, value_text, unit, effective,
        ))
    return rows


def medication_concept(r: Resource, medications: dict[str, Resource]) -> Resource:
    """MedicationRequest code, inline or via a referenced Medication resource."""
    if "medicationCodeableConcept" in r:
        return first_coding(r["medicationCodeableConcept"])
    med_id = ref_id(r.get("medicationReference", {}).get("reference"))
    med = medications.get(med_id or "", {})
    return first_coding(med.get("code"))


def medication_request_row(r: Resource, medications: dict[str, Resource]) -> Row:
    coding = medication_concept(r, medications)
    return (
        r["id"], ref_id(r["subject"]["reference"]), ref_id(r.get("encounter", {}).get("reference")),
        r.get("status"), coding.get("code"), coding.get("display"), r.get("authoredOn"),
    )


def note_text(r: Resource) -> str:
    attachment = r["content"][0]["attachment"]
    return base64.b64decode(attachment["data"]).decode("utf-8")


def document_reference_row(r: Resource) -> Row:
    encounters: list[Resource] = r.get("context", {}).get("encounter", [])
    encounter_id = ref_id(encounters[0]["reference"]) if encounters else None
    return (
        r["id"], ref_id(r["subject"]["reference"]), encounter_id,
        first_coding(r.get("type")).get("display"), r.get("date"), note_text(r),
    )


def flatten_bundle(bundle: Resource) -> dict[str, list[Row]]:
    """All table rows for one patient bundle."""
    by_type = resources_by_type(bundle)
    medications = {m["id"]: m for m in by_type["Medication"]}
    observations = [row for r in by_type["Observation"] for row in observation_rows(r)]
    return {
        "patients": [patient_row(r) for r in by_type["Patient"]],
        "encounters": [encounter_row(r) for r in by_type["Encounter"]],
        "conditions": [condition_row(r) for r in by_type["Condition"]],
        "observations": observations,
        "medication_requests": [
            medication_request_row(r, medications) for r in by_type["MedicationRequest"]
        ],
        "document_references": [document_reference_row(r) for r in by_type["DocumentReference"]],
    }


def display_name(patient: Resource) -> str | None:
    """'Adán600 Lira652' -> 'Adán Lira': first given and family name, without Synthea's digits."""
    names: list[Resource] = patient.get("name", [])
    name = next((n for n in names if n.get("use") == "official"), names[0] if names else {})
    parts = [*name.get("given", [])[:1], name.get("family", "")]
    return re.sub(r"\d+", "", " ".join(parts)).strip() or None


def patient_name_tokens(bundle: Resource) -> list[str]:
    """Given and family names from the Patient resource, for the de-identification deny list."""
    tokens: list[str] = []
    for patient in resources_by_type(bundle)["Patient"]:
        for name in patient.get("name", []):
            tokens.extend(name.get("given", []))
            if name.get("family"):
                tokens.append(name["family"])
    return sorted(set(tokens))
