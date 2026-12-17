"""Flattening a tiny hand-written synthetic bundle (invented ids and names)."""

import base64

from ingestion.fhir import display_name, flatten_bundle, patient_name_tokens, ref_id

NOTE = (
    "2024-05-02\n\n# Assessment and Plan\nPatient is presenting with acute bronchitis (disorder).\n"
)

BUNDLE = {
    "resourceType": "Bundle",
    "entry": [
        {
            "resource": {
                "resourceType": "Patient",
                "id": "p1",
                "birthDate": "1960-03-04",
                "gender": "female",
                "name": [{"given": ["Testa123"], "family": "Fakename45"}],
            }
        },
        {
            "resource": {
                "resourceType": "Encounter",
                "id": "e1",
                "status": "finished",
                "class": {"code": "AMB"},
                "subject": {"reference": "urn:uuid:p1"},
                "type": [{"coding": [{"code": "185345009", "display": "Encounter for symptom"}]}],
                "reasonCode": [
                    {"coding": [{"code": "10509002", "display": "Acute bronchitis (disorder)"}]}
                ],
                "period": {
                    "start": "2024-05-02T10:00:00-05:00",
                    "end": "2024-05-02T10:15:00-05:00",
                },
            }
        },
        {
            "resource": {
                "resourceType": "Observation",
                "id": "o1",
                "subject": {"reference": "urn:uuid:p1"},
                "encounter": {"reference": "urn:uuid:e1"},
                "category": [{"coding": [{"code": "vital-signs"}]}],
                "code": {
                    "coding": [
                        {"system": "http://loinc.org", "code": "85354-9", "display": "BP panel"}
                    ]
                },
                "effectiveDateTime": "2024-05-02T10:00:00-05:00",
                "component": [
                    {
                        "code": {"coding": [{"code": "8462-4", "display": "Diastolic"}]},
                        "valueQuantity": {"value": 81, "unit": "mm[Hg]"},
                    },
                    {
                        "code": {"coding": [{"code": "8480-6", "display": "Systolic"}]},
                        "valueQuantity": {"value": 128, "unit": "mm[Hg]"},
                    },
                ],
            }
        },
        {
            "resource": {
                "resourceType": "Observation",
                "id": "o2",
                "subject": {"reference": "urn:uuid:p1"},
                "code": {"coding": [{"code": "72166-2", "display": "Tobacco smoking status"}]},
                "valueCodeableConcept": {"coding": [{"display": "Never smoked tobacco"}]},
                "effectiveDateTime": "2024-05-02T10:00:00-05:00",
            }
        },
        {
            "resource": {
                "resourceType": "Medication",
                "id": "m1",
                "code": {"coding": [{"code": "313782", "display": "Acetaminophen 325 MG"}]},
            }
        },
        {
            "resource": {
                "resourceType": "MedicationRequest",
                "id": "mr1",
                "status": "active",
                "subject": {"reference": "urn:uuid:p1"},
                "encounter": {"reference": "urn:uuid:e1"},
                "medicationReference": {"reference": "urn:uuid:m1"},
                "authoredOn": "2024-05-02T10:10:00-05:00",
            }
        },
        {
            "resource": {
                "resourceType": "DocumentReference",
                "id": "d1",
                "subject": {"reference": "urn:uuid:p1"},
                "date": "2024-05-02T10:00:00-05:00",
                "type": {"coding": [{"display": "History and physical note"}]},
                "context": {"encounter": [{"reference": "urn:uuid:e1"}]},
                "content": [{"attachment": {"data": base64.b64encode(NOTE.encode()).decode()}}],
            }
        },
    ],
}


def test_ref_id_handles_urn_and_relative_references() -> None:
    assert ref_id("urn:uuid:abc") == "abc"
    assert ref_id("Patient/abc") == "abc"
    assert ref_id(None) is None


def test_flatten_produces_rows_for_every_table() -> None:
    rows = flatten_bundle(BUNDLE)
    assert rows["patients"] == [("p1", "1960-03-04", "female", None)]
    assert rows["encounters"][0][:2] == ("e1", "p1")
    assert rows["encounters"][0][7] == "Acute bronchitis (disorder)"
    assert rows["document_references"] == [
        ("d1", "p1", "e1", "History and physical note", "2024-05-02T10:00:00-05:00", NOTE)
    ]


def test_blood_pressure_components_become_separate_rows() -> None:
    obs = {(r[0], r[1]): r for r in flatten_bundle(BUNDLE)["observations"]}
    assert obs[("o1", 0)][5] == "8462-4" and obs[("o1", 0)][8] == 81.0
    assert obs[("o1", 1)][5] == "8480-6" and obs[("o1", 1)][8] == 128.0
    assert obs[("o2", -1)][9] == "Never smoked tobacco"


def test_medication_reference_is_resolved() -> None:
    (row,) = flatten_bundle(BUNDLE)["medication_requests"]
    assert row[:6] == ("mr1", "p1", "e1", "active", "313782", "Acetaminophen 325 MG")


def test_patient_name_tokens() -> None:
    assert patient_name_tokens(BUNDLE) == ["Fakename45", "Testa123"]


def test_display_name_drops_digits_middle_and_maiden_names() -> None:
    patient = {
        "name": [
            {"use": "maiden", "given": ["Testa123"], "family": "Oldname9"},
            {"use": "official", "given": ["Testa123", "Middle4"], "family": "Fakename45"},
        ]
    }
    assert display_name(patient) == "Testa Fakename"
    assert display_name({}) is None
