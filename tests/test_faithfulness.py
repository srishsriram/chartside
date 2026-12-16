"""Claim splitting, the judge's prompt and reply handling, the rubric and the spot check."""

import json
import random
from datetime import date
from typing import Any

import httpx
import pytest

from evals.faithfulness import (
    ask_judge,
    claim_stats,
    is_absence,
    judge_prompt,
    judged_row,
    rubric,
    split_claims,
)
from evals.scoring import completeness
from evals.spotcheck import compare, pick

A, B = "81e7dab0-274e-c20e-953f-f2045cff9aaa", "81e7dab0-274e-c20e-3d8f-5d818230c51a"


def test_a_claim_keeps_the_headings_above_it() -> None:
    # The shape of the M4 summary whose heading gave every drug the same date.
    answer = (
        f"The patient is 72 [{A}]. No visits are listed.\n\n"
        "**Active Medications (Prescribed 2026-12-12):**\n"
        f"*   **Cardiovascular:** Lisinopril [{A}], Simvastatin [{B}].\n"
        "*   Other:\n"
        f"    - Vitamin B12 [{B}]\n"
    )
    claims = split_claims(answer)
    heading = "Active Medications (Prescribed 2026-12-12)"
    assert [(c.text, c.under, c.ids) for c in claims] == [
        ("The patient is 72.", (), (A,)),
        ("No visits are listed.", (), ()),
        ("Cardiovascular: Lisinopril, Simvastatin.", (heading,), (A, B)),
        ("Vitamin B12", (heading, "Other"), (B,)),
    ]


def test_decimals_and_a_plain_lead_in_do_not_split_wrongly() -> None:
    claims = split_claims(f"Recent results:\n- HbA1c was 6.1 % on 2026-10-25 [{A}]")
    assert [(c.text, c.under) for c in claims] == [
        ("HbA1c was 6.1 % on 2026-10-25", ("Recent results",))
    ]


def test_prompt_numbers_sources_and_computes_the_age() -> None:
    sources: dict[str, dict[str, Any]] = {
        A: {"kind": "patient", "id": A, "rows": [{"id": A, "birth_date": "1954-12-17"}]},
        B: {"kind": "note", "id": B, "text": "[2026-01-02 | Plan]\nrest"},
    }
    prompt = judge_prompt(split_claims(f"Age 71 [{A}]. Rested."), sources, date(2026, 12, 16))
    assert '"age_years": 71' in prompt
    assert "S2: [2026-01-02 | Plan]\nrest" in prompt
    assert "1. (cites S1) Age 71." in prompt
    assert "2. (cites nothing; check it against every source) Rested." in prompt


def judge_replying(*contents: str) -> httpx.Client:
    replies = iter(contents)

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": next(replies)}}]})

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://judge/v1/")


def test_judge_retries_a_reply_that_skips_a_claim() -> None:
    one = {"n": 1, "reason": "", "verdict": "supported"}
    two = {"n": 2, "reason": "date", "verdict": "contradicted"}
    client = judge_replying(json.dumps({"verdicts": [one]}), json.dumps({"verdicts": [two, one]}))
    assert [v["verdict"] for v in ask_judge(client, "", 2)] == ["supported", "contradicted"]
    with pytest.raises(RuntimeError):
        ask_judge(judge_replying("", "not json"), "", 1)


def test_absences_are_set_aside_and_not_sent_to_the_judge() -> None:
    answer = f"HbA1c was 6.1% [{A}]. No active medications are listed in the chart."
    row = {"id": "x", "group": "g", "patient_id": "p", "answer": answer, "sources": {},
           "answered_on": "2026-12-16"}  # fmt: skip
    verdict = {"n": 1, "reason": "", "verdict": "supported"}
    judged = judged_row("open", row, judge_replying(json.dumps({"verdicts": [verdict]})))
    assert [c["verdict"] for c in judged["claims"]] == ["supported", "absence"]
    assert not is_absence(split_claims("No, the creatinine is stable at 1.2 mg/dL.")[0])


def test_an_answer_too_long_for_one_call_is_judged_in_halves() -> None:
    answer = f"HbA1c was 6.1% [{A}]. Blood pressure was 120/80 [{B}]."
    row = {"id": "x", "group": "g", "patient_id": "p", "answer": answer, "sources": {},
           "answered_on": "2026-12-16"}  # fmt: skip
    first, second = (
        json.dumps({"verdicts": [{"n": 1, "reason": "", "verdict": v}]})
        for v in ("supported", "contradicted")
    )
    judged = judged_row("summary", row, judge_replying("", "", first, second))
    assert [c["verdict"] for c in judged["claims"]] == ["supported", "contradicted"]


def claim(verdict: str, ids: list[str]) -> dict[str, Any]:
    return {"text": "x", "under": [], "ids": ids, "verdict": verdict, "reason": ""}


def test_stats_and_rubric() -> None:
    good = {"claims": [claim("supported", [A]), claim("not_a_claim", [])]}
    bad = {"claims": [claim("supported", [A]), claim("contradicted", [])]}
    stats = claim_stats([good, bad])
    assert (stats["claims"], stats["supported"], stats["contradicted"]) == (3, 0.667, 0.333)
    assert stats["answers_fully_supported"] == 0.5
    row = {"completeness": 0.9, "verified": True}
    assert all(rubric(row, good).values())
    assert rubric(row, bad) == {
        "complete": True,
        "no_invented_facts": False,
        "citations_present": False,
    }


def test_completeness_counts_a_cited_id_or_a_name() -> None:
    case = {
        "disorders": [{"name": "Obesity, class 2", "ids": [A]}, {"name": "Anemia", "ids": ["z"]}],
        "medications": [{"name": "lisinopril 10 MG Oral Tablet", "ids": ["m"]}],
    }
    scored = completeness(case, "Weight problem. On Lisinopril.", [A])
    assert scored == {"completeness": 0.667, "missing": ["Anemia"]}


def test_spot_check_sample_and_agreement() -> None:
    claims = [claim("contradicted", [])] * 3 + [claim("supported", [])] * 40
    chosen = pick(claims, random.Random(1))
    assert len(chosen) == 20
    assert sum(c["verdict"] == "contradicted" for c in chosen) == 3
    result = compare({1: "ok", 2: "bad", 3: "", 4: "ok"}, {1: False, 2: False, 3: True, 4: True})
    assert result["checked_by_hand"] == 3
    assert result["agreement"] == 0.333
    assert (result["judge_flagged_human_ok"], result["judge_passed_human_bad"]) == (1, 1)
