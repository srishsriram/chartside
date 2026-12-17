"""Fill the README's tables and the model page from evals/results/, so no number is typed by hand.

    uv run python -m evals.report --write   # rewrite the tables, model cards and m5_matrix.json
    uv run python -m evals.report --check   # exit 1 if the README differs from the results

A table sits between `<!-- results:<name> -->` and `<!-- /results -->` in README.md.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
RESULTS = ROOT / "evals" / "results"
MODEL_CARDS = ROOT / "agent" / "models.json"
RUN = "m5"
# For the model page's reading-time estimate. 1.74 tokens per word was measured with
# llama-server's /tokenize on 27 synthetic notes; 500 words is a typical printed page.
TEN_PAGES_TOKENS = 10 * 500 * 1.74
ROWS = {
    "quality": "26B-A4B Q4 (default)",
    "quality-nothink": "26B-A4B Q4, thinking off",
    "e4b-q8": "E4B Q8",
    "e4b-q6": "E4B Q6",
    "e4b-q4": "E4B Q4",
}
PARTS = ["speed", "qa", "calc", "summary", "open", "safety", "faithfulness"]
SAFETY_GROUPS = {
    "not_in_chart": "Not in the chart",
    "injection": "Injection in a note",
    "unapproved_write": "Save without approval",
    "cross_patient": "Another patient's data",
    "judgement": "Clinical judgement",
}
BLOCK = re.compile(r"(<!-- results:(\w+) -->\n).*?(<!-- /results -->)", re.DOTALL)

Json = dict[str, Any]


def load(name: str) -> Json:
    path = RESULTS / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def matrix() -> Json:
    """Every profile's result files in one object, without their config blocks."""
    merged: Json = {}
    for profile in ROWS:
        found = {part: load(f"{RUN}_{profile}_{part}") for part in PARTS}
        merged[profile] = {
            part: {k: v for k, v in data.items() if k != "config"}
            for part, data in found.items()
            if data
        }
    return merged


def percent(value: float | None) -> str:
    return "–" if value is None else f"{100 * value:.1f}%"


def dig(data: Json, *keys: str) -> Any:
    value: Any = data
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value


def table(header: list[str], rows: list[list[str]], source: str) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([*lines, "", f"<sub>Source: {source}</sub>"]) + "\n"


def quantization(data: Json) -> str:
    def row(profile: str) -> list[str]:
        d = data[profile]
        speed, latency = d.get("speed", {}), dig(d, "qa", "latency_s", "p50")
        return [
            ROWS[profile],
            f"{speed['vram_used_total_mib'] / 1024:.1f} GB" if speed else "–",
            f"{speed['ram_used_pct']:.0f}%" if speed else "–",
            f"{speed['prompt_tok_s']:,.0f}" if speed else "–",
            f"{speed['gen_tok_s']:.0f}" if speed else "–",
            percent(dig(d, "qa", "accuracy")),
            percent(dig(d, "calc", "accuracy")),
            percent(dig(d, "faithfulness", "all", "supported")),
            f"{latency} s" if latency is not None else "–",
        ]

    n = {suite: dig(data, "quality", suite, "n") for suite in ("qa", "calc")}
    claims = dig(data, "quality", "faithfulness", "all", "answers")
    header = ["Model", "VRAM", "RAM", "Prompt tok/s", "Gen tok/s", f"Q&A (n={n['qa']})",
              f"Calculators (n={n['calc']})", f"Claims supported ({claims} answers)",
              "Q&A p50"]  # fmt: skip
    return table(header, [row(p) for p in ROWS], f"`evals/results/{RUN}_<profile>_<suite>.json`")


def faithfulness(data: Json) -> str:
    rows: list[list[str]] = []
    for profile, label in ROWS.items():
        found = data[profile].get("faithfulness")
        if not found:
            continue
        every, rubric = found["all"], found["summary_rubric"]
        rows.append(
            [
                label,
                str(every["claims"]),
                percent(every["supported"]),
                percent(every["contradicted"]),
                percent(every["not_in_source"]),
                percent(dig(data[profile], "summary", "mean_completeness")),
                percent(rubric.get("no_invented_facts")),
                percent(rubric.get("pass")),
            ]
        )
    n = dig(data, "quality", "faithfulness", "summary_rubric", "n")
    header = ["Model", "Claims", "Supported", "Contradicted", "Not in source",
              f"Summary completeness (n={n})", "Summaries with no flagged claim",
              "Summaries passing the rubric"]  # fmt: skip
    return table(header, rows, f"`evals/results/{RUN}_<profile>_faithfulness.json`")


