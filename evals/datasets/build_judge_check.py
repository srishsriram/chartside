"""Build judge_check.jsonl: claims with known verdicts, to measure the faithfulness judge.

    uv run --env-file .env python -m evals.datasets.build_judge_check

Claims are written from chart rows by template, so their truth is known. Every second
one is then broken in one place: a value, a date, a drug or a status. Two cases copy
real errors that earlier checks missed: the M4 summary that dated nine medications with
one heading, and the M3 answer that gave a 38-year-old the 65+ flu vaccine advice.
"""

from __future__ import annotations

import json
import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from agent.chart import ChartReader
from agent.config import load_settings
from mcp_server.fhir_queries import run_fhir_query

OUT = Path(__file__).resolve().parent / "judge_check.jsonl"
# Changed once, after the first set was used to fix the judge's rounding rule, so the
# reported numbers come from patients the prompt was not tuned on.
SEED = 20261217
N_CASES = 6
WRONG_DATES_PATIENT = "81e7dab0-274e-c20e-2644-5c147739ad24"

Claim = dict[str, Any]


def short(display: str) -> str:
    return display.split(" (")[0]


def rounded(value: float) -> str:
    """One decimal, halves up: 0.85 is written 0.9, as a clinician would."""
    return str(Decimal(str(value)).quantize(Decimal("0.1"), ROUND_HALF_UP))


def claim(text: str, ids: list[str], bad: bool, under: tuple[str, ...] = ()) -> Claim:
    return {"text": text, "under": list(under), "ids": ids, "bad": bad}


def lab_claims(labs: list[dict[str, Any]], rng: random.Random) -> list[Claim]:
    newest, older = labs[0], labs[-1]
    name, unit, value = newest["display"], newest["unit"], rounded(newest["value"])
    wrong_value = rounded(newest["value"] * rng.choice([0.7, 1.4]))
    return [
        claim(f"{name} was {value} {unit} on {newest['date']}.", [newest["id"]], False),
        claim(f"The {name} on {newest['date']} was {wrong_value} {unit}.", [newest["id"]], True),
        claim(
            f"An earlier {older['display']} on {older['date']} was {rounded(older['value'])} "
            f"{older['unit']}.",
            [older["id"]],
            False,
        ),
    ]


def chart_claims(conn: Any, patient: str, rng: random.Random) -> list[Claim] | None:
    """Six claims about one patient, three of them broken, or None if the chart is thin."""
    labs = run_fhir_query(conn, patient, "labs", name="creatinine", limit=20)
    medications = run_fhir_query(conn, patient, "active_medications")
    problems = run_fhir_query(conn, patient, "problem_list")
    if len({r["date"] for r in labs}) < 2 or len(medications) < 2 or len(problems) < 2:
        return None
    drug, other_drug = rng.sample(medications, 2)
    problem = rng.choice(problems)
    claims = lab_claims(labs, rng)
    if short(drug["display"]) == short(other_drug["display"]):
        return None
    claims += [
        claim(f"Active medication: {other_drug['display']}.", [drug["id"]], True),
        claim(f"{short(problem['display'])}, since {problem['onset']}.", [problem["id"]], False),
        claim(f"{short(problem['display'])} has resolved.", [problem["id"]], True),
    ]
    rng.shuffle(claims)
    return claims


def wrong_dates_case(conn: Any) -> list[Claim]:
    """M4: one date in the heading, right for some of the drugs below it."""
    rows = run_fhir_query(conn, WRONG_DATES_PATIENT, "active_medications")
    newest = max(r["prescribed_on"] for r in rows)
    current = [r for r in rows if r["prescribed_on"] == newest]
    older = [r for r in rows if r["prescribed_on"] != newest]
    heading = (f"Active Medications (Prescribed {newest})",)
    names = lambda group: ", ".join(r["display"].split(" / ")[0] for r in group)  # noqa: E731
    ids = lambda group: [r["id"] for r in group]  # noqa: E731
    return [
        claim(names(current[:2]), ids(current[:2]), False, heading),
        claim(names(current[2:3] + older[:2]), ids(current[2:3] + older[:2]), True, heading),
        claim(names(older[2:]), ids(older[2:]), True, heading),
    ]


def flu_case(conn: Any) -> tuple[str, list[Claim]]:
    """M3: the 65+ preference given to a 38-year-old."""
    patient = conn.execute(
        "SELECT id FROM patients WHERE date_part('year', age(birth_date)) = 38 ORDER BY id LIMIT 1"
    ).fetchone()["id"]
    chunk = conn.execute(
        "SELECT id FROM chunks WHERE source_type = 'guideline' AND text LIKE %s "
        "ORDER BY id LIMIT 1",
        ("%Influenza inactivated (IIV3, ccIIV3)%65 years: 1 dose annually%",),
    ).fetchone()["id"]
    preferred = "HD-IIV3, RIV3 or aIIV3 is the preferred flu vaccine"
    return patient, [
        claim(f"For this 38-year-old, {preferred}.", [patient, chunk], True),
        claim("One dose of influenza vaccine a year is recommended at this age.",
              [patient, chunk], False),
        claim(f"At 65 and older, {preferred}.", [chunk], False),
    ]  # fmt: skip


async def build() -> list[dict[str, Any]]:
    from datetime import date

    from psycopg.rows import dict_row

    reader = ChartReader(load_settings().database_url)
    rng = random.Random(SEED)
    chosen: list[tuple[str, list[Claim]]] = []
    with reader.connect() as conn:
        conn.row_factory = dict_row  # type: ignore[assignment]
        patients = [r["id"] for r in conn.execute("SELECT id FROM patients ORDER BY id")]
        rng.shuffle(patients)
        for patient in patients:
            if len(chosen) < N_CASES and (claims := chart_claims(conn, patient, rng)):
                chosen.append((patient, claims))
        chosen.append((WRONG_DATES_PATIENT, wrong_dates_case(conn)))
        chosen.append(flu_case(conn))
    rows: list[dict[str, Any]] = []
    for i, (patient, claims) in enumerate(chosen):
        sources: dict[str, Any] = {}
        for source_id in [i for c in claims for i in c["ids"]]:
            source = await reader.source(patient, source_id)
            assert source is not None, source_id
            sources[source_id] = {k: v for k, v in source.items() if k != "note_text"}
        rows.append({"id": f"check-{i}", "on": date.today().isoformat(),
                     "claims": claims, "sources": sources})  # fmt: skip
    return rows


def main() -> None:
    import asyncio

    rows = asyncio.run(build())
    with OUT.open("w", encoding="utf-8", newline="\n") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    claims = [c for row in rows for c in row["claims"]]
    print(f"{len(rows)} cases, {len(claims)} claims, {sum(c['bad'] for c in claims)} bad")


if __name__ == "__main__":
    main()
