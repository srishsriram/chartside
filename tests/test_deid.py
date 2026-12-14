"""Presidio de-identification (loads spaCy, so a few seconds). Names are invented."""

from ingestion.deid import deidentify

NOTE = (
    "2021-03-14\n# History of Present Illness\n"
    "Testa123 is a 45 year-old female. Patient has a history of covid-19 and mrna vaccine.\n"
)


def test_synthea_style_name_is_redacted() -> None:
    out = deidentify(NOTE, ["Testa123", "Fakename45"])
    assert "Testa123" not in out
    assert "<PERSON> is a 45 year-old female" in out


def test_dates_and_lowercase_clinical_terms_are_kept() -> None:
    out = deidentify(NOTE, ["Testa123"])
    assert "2021-03-14" in out
    assert "covid-19" in out and "mrna" in out
