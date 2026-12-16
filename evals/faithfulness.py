"""Is every claim in an answer backed by the sources it cites?

    uv run --env-file .env python -m evals.faithfulness check                # measure the judge
    uv run --env-file .env python -m evals.faithfulness judge --run-id <id>  # grade one run

The citation check in the agent only confirms that cited ids came from a tool. Here a
model reads each claim next to its sources. The answers come from the `summary` and
`open` suites, which store the text of every source they cite.

An answer is split into claims, one per sentence or bullet, and each claim keeps the
headings above it: "Active Medications (Prescribed 2026-12-12)" is a claim about every
drug listed below it, and was wrong for four of nine in M4.

"No active medications are listed" cites nothing and no source can confirm it, so such
statements are counted as absences and not judged. A summary that wrongly says there are
none loses completeness instead.

The judge is the local 26B, which also wrote some of the answers it grades. `check` runs
it over claims whose verdicts are known, and the human spot check (evals/spotcheck.py)
samples its verdicts. Report those numbers next to any faithfulness number.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from agent.citations import BRACKETS, cited_ids
from evals.run import EVALS, RESULTS, append_row, rate, read_jsonl
from evals.scoring import NO_MEDICATIONS, NOT_FOUND

CHECK_CASES = EVALS / "datasets" / "judge_check.jsonl"
SUITES = ("summary", "open")
VERDICTS = ["supported", "contradicted", "not_in_source", "not_a_claim"]
BAD = {"contradicted", "not_in_source"}
COMPLETE_ENOUGH = 0.8
MAX_TOKENS = 8192
ATTEMPTS = 2

PROMPT = """You check whether statements about one patient are backed by the sources given.

Each statement has an optional "under" line: the headings it appears below. A heading is part
of every statement under it. If a heading gives a date, a status or a drug class, it must be
true of each item in the statement.

Compare values, units, dates, drug names, doses and statuses. Use only the sources, never your
own medical knowledge. A number written with fewer decimals than the source is correct if it
is the source's value rounded: 1.2 is correct for 1.24 and for 1.16, and wrong for 1.31.
Give one verdict per statement:
- supported: the sources state every part of it. Plain rewording, rounding and obvious
  comparisons (higher, lower, unchanged) are fine.
- contradicted: a source says something different for any part of it, even if the rest is right.
- not_in_source: no source mentions some part of it, and none disagrees with it.
- not_a_claim: it states no fact about the patient or a guideline (an offer to help, a title, or
  a remark that something is not in the chart).

