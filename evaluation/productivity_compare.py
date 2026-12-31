"""Use a fixed keyword baseline for API-level lookup, without a human savings claim."""

import csv
import json
import re
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"


def words(text):
    return set(re.findall(r"[A-Za-z0-9]+", text.casefold())) - {
        "what",
        "which",
        "when",
        "where",
        "who",
        "how",
        "is",
        "did",
        "the",
        "to",
        "a",
        "of",
        "in",
        "will",
        "does",
    }


def main():
    data = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    with (RESULTS / "rag.csv").open(newline="", encoding="utf-8") as stream:
        measurements = {row["id"]: row for row in csv.DictReader(stream)}
    output = []
    for case in data["questions"]:
        query = words(case["question"])
        start = perf_counter()
        ranking = sorted(
            data["documents"],
            key=lambda doc: len(query & words(doc["title"] + " " + doc["text"])),
            reverse=True,
        )
        selected = (
            ranking[0]
            if ranking and query & words(ranking[0]["title"] + " " + ranking[0]["text"])
            else None
        )
        baseline_ms = round((perf_counter() - start) * 1000, 3)
        correctness = (
            selected["id"] in case["relevant"] if selected else not case["relevant"]
        )
        rag = measurements[case["id"]]
        output.append(
            {
                "id": case["id"],
                "task": "fact source selection",
                "keyword_ms": baseline_ms,
                "rag_api_ms": rag["ms"],
                "keyword_candidates": len(ranking),
                "rag_cited_sources": len([v for v in rag["ranked"].split(",") if v]),
                "keyword_source_correct": correctness,
                "rag_answer_correct": rag["correct"],
            }
        )
    with (RESULTS / "productivity_keyword_baseline.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)


if __name__ == "__main__":
    main()
