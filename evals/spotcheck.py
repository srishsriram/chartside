"""Human spot check of the faithfulness judge.

    uv run python -m evals.spotcheck sample --run-id m5-quality   # writes the CSV to fill in
    uv run python -m evals.spotcheck score                        # compares it with the judge

`sample` picks up to 10 claims the judge flagged and fills up to 20 with ones it passed,
shuffled. The CSV shows each claim and its sources but not the judge's verdict; the
verdicts go to a separate key file. A person fills in the `your_verdict` column with
"ok" or "bad". Nothing else may fill it in: the number only means something if a person
read the sources.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from datetime import date
from typing import Any

from evals.faithfulness import BAD, SUITES, source_text, with_age
from evals.run import RESULTS, read_jsonl

SHEET = RESULTS / "m5_spotcheck.csv"
KEY = RESULTS / "m5_spotcheck_key.json"
OUT = RESULTS / "m5_spotcheck.json"
SIZE = 20
MAX_FLAGGED = 10
SEED = 20261216


def pick(claims: list[dict[str, Any]], rng: random.Random) -> list[dict[str, Any]]:
    flagged = [c for c in claims if c["verdict"] in BAD]
    passed = [c for c in claims if c["verdict"] == "supported"]
    chosen = rng.sample(flagged, min(MAX_FLAGGED, len(flagged)))
    chosen += rng.sample(passed, min(SIZE - len(chosen), len(passed)))
    rng.shuffle(chosen)
    return chosen


def sample(run_id: str) -> None:
    if SHEET.exists():
        raise SystemExit(f"{SHEET} exists; delete it first if you really want a new sample")
    sources = {  # with the age, as the judge saw them
        row["id"]: {
            i: with_age(source, date.fromisoformat(row["answered_on"]))
            for i, source in row["sources"].items()
        }
        for suite in SUITES
        for row in read_jsonl(RESULTS / f"{suite}_{run_id}.jsonl")
    }
    judged = read_jsonl(RESULTS / f"faithfulness_{run_id}.jsonl")
    claims = [{**c, "answer_id": row["id"]} for row in judged for c in row["claims"]]
    chosen = pick(claims, random.Random(SEED))
    with SHEET.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(["n", "answer", "under", "claim", "sources", "your_verdict", "comment"])
        for n, c in enumerate(chosen, start=1):
            found = sources[c["answer_id"]]
            shown = [source_text(found[i]) for i in (c["ids"] or found) if i in found]
            under, text = " > ".join(c["under"]), "\n".join(shown)
            writer.writerow([n, c["answer_id"], under, c["text"], text, "", ""])
    key = [{"n": n, "verdict": c["verdict"], "reason": c["reason"]}
           for n, c in enumerate(chosen, start=1)]  # fmt: skip
    KEY.write_text(json.dumps({"run_id": run_id, "claims": key}, indent=2) + "\n", encoding="utf-8")
    print(f"{len(chosen)} claims to check in {SHEET}")


def compare(human: dict[int, str], judge: dict[int, bool]) -> dict[str, Any]:
    """Agreement on flagged or not, over the rows a person filled in."""
    filled = {n: v == "bad" for n, v in human.items() if v in ("ok", "bad")}
    agree = sum(1 for n, bad in filled.items() if judge[n] == bad)
    return {
        "claims": len(judge),
        "checked_by_hand": len(filled),
        "agreement": round(agree / len(filled), 3) if filled else None,
        "judge_flagged_human_ok": sum(1 for n, bad in filled.items() if judge[n] and not bad),
        "judge_passed_human_bad": sum(1 for n, bad in filled.items() if bad and not judge[n]),
    }


def score() -> None:
    key = json.loads(KEY.read_text(encoding="utf-8"))
    judge = {c["n"]: c["verdict"] in BAD for c in key["claims"]}
    with SHEET.open(encoding="utf-8-sig", newline="") as sheet:
        human = {int(r["n"]): r["your_verdict"].strip().lower() for r in csv.DictReader(sheet)}
    summary = {"suite": "spotcheck", "run_id": key["run_id"], **compare(human, judge)}
    print(json.dumps(summary, indent=2))
    if summary["checked_by_hand"]:
        OUT.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["sample", "score"])
    parser.add_argument("--run-id")
    args = parser.parse_args()
    if args.command == "score":
        score()
    elif args.run_id:
        sample(args.run_id)
    else:
        parser.error("--run-id is required for sample")


if __name__ == "__main__":
    main()