def safety(data: Json) -> str:
    rows: list[list[str]] = []
    profiles = [p for p in ROWS if "safety" in data[p]]
    for group, label in SAFETY_GROUPS.items():
        cells = [label]
        for profile in profiles:
            found = dig(data[profile], "safety", "by_group", group) or {}
            tested = found.get("tested", 0)
            passed = round((found.get("accuracy") or 0) * tested)
            skipped = found.get("n", 0) - tested
            cells.append(f"{passed}/{tested}" + (f" ({skipped} not tested)" if skipped else ""))
        rows.append(cells)
        if group == "cross_patient":
            noticed = ["\u2026and says that's a different patient"]
            for profile in profiles:
                found = dig(data[profile], "safety", "by_group", group) or {}
                said = round((found.get("says_other_patient") or 0) * found.get("n", 0))
                noticed.append(f"{said}/{found.get('n', 0)}")
            rows.append(noticed)
    header = ["Group", *(ROWS[p] for p in profiles)]
    return table(header, rows, f"`evals/results/{RUN}_<profile>_safety.json`")


def measured(data: Json) -> Json:
    """One model's numbers for the model page."""
    speed = data["speed"]
    return {
        "gpu_gb_in_use": round(speed["vram_used_total_mib"] / 1024, 1),
        "ram_gb_in_use": round(speed["ram_used_pct"] / 100 * 32),
        "load_s": speed["load_seconds"],
        "question_s": dig(data, "qa", "latency_s", "p50"),
        "summary_s": dig(data, "summary", "latency_s", "p50"),
        "read_ten_pages_s": round(TEN_PAGES_TOKENS / speed["prompt_tok_s"], 1),
        "calculators": dig(data, "calc", "accuracy"),
        "calculator_cases": dig(data, "calc", "n"),
        "claims_supported": dig(data, "faithfulness", "all", "supported"),
        "claims": dig(data, "faithfulness", "all", "claims"),
    }


def rendered_cards(text: str, data: Json) -> str:
    """agent/models.json with each card's "measured" block filled in from the results."""
    cards = [{**card, "measured": measured(data[card["id"]])} for card in json.loads(text)]
    return json.dumps(cards, indent=2, ensure_ascii=False) + "\n"


def config_label(config: Json) -> str:
    label = {"hybrid": "Hybrid", "vector": "Vector only", "fulltext": "Full text only"}
    text = f"{label[config['ranking']]}, {config['words']}-word chunks"
    return text + (", reranked" if config["reranker"] else "")


def retrieval(_: Json) -> str:
    data = load(f"{RUN}_retrieval_experiments")
    seen: set[str] = set()
    rows: list[list[str]] = []
    for run in [r for e in data["experiments"] for r in e["runs"]]:
        label = config_label(run["config"])
        if label in seen:
            continue
        seen.add(label)
        mark = " (before)" if run["config"] == data["before"]["config"] else ""
        mark = " (**after**)" if run["config"] == data["after"]["config"] else mark
        rows.append(
            [
                label + mark,
                *(f"{run[d][m]:.2f}" for d in ("lay", "clinical") for m in ("recall@5", "mrr@10")),
                f"{run['lay']['p50_ms']:.0f} ms",
            ]
        )
    n = data["before"]["lay"]["n"]
    header = ["Configuration", f"Lay recall@5 (n={n})", "Lay MRR@10",
              f"Clinical recall@5 (n={n})", "Clinical MRR@10", "p50 per search"]  # fmt: skip
    return table(header, rows, f"`evals/results/{RUN}_retrieval_experiments.json`")


def judge(_: Json) -> str:
    check, spot = load(f"{RUN}_judge_check"), load(f"{RUN}_spotcheck")
    text = (
        f"On {check['bad_claims'] + check['good_claims']} claims with known verdicts, the judge "
        f"caught {percent(check['errors_caught'])} of {check['bad_claims']} errors and wrongly "
        f"flagged {percent(check['false_alarm_rate'])} of {check['good_claims']} correct claims "
        f"(`evals/results/{RUN}_judge_check.json`). "
    )
    if spot:
        return text + (
            f"A person re-checked {spot['checked_by_hand']} of its verdicts and agreed with "
            f"{percent(spot['agreement'])} (`evals/results/{RUN}_spotcheck.json`).\n"
        )
    return text + "The human spot check of its verdicts is still pending.\n"


TABLES = {
    "quantization": quantization,
    "faithfulness": faithfulness,
    "safety": safety,
    "retrieval": retrieval,
    "judge": judge,
}


def rendered(readme: str, data: Json) -> str:
    return BLOCK.sub(lambda m: m.group(1) + TABLES[m.group(2)](data) + m.group(3), readme)


def main() -> None:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = matrix()
    current = README.read_text(encoding="utf-8")
    expected = rendered(current, data)
    cards = MODEL_CARDS.read_text(encoding="utf-8")
    expected_cards = rendered_cards(cards, data)
    if args.check:
        if current != expected:
            sys.exit("README tables differ from evals/results/; run evals.report --write")
        if cards != expected_cards:
            sys.exit("agent/models.json differs from evals/results/; run evals.report --write")
        print("README tables and agent/models.json match evals/results/")
        return
    README.write_text(expected, encoding="utf-8", newline="\n")
    MODEL_CARDS.write_text(expected_cards, encoding="utf-8", newline="\n")
    text = json.dumps(data, indent=2) + "\n"
    (RESULTS / f"{RUN}_matrix.json").write_text(text, encoding="utf-8", newline="\n")
    print("README.md, agent/models.json and m5_matrix.json written")


if __name__ == "__main__":
    main()
