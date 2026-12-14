"""De-identify note text with Presidio.

The data is synthetic; this step shows the privacy design.

- Synthea names look like `Adán600 Lira652`, which spaCy NER often misses, so each
  patient's own names from the Patient resource are added as a deny-list recognizer.
- Synthea notes are lowercase clinical text, and NER flags some of it ('covid-19'
  and 'mrna' as LOCATION, 'bee venom' as PERSON). Names and places are capitalized,
  so NER hits without an uppercase letter are dropped. URL is not redacted: the
  note templates contain none, and the regex matched fragments like 'i.car'.
- Dates are kept: the clinical timeline matters, and the structured tables hold
  the dates anyway.
"""

from __future__ import annotations

from functools import cache

from presidio_analyzer import AnalyzerEngine, PatternRecognizer, RecognizerResult
from presidio_anonymizer import AnonymizerEngine

REDACTED_ENTITIES = ["PERSON", "PHONE_NUMBER", "EMAIL_ADDRESS", "US_SSN", "LOCATION"]
NER_ENTITIES = {"PERSON", "LOCATION"}


@cache
def _analyzer() -> AnalyzerEngine:
    return AnalyzerEngine()  # spaCy en_core_web_lg


@cache
def _anonymizer() -> AnonymizerEngine:
    return AnonymizerEngine()


def is_plausible(result: RecognizerResult, text: str) -> bool:
    """Drop NER person/location hits that contain no uppercase letter."""
    span = text[result.start:result.end]
    return result.entity_type not in NER_ENTITIES or any(c.isupper() for c in span)


def deidentify(text: str, known_names: list[str]) -> str:
    """Replace identifiers with `<ENTITY>` placeholders."""
    ad_hoc: list[PatternRecognizer] = []
    if known_names:
        ad_hoc.append(PatternRecognizer(supported_entity="PERSON", deny_list=known_names))
    results = _analyzer().analyze(
        text=text, language="en", entities=REDACTED_ENTITIES,
        ad_hoc_recognizers=ad_hoc,  # type: ignore[arg-type]
    )
    kept = [r for r in results if is_plausible(r, text)]
    return _anonymizer().anonymize(text=text, analyzer_results=kept).text  # type: ignore[arg-type]
