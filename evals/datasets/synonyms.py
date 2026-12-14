"""Lay or drug-class wording for frequent Synthea concepts.

Retrieval questions use only the `lay` wording, never the coded display, so a
question can't be answered by copying words from the note. `patterns` are
lowercase substrings of the coded display (and of the note text, which Synthea
writes in lowercase). Drug classes group several drugs: any of them counts.

Picked from the most frequent conditions, medications and procedures in the
generated data (see docs/build_log.md, M2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Kind = Literal["condition", "medication", "procedure"]


@dataclass(frozen=True)
class Concept:
    kind: Kind
    lay: str
    patterns: tuple[str, ...]


def _c(lay: str, *patterns: str) -> Concept:
    return Concept("condition", lay, patterns)


def _m(lay: str, *patterns: str) -> Concept:
    return Concept("medication", lay, patterns)


def _p(lay: str, *patterns: str) -> Concept:
    return Concept("procedure", lay, patterns)


CONCEPTS: list[Concept] = [
    # Conditions diagnosed at a visit ("Patient is presenting with ...")
    _c("a sinus infection caused by a virus", "viral sinusitis"),
    _c("a sore throat", "acute viral pharyngitis"),
    _c("a chest cold", "acute bronchitis"),
    _c("a low red blood cell count", "anemia"),
    _c("high blood pressure", "essential hypertension"),
    _c("coronary artery disease", "ischemic heart disease"),
    _c("gum inflammation", "gingivitis"),
    _c("borderline high blood sugar", "prediabetes"),
    _c("long-lasting sinus problems", "chronic sinusitis"),
    _c("taking a dangerous amount of a drug", "overdose"),
    _c("a cut that needed treatment", "laceration"),
    _c("a twisted foot joint", "sprain of ankle"),
    _c("a mild head injury", "concussion"),
    _c("a broken limb", "fracture of bone"),
    _c("high cholesterol", "hyperlipidemia"),
    _c("thinning, fragile bones", "osteoporosis"),
    _c("mammary cancer", "malignant neoplasm of breast"),
    _c("a growth found in the bowel", "polyp of colon"),
    _c("reactive airway disease", "asthma"),
    _c("a weakened cardiac pump", "chronic congestive heart failure"),
    _c("being severely overweight", "obesity"),
    _c("ongoing lumbar aches", "chronic low back pain"),
    _c("a cluster of cardiometabolic risk factors", "metabolic syndrome"),
    # Medications prescribed at a visit ("The patient was prescribed ...")
    _m("an ACE inhibitor", "lisinopril"),
    _m("a thiazide water pill", "hydrochlorothiazide"),
    _m("a calcium channel blocker", "amlodipine"),
    _m("a first-line oral diabetes drug", "metformin"),
    _m("premixed injectable blood sugar therapy", "insulin isophane"),
    _m("a bisphosphonate for bone density", "alendronic acid"),
    _m("a statin", "simvastatin"),
    _m("an opioid painkiller", "hydrocodone", "codeine", "tramadol", "oxycodone", "fentanyl"),
    _m("a loop diuretic", "furosemide"),
    _m("a beta blocker", "carvedilol", "metoprolol"),
    _m("a neprilysin inhibitor combination", "sacubitril"),
    _m("a nonsteroidal anti-inflammatory", "ibuprofen", "naproxen"),
    _m("a corticosteroid puffer", "fluticasone", "budesonide"),
    _m("a rescue bronchodilator", "albuterol"),
    _m("an antiplatelet agent", "clopidogrel"),
    _m("a fast-acting angina remedy", "nitroglycerin"),
    _m("a penicillin-type antibiotic", "amoxicillin"),
    _m("an angiotensin receptor blocker", "losartan"),
    # Procedures done at a visit ("The following procedures were conducted ...")
    _p("a camera exam of the large bowel", "colonoscopy"),
    _p("kidney filtering treatment", "renal dialysis"),
    _p("an evaluation for breathing pauses at night", "sleep apnea assessment"),
    _p("combined cancer drug and beam treatment", "chemotherapy and radiation"),
    _p("an audiology check", "hearing examination"),
    _p("a test of coughed-up phlegm", "sputum examination"),
    _p("a shot into the muscle", "intramuscular injection"),
    _p("end-of-life comfort support", "hospice care"),
    _p("a physical rehab program", "rehabilitation therapy"),
    _p("a review of the drug list", "medication reconciliation"),
]
