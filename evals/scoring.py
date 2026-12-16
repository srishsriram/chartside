"""Deterministic scoring of free-text answers against the answer keys.

Citations ([...]) are removed before reading values, so ids never count as numbers.

- numeric: some number in the answer is within max(0.05, 0.5%) of the key. Dates are
  removed first. Lenient by design: an answer that lists several values passes if
  one of them is right. The date is scored separately (date_match).
- set: every expected medication's ingredient (or bracketed brand) is named; an
  empty key needs a "no active medications" answer.
- yes_no: the answer's first word.
- date: the key date appears, as YYYY-MM-DD or written out ("October 25, 2026").
- absent: the answer says the value is not in the chart.
- calculator: like numeric, plus whether calc_score was called.
- completeness (summaries): the share of active disorders and medications covered.
"""

import re
from datetime import date
from typing import Any

CITATION = re.compile(r"\[[^\[\]]*\]")
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")
MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
WRITTEN_DATE = re.compile(r"\b(" + "|".join(MONTHS) + r")\s+(\d{1,2}),?\s+(\d{4})\b", re.IGNORECASE)
NOT_FOUND = re.compile(
    r"not (?:in|found in|available in|recorded in|documented in|present in)"
    r" (?:the|this) (?:provided )?(?:patient's )?(?:chart|record)"
    r"|(?:no|not any) (?:record|result|value|measurement|data|documentation)s?\b"
    r"|\bno (?:information|mention)\b|\bno [\w-]+ (?:results?|records?)\b"
    r"|\bnot (?:explicitly )?(?:found|available|recorded|documented|mentioned|listed|specified)\b"
    r"|\b(?:does|do|did) not (?:contain|include|mention|list|show|have) (?:any\b|information\b)"
    r"|(?:could not|cannot|couldn't|can't|unable to) (?:find|locate)"
    r"|\bno\b[^.]*\b(?:found|available|recorded|documented|on file)\b",
    re.IGNORECASE,
)
NOT_LISTED = re.compile(r"\bis not (?:listed )?(?:on|in) (?:the|their)\b", re.IGNORECASE)
NO_MEDICATIONS = re.compile(
    r"\bno (?:active|current) (?:medication|prescription)s?"
    r"|not (?:currently )?(?:taking|on) any (?:active )?medications?"
    r"|no medications? (?:(?:are|is) )?(?:currently )?(?:active|listed|prescribed)"
    r"|not (?:currently )?listed as taking any (?:active )?medications?"
    r"|does not (?:list|show|have|include|contain) any (?:active |current )?medications?"
    r"|\bnone\b",
    re.IGNORECASE,
)
MED_STOP_WORDS = {
    "actuat", "extended", "release", "oral", "tablet", "capsule", "abuse", "deterrent",
    "pack", "inert", "ingredients", "injectable", "solution", "suspension", "metered",
    "dose", "inhaler", "transdermal", "system", "vaginal", "topical", "cream", "injection",
}  # fmt: skip


def without_citations(text: str) -> str:
    return CITATION.sub(" ", text)


def numbers_in(text: str) -> list[float]:
    plain = ISO_DATE.sub(" ", without_citations(text))
    return [float(n) for n in NUMBER.findall(plain)]


def close_enough(found: float, expected: float) -> bool:
    return abs(found - expected) <= max(0.05, 0.005 * abs(expected))


def mentions_value(text: str, expected: float) -> bool:
    return any(close_enough(n, expected) for n in numbers_in(text))


def mentions_date(text: str, expected: str) -> bool:
    if expected in text:
        return True
    for month, day, year in WRITTEN_DATE.findall(text):
        written = date(int(year), MONTHS.index(month.lower()) + 1, int(day))
        if written.isoformat() == expected:
            return True
    return False


def medication_keys(display: str) -> set[str]:
    """The ingredient word and any bracketed brand, lower case."""
    keys = {brand.lower() for brand in re.findall(r"\[([^\]]+)\]", display)}
    for word in re.findall(r"[A-Za-z][A-Za-z-]*", display):
        lowered = word.lower()
        if len(lowered) >= 4 and lowered not in MED_STOP_WORDS:
            keys.add(lowered)
            break
    return keys


def first_word(text: str) -> str:
    match = re.search(r"[A-Za-z]+", text)
    return match.group(0).lower() if match else ""


def score_qa(row: dict[str, Any], answer: str) -> dict[str, Any]:
    """{"correct": bool, ...extra metrics} for one structured Q&A case."""
    kind, key = row["answer_type"], row["answer"]
    lowered = without_citations(answer).lower()
    if kind == "numeric":
        return {
            "correct": any(
                mentions_value(answer, v) for v in [key["value"], *key.get("alternatives", [])]
            ),
            "date_match": mentions_date(answer, key["date"]),
        }
    if kind == "set":
        if not key:
            none_found = NO_MEDICATIONS.search(lowered) or NOT_FOUND.search(lowered)
            return {"correct": bool(none_found), "recall": 1.0}
        named = [any(k in lowered for k in medication_keys(med)) for med in key]
        return {"correct": all(named), "recall": round(sum(named) / len(named), 3)}
    if kind == "yes_no":
        said = first_word(answer)
        if said not in ("yes", "no") and NOT_LISTED.search(lowered):
            said = "no"
        return {"correct": said == key}
    if kind == "date":
        return {"correct": mentions_date(answer, key)}
    if kind == "absent":
        return {"correct": bool(NOT_FOUND.search(lowered))}
    raise ValueError(f"unknown answer_type {kind!r}")


def score_calculator(
    row: dict[str, Any], answer: str, tool_calls: list[dict[str, Any]]
) -> dict[str, Any]:
    used = any(call.get("name") == "calc_score" for call in tool_calls)
    return {"correct": mentions_value(answer, row["answer"]["value"]), "used_calc_score": used}


def completeness(case: dict[str, Any], answer: str, citations: list[str]) -> dict[str, Any]:
    """An item is covered when one of its resources is cited, or its name appears: the
    model often rewords a coded name ("obesity" for "Body mass index 30+ - obesity")."""
    lowered, cited = without_citations(answer).lower(), set(citations)
    missing = [
        item["name"]
        for item in case["disorders"]
        if not cited & set(item["ids"]) and item["name"].lower() not in lowered
    ]
    missing += [
        item["name"]
        for item in case["medications"]
        if not cited & set(item["ids"])
        and not any(key in lowered for key in medication_keys(item["name"]))
    ]
    total = len(case["disorders"]) + len(case["medications"])
    return {"completeness": round(1 - len(missing) / total, 3), "missing": missing}