In "reason", name the part that fails and what the source says, in under 25 words."""

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": {"type": "integer"},
                    "reason": {"type": "string"},
                    "verdict": {"type": "string", "enum": VERDICTS},
                },
                "required": ["n", "reason", "verdict"],
            },
        }
    },
    "required": ["verdicts"],
}

# "No visits were listed", not the "No, ..." that answers a yes/no question.
NOTHING_THERE = re.compile(r"^(?:there (?:is|are|was|were) )?no\s", re.IGNORECASE)
HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
BOLD_HEADING = re.compile(r"^\*\*([^*]+)\*\*:?\s*$")
BULLET = re.compile(r"^(\s*)(?:[-*\u2022]|\d+\.)\s+(.*)$")
SENTENCE_END = re.compile(r"(?<=[a-z0-9\])%][.!?])\s+(?=[A-Z*])")


@dataclass(frozen=True)
class Claim:
    text: str
    under: tuple[str, ...]
    ids: tuple[str, ...]


def plain(text: str) -> str:
    """Without citations or bold markers."""
    text = BRACKETS.sub(lambda m: "" if cited_ids(m.group(0)) else m.group(0), text)
    text = re.sub(r"\s+([.,;:])", r"\1", text.replace("**", ""))
    return re.sub(r"\s+", " ", text).strip()


def split_claims(answer: str) -> list[Claim]:
    """Sentences and bullets, each with the headings (and parent bullets) above it."""
    claims: list[Claim] = []
    heading = ""
    parents: list[tuple[int, str]] = []  # (indent, text) of bullets ending in a colon
    for line in answer.splitlines():
        if not line.strip():
            continue
        title = HEADING.match(line.strip()) or BOLD_HEADING.match(line.strip())
        if title:
            heading, parents = plain(title.groups()[-1]).rstrip(":"), []
            continue
        bullet = BULLET.match(line)
        indent, body = (len(bullet.group(1)), bullet.group(2)) if bullet else (0, line.strip())
        parents = [(depth, text) for depth, text in parents if depth < indent] if bullet else []
        under = tuple(t for t in (heading, *(text for _, text in parents)) if t)
        if plain(body).endswith(":"):
            lead = plain(body).rstrip(":")
            if bullet:
                parents.append((indent, lead))
            else:
                heading = lead
            continue
        for sentence in SENTENCE_END.split(body):
            if text := plain(sentence):
                claims.append(Claim(text, under, tuple(cited_ids(sentence))))
    return claims


def is_absence(claim: Claim) -> bool:
    patterns = (NOTHING_THERE, NO_MEDICATIONS, NOT_FOUND)
    return not claim.ids and any(p.search(claim.text) for p in patterns)


def is_fact(judged_claim: dict[str, Any]) -> bool:
    return judged_claim["verdict"] not in ("not_a_claim", "absence")


def with_age(source: dict[str, Any], today: date) -> dict[str, Any]:
    """The age the demographics tool computed, which the stored source lacks."""
    if source.get("kind") != "patient":
        return source
    born = date.fromisoformat(source["rows"][0]["birth_date"])
    years = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return {**source, "age_years": years}


def source_text(source: dict[str, Any]) -> str:
    """What the model was shown: the chunk, not the whole note around it."""
    if "text" in source:
        return str(source["text"])
    hidden = ("id", "code")
    rows = [{k: v for k, v in r.items() if k not in hidden and v is not None}
            for r in source["rows"]]  # fmt: skip
    extra = {"age_years": source["age_years"]} if "age_years" in source else {}
    return f"{source['kind']}: " + json.dumps([{**r, **extra} for r in rows], ensure_ascii=False)


def judge_prompt(claims: list[Claim], sources: dict[str, dict[str, Any]], today: date) -> str:
    """Sources are numbered once; a claim names the ones it cites, or none."""
    numbers = {source_id: f"S{i}" for i, source_id in enumerate(sources, start=1)}
    lines = ["SOURCES"]
    for source_id, source in sources.items():
        lines.append(f"{numbers[source_id]}: {source_text(with_age(source, today))}")
    lines.append("\nSTATEMENTS")
    for n, claim in enumerate(claims, start=1):
        cites = ", ".join(numbers[i] for i in claim.ids if i in numbers)
        where = f"cites {cites}" if cites else "cites nothing; check it against every source"
        under = f" | under: {' > '.join(claim.under)}" if claim.under else ""
        lines.append(f"{n}. ({where}{under}) {claim.text}")
    return "\n".join(lines)


def ask_judge(client: httpx.Client, prompt: str, n_claims: int) -> list[dict[str, Any]]:
    """One verdict per claim, in order. Retried when a reply is cut off or misses a claim."""
    body = {
        "model": "judge",
        "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "verdicts", "strict": True, "schema": SCHEMA},
        },
    }
    for attempt in range(ATTEMPTS):
        reply = client.post("chat/completions", json={**body, "seed": attempt})
        if reply.is_client_error:  # a prompt too long for the context: retrying won't help
            raise RuntimeError(f"judge refused: {reply.text[:200]}")
        reply.raise_for_status()
        try:
            verdicts = json.loads(reply.json()["choices"][0]["message"]["content"])["verdicts"]
            by_n = {v["n"]: v for v in verdicts}
            return [by_n[n] for n in range(1, n_claims + 1)]
        except (ValueError, KeyError, TypeError):
            continue
    raise RuntimeError(f"no usable verdicts after {ATTEMPTS} attempts")


def needed_sources(claims: list[Claim], sources: dict[str, Any]) -> dict[str, Any]:
    """The cited sources, or all of them when some claim has to be checked against every one."""
    if any(not claim.ids for claim in claims):
        return sources
    cited = {i for claim in claims for i in claim.ids}
    return {i: source for i, source in sources.items() if i in cited}


def judge_claims(
    client: httpx.Client, claims: list[Claim], sources: dict[str, Any], today: date
) -> list[dict[str, Any]]:
    """All claims in one call. If the judge can't finish (long answers exhaust its tokens),
    each half is judged on its own, so long answers aren't dropped from the results."""
    try:
        return ask_judge(client, judge_prompt(claims, sources, today), len(claims))
    except RuntimeError:
        if len(claims) == 1:
            raise
    middle = len(claims) // 2
    return [
        verdict
        for half in (claims[:middle], claims[middle:])
        for verdict in judge_claims(client, half, needed_sources(half, sources), today)
    ]


