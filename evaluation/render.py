"""Produce a portable SVG plot from observed tables without extra dependencies."""

import csv
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "results"


def table(name):
    path = ROOT / name
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def main():
    bars = []
    planned = (table("intent.csv") or table("intent_mock.csv")) + table(
        "intent_hybrid.csv"
    )
    for mode in sorted({r["mode"] for r in planned}):
        items = [r for r in planned if r["mode"] == mode]
        bars.append(
            (
                mode.capitalize() + " exact plans",
                sum(r["parameters_correct"] == "True" for r in items),
                len(items),
            )
        )
    spoken = [r for r in table("speech.csv") if not r.get("error")]
    if spoken:
        bars.append(
            (
                "Speech command matches",
                sum(r["exact_command_match"] == "True" for r in spoken),
                len(spoken),
            )
        )
    matches = table("meeting.csv")
    if matches:
        bars.append(
            (
                "Meeting action recall",
                sum(int(r["matched_actions"]) for r in matches),
                sum(int(r["expected_actions"]) for r in matches),
            )
        )
    rag = table("rag.csv")
    if rag:
        bars.append(
            ("RAG cases correct", sum(r["correct"] == "True" for r in rag), len(rag))
        )
    if not bars:
        raise RuntimeError("Run the evaluation first.")
    w, h = 760, 120 + len(bars) * 54
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Observed benchmark results">',
        f'<rect width="{w}" height="{h}" fill="#fff"/>',
        '<text x="24" y="34" font-size="24" font-weight="bold" font-family="Segoe UI,sans-serif" fill="#142a27">Phase 10 controlled evaluation</text>',
        '<text x="24" y="58" font-size="14" font-family="Segoe UI,sans-serif" fill="#526863">Observed correct cases / eligible cases</text>',
    ]
    for i, (label, n, total) in enumerate(bars):
        y = 82 + i * 54
        size = 343 * n / max(total, 1)
        parts.extend(
            (
                f'<text x="24" y="{y + 17}" font-size="15" font-family="Segoe UI,sans-serif" fill="#142a27">{escape(label)}</text>',
                f'<rect x="250" y="{y}" width="343" height="23" rx="5" fill="#e2ebe7"/>',
                f'<rect x="250" y="{y}" width="{size:.2f}" height="23" rx="5" fill="#12685b"/>',
                f'<text x="610" y="{y + 17}" font-size="15" font-family="Segoe UI,sans-serif" fill="#142a27">{n}/{total} ({n / max(total, 1):.0%})</text>',
            )
        )
    parts.append("</svg>")
    (ROOT / "observed-results.svg").write_text("\n".join(parts), encoding="utf-8")


if __name__ == "__main__":
    main()
