"""Save four real logs as examples for the app, with their tasks held out of training.

    python -m detector.build_examples path/to/MAD_full_dataset.json    (then re-run detector.train)

They were picked on purpose to show one hit, one clean run, one false alarm and one miss, so they
illustrate behaviour and say nothing about accuracy. Logs: MAST-Data (CC BY 4.0), split into turns.
"""
import json
import sys
from pathlib import Path

from .build_features import task_of
from .parse import parse

OUT = Path(__file__).resolve().parent / "examples"
PICKS = {
    ("AG2", "GPT-4o", "Olympiad", 185): ("hit", "Stuck on the same error"),
    ("AG2", "GPT-4o", "Olympiad", 201): ("clean", "Error, then a recovery"),
    ("ChatDev", "GPT-4o", "ProgramDev", 29): ("false_alarm", "Review rounds that look like a loop"),
    ("AG2", "GPT-4o", "Olympiad", 28): ("miss", "A loop the detector misses"),
}


def main(path):
    OUT.mkdir(exist_ok=True)
    index = []
    for r in json.loads(Path(path).read_text(encoding="utf-8")):
        pick = PICKS.get((r["mas_name"], r["llm_name"], r["benchmark_name"], r["trace_id"]))
        if not pick or any(e["kind"] == pick[0] for e in index):
            continue
        raw, y = r["trace"]["trajectory"], r["mast_annotation"]
        turns = [{"name": t["speaker"], "content": t["text"]} for t in parse(raw)]
        (OUT / f"{pick[0]}.json").write_text(json.dumps(turns, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8", newline="\n")
        index.append({"kind": pick[0], "title": pick[1], "framework": r["mas_name"], "llm": r["llm_name"],
                      "benchmark": r["benchmark_name"], "trace_id": r["trace_id"], "task": task_of(raw),
                      "judge_says_looping": bool(y["1.3"] or y["1.5"])})
    index.sort(key=lambda e: [k for k, _ in PICKS.values()].index(e["kind"]))
    (OUT / "index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8", newline="\n")
    return index


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1]), indent=1))