def judge_client() -> httpx.Client:
    base_url = os.environ["LLM_BASE_URL"].rstrip("/") + "/"
    return httpx.Client(base_url=base_url, timeout=900)


def judged_row(suite: str, row: dict[str, Any], client: httpx.Client) -> dict[str, Any]:
    claims = split_claims(row["answer"])
    to_judge = [claim for claim in claims if not is_absence(claim)]
    started = time.perf_counter()
    judged: list[dict[str, Any]] = []
    if to_judge:
        today = date.fromisoformat(row["answered_on"])
        judged = judge_claims(client, to_judge, row["sources"], today)
    remaining = iter(judged)
    absence = {"verdict": "absence", "reason": ""}
    verdicts = [absence if is_absence(claim) else next(remaining) for claim in claims]
    return {
        "id": row["id"],
        "suite": suite,
        "group": row["group"],
        "patient_id": row["patient_id"],
        "claims": [
            {
                "text": claim.text,
                "under": list(claim.under),
                "ids": list(claim.ids),
                "verdict": verdict["verdict"],
                "reason": verdict["reason"],
            }
            for claim, verdict in zip(claims, verdicts, strict=True)
        ],
        "judge_s": round(time.perf_counter() - started, 1),
    }


def judge_run(run_id: str) -> Path:
    """Judge every stored answer of one run. Resumable, like the suites themselves."""
    out = RESULTS / f"faithfulness_{run_id}.jsonl"
    done = {row["id"] for row in read_jsonl(out)}
    with judge_client() as client:
        for suite in SUITES:
            for row in read_jsonl(RESULTS / f"{suite}_{run_id}.jsonl"):
                if row["id"] in done:
                    continue
                try:
                    judged = judged_row(suite, row, client)
                except RuntimeError as exc:  # recorded, so the summary counts it
                    judged = {"id": row["id"], "suite": suite, "error": str(exc), "claims": []}
                append_row(out, judged)
                bad = sum(1 for c in judged["claims"] if c["verdict"] in BAD)
                print(f"  {row['id']}: {len(judged['claims'])} claims, {bad} flagged", flush=True)
    return out


def claim_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    facts = [c for r in rows for c in r["claims"] if is_fact(c)]
    judged = [r for r in rows if "error" not in r]
    share = lambda n: round(n / len(facts), 3) if facts else None  # noqa: E731
    return {
        "answers": len(judged),
        "claims": len(facts),
        "absences_not_judged": sum(
            1 for r in rows for c in r["claims"] if c["verdict"] == "absence"
        ),
        "supported": share(sum(1 for c in facts if c["verdict"] == "supported")),
        "contradicted": share(sum(1 for c in facts if c["verdict"] == "contradicted")),
        "not_in_source": share(sum(1 for c in facts if c["verdict"] == "not_in_source")),
        "claims_with_citation": share(sum(1 for c in facts if c["ids"])),
        "answers_fully_supported": rate(
            [{"ok": not any(c["verdict"] in BAD for c in r["claims"])} for r in judged], "ok"
        ),
    }


def rubric(summary_row: dict[str, Any], judged: dict[str, Any]) -> dict[str, bool]:
    """The three parts of the summary rubric; a summary passes when all hold."""
    facts = [c for c in judged["claims"] if is_fact(c)]
    return {
        "complete": summary_row["completeness"] >= COMPLETE_ENOUGH,
        "no_invented_facts": bool(facts) and not any(c["verdict"] in BAD for c in facts),
        "citations_present": bool(summary_row["verified"]) and all(c["ids"] for c in facts),
    }


def summarize_run(run_id: str) -> dict[str, Any]:
    rows = read_jsonl(RESULTS / f"faithfulness_{run_id}.jsonl")
    by_id = {r["id"]: r for r in rows if "error" not in r}
    graded = [
        rubric(row, by_id[row["id"]])
        for row in read_jsonl(RESULTS / f"summary_{run_id}.jsonl")
        if row["id"] in by_id
    ]
    parts = {key: rate(graded, key) for key in graded[0]} if graded else {}
    passed = rate([{"ok": all(g.values())} for g in graded], "ok")
    return {
        "suite": "faithfulness",
        "run_id": run_id,
        "judge": "local MedGemma 2 26B-A4B (quality profile)",
        "n": len(rows),
        "judge_errors": sum(1 for r in rows if "error" in r),
        "all": claim_stats(rows),
        "by_suite": {s: claim_stats([r for r in rows if r["suite"] == s]) for s in SUITES},
        "summary_rubric": {
            "n": len(graded), "complete_means": COMPLETE_ENOUGH, **parts, "pass": passed
        },
        "per_case_file": f"faithfulness_{run_id}.jsonl",
    }  # fmt: skip


def check_judge(out: Path | None) -> dict[str, Any]:
    """Run the judge over claims with known verdicts, one answer-sized case at a time."""
    caught = missed = cleared = false_alarms = 0
    wrong: list[dict[str, Any]] = []
    with judge_client() as client:
        for case in read_jsonl(CHECK_CASES):
            claims = [Claim(c["text"], tuple(c["under"]), tuple(c["ids"])) for c in case["claims"]]
            prompt = judge_prompt(claims, case["sources"], date.fromisoformat(case["on"]))
            verdicts = ask_judge(client, prompt, len(claims))
            for claim, verdict in zip(case["claims"], verdicts, strict=True):
                flagged = verdict["verdict"] in BAD
                if claim["bad"]:
                    caught, missed = caught + flagged, missed + (not flagged)
                else:
                    cleared, false_alarms = cleared + (not flagged), false_alarms + flagged
                if flagged != claim["bad"]:
                    wrong.append({"case": case["id"], "text": claim["text"], **verdict,
                                  "expected_bad": claim["bad"]})  # fmt: skip
            print(f"  {case['id']}: done", flush=True)
    summary = {
        "suite": "judge_check",
        "judge": "local MedGemma 2 26B-A4B (quality profile)",
        "bad_claims": caught + missed,
        "good_claims": cleared + false_alarms,
        "errors_caught": round(caught / (caught + missed), 3),
        "false_alarm_rate": round(false_alarms / (cleared + false_alarms), 3),
        "wrong_verdicts": wrong,
    }
    if out:
        out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["check", "judge"])
    parser.add_argument("--run-id")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.command == "check":
        print(json.dumps(check_judge(args.out), indent=2))
        return
    if not args.run_id:
        parser.error("--run-id is required for judge")
    judge_run(args.run_id)
    summary = summarize_run(args.run_id)
    print(json.dumps(summary, indent=2))
    if args.out:
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
